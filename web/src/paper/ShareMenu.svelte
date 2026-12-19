<script lang="ts">
  import {onDestroy, tick} from 'svelte'
  import Icon from '../Icon.svelte'

  let {paused, busy, canWatch, start, stop, chooseFile}: {
    paused: boolean
    busy: boolean
    canWatch: boolean
    start: (kind: 'camera' | 'window') => Promise<void>
    stop: () => void
    chooseFile: () => void
  } = $props()

  let menu = $state(false)
  let anchor:HTMLDivElement
  let button:HTMLButtonElement
  let leaveTimer:number | undefined
  let hovering=false
  function enter(event:PointerEvent) {
    clearTimeout(leaveTimer)
    if(event.pointerType==='mouse' && !busy && !paused && matchMedia('(hover:hover)').matches){
      hovering=true
      menu=true
    }
  }
  function leave(event:PointerEvent){
    if(event.pointerType!=='mouse') return
    hovering=false
    leaveTimer=window.setTimeout(()=>{menu=false},125)
  }
  onDestroy(()=>clearTimeout(leaveTimer))
  export async function toggleMenu() {
    clearTimeout(leaveTimer)
    if (paused || busy) return
    menu=!menu
    await tick()
    if(menu) anchor.querySelector('button')?.focus({preventScroll:true})
    else button.focus({preventScroll:true})
  }
  function closeMenu() { menu=false; button?.focus() }
  export function dismiss() {
    clearTimeout(leaveTimer)
    menu=false
  }
</script>

<svelte:window onpointerdown={e=>{if(menu && !anchor.contains(e.target as Node))menu=false}}
  onkeydown={e=>{if(menu && e.key==='Escape')closeMenu()}}/>
<div class="launcher" bind:this={anchor} hidden={paused} class:open={menu}
  role="group" aria-label="Sharing" onpointerenter={enter} onpointerleave={leave}
  onfocusout={event=>{if(event.relatedTarget && !anchor.contains(event.relatedTarget as Node)) menu=false}}>
    <div class="sources" inert={!menu} aria-hidden={!menu}>
      <button title={canWatch?'Share camera for automatic review':'Start camera'} aria-label="Start camera"
        onclick={()=>start('camera')}><Icon name="cam" size={18}/><span>Camera</span></button>
      <button title={canWatch?'Share a page for automatic review':'Choose a file'} aria-label="Share image or PDF"
        onclick={()=>{closeMenu();chooseFile()}}><Icon name="image" size={18}/><span>Image or PDF</span></button>
      <button title={canWatch?'Share window for automatic review':'Share window'} aria-label="Share window"
        onclick={()=>start('window')}><Icon name="screen" size={18}/><span>Window</span></button>
    </div>
  <button class="share" bind:this={button} class:opened={menu || busy}
    aria-label={busy?'Cancel':'Share work'} title={busy?'Cancel':'Share work · ⌘2'} aria-expanded={menu}
    onclick={e=>{if(busy)stop(); else if(!hovering || !menu || !e.detail)void toggleMenu()}}><Icon name={menu||busy?'close':'share'} size={20}/></button>
  {#if busy}<span role="status">Opening…</span>{/if}
</div>

<style>
  .launcher {position:absolute; bottom:20px; left:20px; z-index:6; display:flex; align-items:center; gap:9px}
  .launcher[hidden] {display:none}
  .launcher span {font-size:13px; color:var(--muted)}
  .share {width:42px; height:42px; background:var(--blue); color:var(--paper); border-radius:50%;
    box-shadow:0 1px 4px #1c453321}
  .share:hover {background:#193e39}
  .share.opened {background:var(--paper);color:var(--ink);box-shadow:0 0 0 1px var(--line),0 3px 12px #233d311a}
  .share {position:relative; z-index:1}
  .launcher.open::before {content:''; position:absolute; left:-12px; bottom:-14px; width:189px; height:185px;
    clip-path:circle(150px at 33px calc(100% - 35px))}
  .sources {position:absolute; inset:0; pointer-events:none}
  .sources button {position:absolute; bottom:1px; left:1px; width:40px; height:40px;
    border-radius:50%; background:#fffef9; color:#25534e; opacity:0; pointer-events:none;
    box-shadow:0 0 0 1px #224b401c,0 3px 10px #223c3517;
    transform:rotate(-105deg) translateX(0) rotate(105deg) scale(.92);
    transition:transform 210ms var(--ease-out), opacity 140ms,background 120ms}
  .sources button:nth-child(1) {--angle:-89deg;--lag:0ms}
  .sources button:nth-child(2) {--angle:-46deg;--lag:30ms}
  .sources button:nth-child(3) {--angle:-3deg;--lag:60ms}
  .open .sources button {opacity:1; pointer-events:auto; transition-delay:var(--lag),var(--lag),0ms;
    transform:rotate(var(--angle)) translateX(114px) rotate(calc(-1 * var(--angle)))}
  .sources button span {position:absolute; top:44px; left:50%; transform:translateX(-50%); font:500 11px/16px var(--sans);
    white-space:nowrap; background:#fefdf8ed; padding:0 4px; border-radius:5px; color:var(--ink)}
  .sources button:hover,.sources button:focus-visible {background:var(--blue); color:white}
  @media(prefers-reduced-motion:reduce){.sources button{transition:none}}
</style>
