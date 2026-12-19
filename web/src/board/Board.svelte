<script lang="ts">
  import {turn} from '../motion'
  import { tick } from 'svelte'
  import { gutter, pan, pinch } from './pan'
  import Icon from '../Icon.svelte'
  import Orbit from '../desk/Orbit.svelte'
  import Formula from './Formula.svelte'
  import Frame from './Frame.svelte'
  import type { Page } from '../types'
  let { pages, active, local = false, paused = false, floating = false, onNote }: {
    pages: Page[]; active: string; local?: boolean; paused?: boolean; floating?:boolean; onNote: (text: string) => void
  } = $props()
  // Pin only an explicitly chosen revision. New work never moves a student out of it.
  let pin = $state<{id:string; index:number}>()
  let zoom = $state(100)
  let note = $state('')
  let view: HTMLDivElement
  let hand = $state(false)
  let space = $state(false)
  async function center() {
    await tick()
    if (!view) return
    view.scrollTo(Math.max(0,(view.scrollWidth-view.clientWidth)/2),gutter)
  }
  let pending=0
  async function magnify(factor:number, clientX?:number, clientY?:number) {
    const article=view.querySelector('article')
    if(!article || !Number.isFinite(factor) || factor<=0)return
    const next=Math.max(50,Math.min(250,zoom*factor))
    if(next===zoom)return
    const rect=view.getBoundingClientRect()
    const x=clientX && clientX>=rect.left && clientX<=rect.right ? clientX : rect.left+rect.width/2
    const y=clientY && clientY>=rect.top && clientY<=rect.bottom ? clientY : rect.top+rect.height/2
    const before=article.getBoundingClientRect()
    if(!before.width || !before.height)return
    const id=++pending
    zoom=next
    await tick()
    if(!article.isConnected || pending!==id)return
    const after=article.getBoundingClientRect()
    view.scrollBy(after.left+(x-before.left)*after.width/before.width-x,
                  after.top+(y-before.top)*after.height/before.height-y)
  }
  function resetView() { pending++;zoom=100; void center() }
  function keydown(e: KeyboardEvent) {
    if (e.key === 'Escape') hand=false
    if (e.code !== 'Space' || !page || document.querySelector('dialog[open]') ||
        (e.target instanceof Element && e.target.closest('textarea,input,select,button,[contenteditable]'))) return
    e.preventDefault()
    space = true
  }
  let page = $derived(pages.find(p => p.id === (pin?.id || active)) ?? pages.at(-1))
  const pageID = $derived(page?.id)
  $effect(()=>{ if (pageID) void center() })
  let index = $derived(pages.findIndex(p => p.id === page?.id))
  let last = $derived((page?.revisions.length ?? 0) - 1)
  let stage = $derived(Math.min(last, pin?.index ?? last))
  let blocks = $derived(page?.revisions[stage] ?? [])
  let latest = $derived(active + pages.map(p => p.revisions.length).join())
  let seen = ''
  let fresh = $derived(!!pin && seen !== latest)
  function choose(n: number, i?: number) {
    const next = pages[n]
    if (!next) return
    const version = i ?? next.revisions.length-1
    const backwards=n<index || (n===index && version<stage)
    void tick().then(()=>turn(view?.querySelector('article'),backwards))
    if (!pin) seen = latest
    pin = (next.id === active && version === next.revisions.length-1) ? undefined : {id:next.id,index:version}
  }
  function save() {
    if (!note.trim()) return
    onNote(note.trim())
    pin = undefined
    note = ''
  }
