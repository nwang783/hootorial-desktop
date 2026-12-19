<script lang="ts" module>
  export type Edit = {kind:'class'|'chat'; id:string; name:string; action:'rename'|'delete'}
</script>

<script lang="ts">
  import Icon from './Icon.svelte'
  let {kind,id,name,edit,recent=false}: Omit<Edit,'action'> & {edit:(item:Edit)=>void; recent?:boolean} = $props()
  const menuId=$props.id()
  let menu:HTMLDivElement
  let trigger:HTMLButtonElement
  let open = $state(false)
  function position() {
    const rect=trigger.getBoundingClientRect()
    menu.style.left=Math.max(8,rect.right-150)+'px'
    menu.style.top=(rect.bottom+98<innerHeight ? rect.bottom+4 : rect.top-92)+'px'
  }
  function choose(action:Edit['action']) {
    if (menu.matches(':popover-open')) menu.hidePopover()
    edit({kind,id,name,action})
  }
  $effect(()=>{
    if (!open) return
    const close=()=>menu?.hidePopover()
    document.addEventListener('scroll',close,true)
    window.addEventListener('resize',close)
    return ()=>{
      document.removeEventListener('scroll',close,true)
      window.removeEventListener('resize',close)
    }
  })
</script>

<div class="actions" class:open class:recent>
  <button class="more" aria-label={(recent?'Recent ':'')+kind+' actions for '+name} title="More actions"
    aria-expanded={open} bind:this={trigger} popovertarget={menuId} onclick={position}>
    <Icon name="more" size={17}/>
  </button>
  <div id={menuId} popover="auto" bind:this={menu} class="menu" role="group" aria-label={kind+' actions'}
    ontoggle={()=>{
      open=menu.matches(':popover-open')
      if(open)menu.querySelector('button')?.focus({preventScroll:true})
    }}
    onfocusout={e=>{if(e.relatedTarget && !menu.contains(e.relatedTarget as Node) && e.relatedTarget!==trigger)menu.hidePopover()}}>
    <button onclick={()=>choose('rename')}><Icon name="pencil" size={15}/>Rename</button>
    <button class="trash" onclick={()=>choose('delete')}><Icon name="trash" size={15}/>Delete</button>
  </div>
</div>
<style>
  .actions {display:flex; flex:none; margin-right:3px; color:var(--muted)}
  .actions:not(.open) {position:absolute; right:0; opacity:0; pointer-events:none}
  :global(.library-row:hover) .actions,.actions:focus-within {position:static; opacity:1; pointer-events:auto}
  .actions.recent {margin-right:5px}
  .actions>button {height:27px; width:26px; border-radius:6px}
  button:hover,.more[aria-expanded=true] {color:var(--ink); background:#223b3a12}
  button.trash:hover {background:#b4534510; color:var(--red)}
  .menu {position:fixed; inset:auto; margin:0; padding:5px; width:150px; color:var(--ink); background:var(--paper);
    border:1px solid var(--line); border-radius:12px; box-shadow:0 6px 24px #263d3521,0 1px 3px #233d3112}
  .menu button {display:flex; width:100%; height:36px; justify-content:flex-start; gap:10px; border-radius:7px; padding:0 10px; font-size:13px}
  .menu .trash {color:#933f2f}
  @media(hover:none){.actions:not(.open){position:static; opacity:1; pointer-events:auto}}
</style>
