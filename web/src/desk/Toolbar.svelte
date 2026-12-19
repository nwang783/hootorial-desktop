<script lang="ts">
  import Progress from './Progress.svelte'
  import SessionActions from './SessionActions.svelte'
  import Icon from '../Icon.svelte'
  import type { DeskModel } from './model.svelte'
  let {desk, chat, toggle}: {desk: DeskModel; chat: boolean; toggle: () => void} = $props()
  let more = $state(false)
  let tools:HTMLDivElement
  let trigger:HTMLButtonElement
  function open(sheet:'voice'|'info') { more=false; desk.open(sheet) }
  function close() { more=false;trigger.focus() }
</script>
<svelte:window onpointerdown={event=>{if(!tools?.contains(event.target as Node))more=false}}
  onkeydown={event=>{if(more && event.key==='Escape')close()}}/>

<div class="controls" class:compact={!chat} bind:this={tools} data-tauri-drag-region>
  {#if desk.config.mode==='demo'}<small>Demo</small>{/if}
  <div class="space" data-tauri-drag-region></div>
  {#if !chat}<Progress {desk} compact/><SessionActions {desk} compact/>{/if}
  <button class="icon" aria-label="Session controls" title="Session controls" bind:this={trigger}
    aria-expanded={more} onclick={()=>more=!more}><Icon name="more" size={18}/></button>
  {#if more}
    <div class="menu" role="group" aria-label="Session actions" onfocusout={e=>{
      if(e.relatedTarget && e.relatedTarget!==trigger && !e.currentTarget.contains(e.relatedTarget as Node))more=false
    }}>
      <button disabled={desk.paused} onclick={()=>open('voice')}><Icon name="audio" size={16}/>Voice settings</button>
      <button onclick={()=>open('info')}><Icon name="info" size={16}/>Session details</button>
    </div>
  {/if}
  <button class="icon toggle" aria-label={chat?'Hide conversation':'Show conversation'}
    title={chat?'Hide conversation · ⌘3':'Show conversation · ⌘3'} aria-expanded={chat} onclick={()=>{more=false;toggle()}}>
    <Icon name="sidebar" size={18}/>
  </button>
</div>

<style>
  .controls {position:relative; display:flex; align-items:center; padding:9px 13px; height:51px; flex:none; gap:3px; z-index:6; user-select:none}
  .compact {position:absolute; top:0; right:0; gap:1px; padding:8px 10px}
  .compact .icon {background:#fefdf8ed}
  .space {height:100%; flex:1}
  small {font-size:12px; color:var(--muted)}
  .icon {color:#425953}
  .icon:hover,.icon[aria-expanded=true]:not(.toggle) {background:#e4ebe4; color:var(--green)}
  .toggle :global(svg) {transform:scaleX(-1)}
  .menu {position:absolute; top:45px; right:44px; border-radius:13px; padding:5px; background:var(--paper); border:1px solid var(--line); width:183px; box-shadow:0 6px 24px #263d3521,0 1px 3px #233d3112}
  .menu button {width:100%; border-radius:7px; padding:9px; font-size:13px; gap:11px; justify-content:flex-start}
  .menu button:enabled:hover {background:#2947330c}
</style>