</script>
<svelte:window onkeydown={keydown} onkeyup={e=>{if(e.code==='Space')space=false}} onblur={()=>space=false}/>
<div class="pad" class:floating>
  {#if page && !floating}
    <div class="tools board-tools">
        <button class="icon" aria-label="Pan scratchpad" title="Pan over controls · Space" aria-pressed={hand}
          onclick={()=>hand=!hand}><Icon name="hand" size={17}/></button>
        <button class="icon" aria-label="Zoom out" disabled={zoom <= 50} onclick={() => magnify((Math.round(zoom)-10)/zoom)}><Icon name="minus" size={16}/></button>
        <button class="zoom" title="Reset view" aria-label="Reset view" onclick={resetView}>{Math.round(zoom)}%</button>
        <button class="icon" aria-label="Zoom in" disabled={zoom >= 250} onclick={() => magnify((Math.round(zoom)+10)/zoom)}><Icon name="plus" size={16}/></button>
    </div>
  {/if}
  {#if !floating && page && (pages.length>1 || last>=1 || pin)}
    <nav aria-label="Scratchpad pages">
      <div><button class="icon" aria-label="Previous page" disabled={index<=0} onclick={() => choose(index-1)}><Icon name="left" size={16}/></button>
        Page {index+1} of {pages.length}
        <button class="icon" aria-label="Next page" disabled={index>=pages.length-1} onclick={() => choose(index+1)}><Icon name="right" size={16}/></button>
      </div>
      {#if pin}<button class="return" class:fresh onclick={() => pin=undefined}>{fresh ? 'New update' : 'Latest'} <Icon name="arrow" size={14}/></button>{/if}
      {#if last>=1}
        <div><button class="icon" aria-label="Previous revision" disabled={stage<=0} onclick={() => choose(index,stage-1)}><Icon name="left" size={16}/></button>
          Step {stage+1} of {last+1}
          <button class="icon" aria-label="Next revision" disabled={stage>=last} onclick={() => choose(index,stage+1)}><Icon name="right" size={16}/></button>
        </div>
      {/if}
    </nav>
  {/if}
  <div class="surface">
    <!-- svelte-ignore a11y_no_noninteractive_tabindex (Keyboard users scroll this region with arrows and Page Down.) -->
    <div class="paper" use:pan use:pinch={magnify} bind:this={view} tabindex="0" role="region" aria-label="Scratchpad canvas"
      class:hand={hand || space} class:filled={!!page}>
      <div class="plane" style:--gutter={(page ? gutter : 0)+'px'}>

      {#if page}
        <article style:zoom={zoom/100}>
          {#if !floating}<h2>{page.title}</h2>{/if}
          {#each blocks as block (block.id)}
            {#if block.format === 'latex'}<Formula source={block.source}/>
            {:else if block.format === 'svg'}
              <img src={'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(block.source)} alt={page.title + ' diagram'}/>
            {:else if block.format === 'html'}<Frame source={block.source} title={page.title + ' interactive'} {magnify} scroll={(x,y)=>view.scrollBy(x,y)}/>
            {:else if block.format === 'note'}<p class:local>{block.source}</p>{/if}
          {/each}
        </article>
      {:else if !local}
        <div class="watermark"><Orbit/></div>
      {/if}
      {#if local}
        <section class="notes">
          <textarea disabled={paused} bind:value={note} placeholder="Note…" aria-label="Write a note" maxlength="2400"></textarea>
          <button class="secondary" onclick={save} disabled={paused || !note.trim()}><Icon name="plus" size={16}/>Add note</button>
        </section>
      {/if}
      </div>
    </div>
  </div>
</div>
<style>
  .pad {position:relative; display:flex; flex-direction:column; flex:1; min-height:0}
  .tools,nav,nav div {display:flex; align-items:center}
  .tools {position:absolute; top:10px; right:14px; z-index:3; border-radius:11px; gap:1px}
  .tools:hover,.tools:focus-within {background:#fefdf8ed}
  .tools .icon {width:29px;height:29px}
  .tools button:not(.zoom):not([aria-pressed=true]) {opacity:0;transition:opacity .14s}
  .tools:hover button,.tools:focus-within button {opacity:1!important}
  @media(hover:none){.tools button{opacity:1!important}}
  .zoom {font-size:13px; color:var(--muted); width:39px}
  .surface {position:relative; min-height:0; flex:1; isolation:isolate}
  .surface::after {content:''; position:absolute; inset:0; pointer-events:none;
    background:radial-gradient(#63756a24 .85px, transparent 1px) var(--dots,0 0) / 22px 22px}
  .paper {position:absolute; inset:0; overflow:auto; overscroll-behavior:contain; container-type:size; overflow-anchor:none}
  .paper:focus-visible {outline-offset:-2px}
  .plane {display:flex; flex-direction:column; padding:var(--gutter); width:calc(100% + 2 * var(--gutter)); min-height:calc(100% + 2 * var(--gutter))}
  .filled {cursor:grab}
  .filled article {user-select:none; -webkit-user-select:none}
  .filled:global(.dragging) {cursor:grabbing}
  .hand :global(iframe), .filled:global(.dragging) :global(iframe) {pointer-events:none}
  .tools [aria-pressed=true] {background:#e0e9e2; color:var(--green)}
  article {margin:auto; width:100cqw; flex-shrink:0; display:grid; grid-template-columns:minmax(0,1fr); gap:1.05em; padding:4em 2em; text-align:center}
  h2 {font-size:2em; overflow-wrap:anywhere}
  img {display:block; width:min(100%,36em); max-height:54cqh; margin:auto}
  article p {font-size:1.02em; white-space:pre-wrap; overflow-wrap:anywhere}
  article p.local {text-align:left}
  section {margin:auto; text-align:center; max-width:325px; padding:20px}
  .watermark {margin:auto; width:min(104px,42cqh); aspect-ratio:1; color:#4a7165; opacity:.39; transform:translateY(-12%)}
  .notes {display:grid; justify-items:end; gap:12px; max-width:100%; width:100%; margin:0; padding-top:60px}
  textarea {width:100%; height:125px; padding:14px; border:1px solid var(--line); border-radius:10px; resize:vertical; background:#fffef99c; line-height:1.6}
  nav {position:absolute; z-index:3; left:50%; transform:translateX(-50%); top:10px;
    font:13px/1.3 var(--sans); font-variant-numeric:tabular-nums; color:var(--muted);
    border:1px solid var(--line); border-radius:12px; background:#fefdf8f5; padding:1px 3px; gap:6px; white-space:nowrap}
  nav button.icon {height:27px;width:26px}
  nav div + div {border-left:1px solid var(--line);padding-left:5px}
  @container (max-width:790px){nav{left:85px;transform:none}}
  @container (max-width:680px){nav{top:46px;left:50%;transform:translateX(-50%)}}
  .pad {container-type:inline-size}
  nav div {gap:2px}
  .return {color:var(--blue); font-size:13px}
  .fresh {background:var(--blue); color:var(--paper); padding:3px 10px; border-radius:999px}
  .floating article {padding:14px; gap:10px; font-size:14px}
  .floating img {max-height:calc(100cqh - 30px); width:min(100%,36em)}
  @media(max-height:760px){article{gap:.7em;padding:3.5em 1.5em}img{max-height:48cqh}h2{font-size:1.75em}}
</style>