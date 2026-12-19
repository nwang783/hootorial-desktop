// A fixed border lets students move even a small figure out from under the preview.
export const gutter = 160

export function pan(view: HTMLElement) {
  let drag: {id:number; x:number; y:number; left:number; top:number} | undefined
  const controller = new AbortController()
  const options = {signal:controller.signal}
  view.addEventListener('pointerdown', event=>{
    if (event.button > 1 || drag || !(event.target instanceof Element) ||
        event.target.closest('button,textarea,input,select,a,[contenteditable]')) return
    if (event.offsetX >= view.clientWidth && event.target === view) return
    event.preventDefault()
    view.focus({preventScroll:true})
    view.setPointerCapture(event.pointerId)
    drag = {id:event.pointerId,x:event.clientX,y:event.clientY,left:view.scrollLeft,top:view.scrollTop}
    view.classList.add('dragging')
  },options)
  view.addEventListener('pointermove', event=>{
    if (drag?.id !== event.pointerId) return
    view.scrollTo(drag.left + drag.x-event.clientX,drag.top + drag.y-event.clientY)
  },options)
  view.addEventListener('lostpointercapture', ()=>{
    drag = undefined
    view.classList.remove('dragging')
  },options)
  view.addEventListener('scroll',()=>{
    view.parentElement?.style.setProperty('--dots',(-view.scrollLeft % 22)+'px '+(-view.scrollTop % 22)+'px')
  },options)
  return {destroy(){ controller.abort() }}
}

type Pinch = (factor:number, x:number, y:number)=>void

// Safari/WebKit sends cumulative gesture scales. Chromium sends incremental
// Ctrl-wheel deltas. Keep ordinary two-finger scrolling as a pan.
export function pinch(view:HTMLElement, zoom:Pinch) {
  const ctl = new AbortController()
  const options = {passive:false,signal:ctl.signal}
  let previous = 0
  view.addEventListener('gesturestart', event=>{
    event.preventDefault()
    previous = 1
  },options)
  view.addEventListener('gesturechange', event=>{
    const gesture=event as MouseEvent & {scale:number}
    event.preventDefault()
    if(previous && Number.isFinite(gesture.scale) && gesture.scale>0) {
      zoom(gesture.scale/previous,gesture.clientX,gesture.clientY)
      previous=gesture.scale
    }
  },options)
  view.addEventListener('gestureend', event=>{
    event.preventDefault()
    previous=0
  },options)
  view.addEventListener('wheel',event=>{
    if (!event.ctrlKey) return
    event.preventDefault()
    if(!previous) zoom(Math.exp(-event.deltaY*.01),event.clientX,event.clientY)
  },options)
  return {destroy(){ctl.abort()}}
}
