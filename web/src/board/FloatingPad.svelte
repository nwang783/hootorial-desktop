<script lang="ts">
  import {onMount} from 'svelte'
  import Icon from '../Icon.svelte'
  import Board from './Board.svelte'
  import {scratchpad} from '../bridge'
  import type {Page} from '../types'

  let page=$state<Page>()
  let collapsed=$state(false)
  let large=$state(false)
  const title=$derived(page?.title || 'Scratchpad')

  function fold(){
    collapsed=!collapsed
    void scratchpad(collapsed?'collapse':large?'enlarge':'restore')
  }
  function resize(){
    large=!large
    collapsed=false
    void scratchpad(large?'enlarge':'restore')
  }
  onMount(()=>{
    const host = window as Window & {hootPage?:(page:Page)=>void}
    host.hootPage = latest=>page=latest
    void scratchpad('ready')
    return ()=>{delete host.hootPage}
  })
</script>
<main>
  <header data-tauri-drag-region>
    <img alt="" src="./owl.svg"/>
    <h1 data-tauri-drag-region>{title}</h1>
    <button class="icon" aria-label={collapsed?'Expand scratchpad':'Collapse scratchpad'}
      title={collapsed?'Expand':'Collapse'} onclick={fold}><Icon name={collapsed?'down':'minus'} size={16}/></button>
    <button class="icon" aria-label={large?'Restore size':'Enlarge scratchpad'}
      title={large?'Restore size':'Enlarge'} onclick={resize}><Icon name={large?'collapse':'expand'} size={15}/></button>
    <button class="icon" aria-label="Close floating scratchpad" title="Close" onclick={()=>scratchpad('dismiss')}><Icon name="close" size={17}/></button>
  </header>
  <div class="canvas" hidden={collapsed}>
    <Board floating pages={page?[page]:[]} active={page?.id??''} onNote={()=>{}}/>
  </div>
</main>
<style>
  main {height:100svh; overflow:hidden; display:flex; flex-direction:column; background:var(--paper)}
  header {display:flex; align-items:center; height:40px; flex:none; padding:0 7px 0 13px;
    border-bottom:1px solid var(--line); user-select:none; cursor:grab}
  header:active {cursor:grabbing}
  img {width:19px; height:21px; margin-right:8px; pointer-events:none}
  h1 {font-size:17px; letter-spacing:-.018em; flex:1; margin-right:5px; min-width:0;
    white-space:nowrap; overflow:hidden; text-overflow:ellipsis; line-height:1.6}
  .icon {width:28px; height:28px; color:var(--muted)}
  .canvas {display:flex; flex:1; min-height:0}
</style>
