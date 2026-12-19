// Preserve the actual select, form binding, native typeahead and touch picker.
// For a mouse or keyboard, show the same paper menu in every desktop panel.
export function dropdown(select:HTMLSelectElement) {
  if (!('showPopover' in HTMLElement.prototype)) return
  let popup:HTMLDivElement | undefined
  let listeners:AbortController | undefined
  function close() {
    listeners?.abort()
    popup?.remove()
    popup=undefined
    select.removeAttribute('aria-controls')
    select.removeAttribute('aria-expanded')
  }
  function open() {
    if (popup || select.matches(':disabled')) return
    const options=Array.from(select.options)
    if (!options.length) return
    const menu=popup=document.createElement('div')
    menu.id='choices-'+crypto.randomUUID()
    menu.popover='manual'
    menu.className='select-menu'
    menu.setAttribute('role','listbox')
    menu.setAttribute('aria-label',select.getAttribute('aria-label') || select.labels?.[0]?.firstChild?.textContent?.trim() || 'Options')
    select.setAttribute('aria-controls',menu.id)
    select.setAttribute('aria-expanded','true')
    let current=Math.max(0,select.selectedIndex)
    const items=options.map((option,index)=>{
      const row=document.createElement('button')
      row.type='button'
      row.tabIndex=-1
      row.setAttribute('role','option')
      row.setAttribute('aria-selected',String(option.selected))
      row.disabled=option.disabled
      row.textContent=option.label
      row.onpointermove=()=>focus(index)
      row.onclick=()=>{
        close()
        select.focus({preventScroll:true})
        if (option.index<0 || !option.isConnected || select.matches(':disabled')) return
        select.selectedIndex=option.index
        select.dispatchEvent(new Event('input',{bubbles:true}))
        select.dispatchEvent(new Event('change',{bubbles:true}))
      }
      menu.append(row)
      return row
    })
    function focus(index:number) {
      if(items[index]?.disabled||!items[index])return
      current=index
      items[index].focus({preventScroll:true})
      items[index].scrollIntoView({block:'nearest'})
    }
    const rect=select.getBoundingClientRect()
    const below=innerHeight-rect.bottom-14
    const above=rect.top-14
    const up=below<Math.min(260,options.length*34+12) && above>below
    menu.style.minWidth=Math.min(innerWidth-24,Math.max(rect.width,158))+'px'
    menu.style.maxHeight=Math.max(44,Math.min(290,up?above:below))+'px'
    menu.style.left=rect.left+'px'
    if(up)menu.style.bottom=innerHeight-rect.top+5+'px'
    else menu.style.top=rect.bottom+5+'px'
    ;(select.closest('dialog')??document.body).append(menu)
    menu.showPopover()
    menu.style.left=Math.max(10,Math.min(rect.left,innerWidth-menu.offsetWidth-10))+'px'
    focus(current)
    listeners=new AbortController()
    const capture={capture:true,signal:listeners.signal}
    document.addEventListener('pointerdown',e=>{
      if(e.target!==select&&!menu.contains(e.target as Node))close()
    },capture)
    document.addEventListener('scroll',e=>{if(e.target!==menu)close()},capture)
    window.addEventListener('resize',close,capture)
    window.addEventListener('blur',close,{signal:listeners.signal})
    menu.onkeydown=e=>{
      if(e.key==='Escape'||e.key==='Tab'){
        if(e.key==='Escape'){e.preventDefault();e.stopPropagation()}
        close()
        select.focus({preventScroll:true})
        return
      }
      const enabled=items.flatMap((row,i)=>row.disabled?[]:[i])
      const at=enabled.indexOf(current)
      if(e.key==='ArrowUp')focus(enabled[Math.max(0,at-1)])
      else if(e.key==='ArrowDown')focus(enabled[Math.min(enabled.length-1,at+1)])
      else if(e.key==='Home')focus(enabled[0])
      else if(e.key==='End')focus(enabled[enabled.length-1])
      else if(e.key.length===1 && e.key!==' '){
        const match=[...enabled.slice(at+1),...enabled.slice(0,at+1)].find(i=>options[i].label.toLowerCase().startsWith(e.key.toLowerCase()))
        if(match!==undefined)focus(match)
      }else return
      e.preventDefault()
    }
  }
  function pointer(e:PointerEvent){
    if(e.button!==0||e.pointerType==='touch')return
    e.preventDefault()
    if(popup)close()
    else open()
  }
  function keyboard(e:KeyboardEvent){
    if(['Enter',' ','ArrowDown','ArrowUp'].includes(e.key)){
      e.preventDefault()
      open()
    }
  }
  select.addEventListener('pointerdown',pointer)
  select.addEventListener('keydown',keyboard)
  return {destroy(){
    close()
    select.removeEventListener('pointerdown',pointer)
    select.removeEventListener('keydown',keyboard)
  }}
}
