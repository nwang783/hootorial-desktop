<script lang="ts">
  import { onMount, type Snippet } from 'svelte'
  import {popup} from './motion'
  import Icon from './Icon.svelte'
  let { title, close, children, width = 568, minimal = false }: {
    title: string; close: () => void; children: Snippet; width?: number; minimal?:boolean
  } = $props()
  let dialog: HTMLDialogElement
  onMount(() => {
    dialog.showModal()
    if (minimal) dialog.focus()
    return () => dialog?.close()
  })
</script>
<dialog in:popup|global out:popup|global onoutrostart={()=>dialog?.classList.add('leaving')} class:minimal bind:this={dialog} style:width={width + 'px'} aria-label={title}
  oncancel={e => { e.preventDefault(); close() }}>
  <header>{#if !minimal}<h2>{title}</h2>{/if}<button class="icon" aria-label="Close" onclick={close}><Icon name="close"/></button></header>
  {@render children()}
</dialog>
<style>
  dialog {
    max-width: calc(100vw - 52px); max-height: calc(100svh - 54px); padding: 27px 29px 29px;
    border: 1px solid #192f4520; border-radius: 21px; color: var(--ink);
    background: var(--paper); box-shadow: 0 24px 96px #1c334d36,0 3px 10px #192f450e;
    transform-origin:50% 30%;
  }
  .minimal {padding:20px 22px 16px; outline:none}
  .minimal header {position:absolute; right:12px; top:12px; margin:0; color:var(--muted)}
  dialog::backdrop {animation:shade 180ms ease-out; background: #1b314449; backdrop-filter: blur(5px); -webkit-backdrop-filter: blur(5px)}
  dialog:global(.leaving)::backdrop {animation:shade-out 135ms ease-in forwards}
  @keyframes shade {from{opacity:0}}
  @keyframes shade-out {to{opacity:0}}
  @media(prefers-reduced-motion:reduce){dialog::backdrop,dialog:global(.leaving)::backdrop{animation:none}}
  header {display:flex; justify-content: space-between; align-items:center; gap:18px; margin-bottom: 23px}
  h2 {font-size:30px; min-width:0; overflow-wrap:anywhere}
</style>
