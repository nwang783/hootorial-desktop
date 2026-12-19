<script lang="ts">
  import { tick } from 'svelte'
  import Icon from '../Icon.svelte'
  import Orbit from './Orbit.svelte'
  import type { DeskModel } from './model.svelte'
  let { desk, compact = false }: {desk: DeskModel; compact?: boolean} = $props()
  const voice = $derived(desk.voice)
  const since = $derived(desk.waitingSince ?? desk.paperSince)
  const busy = $derived(since !== undefined)
  const status = $derived.by(()=>{
    if (desk.paused) return 'Paused'
    if (voice.listening || (desk.awaitingSpeech && voice.mic)) return 'Listening'
    if (desk.waiting) {
      if (desk.tool) return desk.tool
      if (!compact && desk.drawingCue) return desk.drawingCue
      return desk.drawing ? 'Drawing' : desk.checking ? 'Checking paper' : 'Thinking'
    }
    if (voice.startup) return voice.startup
    if (voice.playing) return 'Speaking'
    if (voice.preparing) return 'Preparing audio'
    return busy ? desk.tool || 'Checking paper' : ''
  })
  const draft = $derived(voice.listening && !desk.paused ? voice.partial : '')
  let words = $state<HTMLSpanElement>()
  $effect(() => {
    if (draft && words) void tick().then(() => {
      if (words) words.scrollTop = words.scrollHeight
    })
  })
  let seconds = $state(0)
  $effect(() => {
    const start = since
    if (start === undefined) return
    function update() { seconds = Math.floor((performance.now() - start!) / 1000) }
    update()
    const timer = window.setInterval(update, 1000)
    return () => window.clearInterval(timer)
  })
</script>
<div class="status" class:compact class:dictating={!!draft} role="status" aria-live={draft?'off':'polite'}>
  {#if draft}
    <Icon name="audio" size={16}/>
    <span class="draft" aria-label="Live transcript" bind:this={words}>{draft}</span>
  {:else if status}
    {#if busy && status !== 'Listening'}
      <span class="orbit"><Orbit motion/></span>
    {:else if !desk.paused}
      <Icon name="audio" size={16}/>
    {/if}
    <span>{status}</span>
    {#if busy && status !== 'Listening' && seconds > 0}<small aria-hidden="true">{seconds}s</small>{/if}
  {/if}
</div>
<style>
  .status {display:flex; flex:none; align-items:center; gap:9px; color:var(--green); font:italic 17px/1.25 var(--serif)}
  .status:not(.compact) {min-height:36px}
  .status.compact:empty {display:none}
  .orbit {height:36px; width:36px; flex:none}
  small {font:12px var(--sans); font-variant-numeric:tabular-nums; color:var(--muted)}
  .compact:not(:empty) {position:absolute; top:53px; right:16px; white-space:nowrap; padding:4px 12px 4px 8px; background:var(--paper); border-radius:20px; box-shadow:0 1px 7px #24382e16; font-size:15px}
  .compact .orbit {width:26px; height:26px}
  .status.dictating {
    align-self:flex-end; max-width:91%; border-radius:16px 16px 4px 16px; padding:9px 14px;
    font:14px/1.5 var(--sans); background:#e5ede6b3; color:var(--green); white-space:normal;
  }
  .compact.dictating {max-width:min(360px,90%); background:var(--paper)}
  .draft {min-width:0; max-height:4.5em; overflow:hidden; overflow-wrap:anywhere}
  .draft::after {content:''; display:inline-block; width:1px; height:1em; margin-left:3px;
    background:currentColor; vertical-align:-.13em}
  @media(prefers-reduced-motion:no-preference) {
    .draft::after {animation:blink .85s ease-in-out infinite alternate}
  }
  @keyframes blink {to{opacity:.18}}
</style>
