<script lang="ts">
  import {dropdown} from '../dropdown'
  import { untrack } from 'svelte'
  import type { Access, Lesson, Mode } from '../types'
  import Materials from '../materials/Materials.svelte'
  import Icon from '../Icon.svelte'
  import type { Selection } from '../materials'
  let { access, account, start, configure, voice, selection = $bindable(), busy }: {
    access: Access; account: string; selection: Selection; start: (lesson: Lesson) => void
    configure: () => void; voice: () => void; busy: boolean
  } = $props()
  let mode = $state<Mode>(untrack(() => access.demo ? 'demo' : access.connected ? 'plan' : 'local'))
  let speed = $state<'standard'|'fast'>('standard')
  let model = $state(untrack(()=>access.model))
  let effort = $state(untrack(()=>access.effort || 'low'))
  const display = (id:string) => id.replace('gpt-', 'GPT-').replace('-astra',' Astra').replace('-sol',' Sol')
  let preparing = $state(false)
  let remaining = $derived(Math.floor((access.window || 1_050_000) * .85) - 3300)
</script>

<Materials {selection} {account} {remaining} onChange={next => selection = next} onBusy={v => preparing = v}/>

<div class="bottom">
  <details ontoggle={event=>{
    const details=event.currentTarget
    if (details.open) details.parentElement?.scrollIntoView({block:'nearest'})
  }}>
    <summary><Icon name="sliders" size={16}/>Tutor settings{mode!=='local' && speed==='fast'?' · Fast':''}<Icon name="down" size={14}/></summary>
    <div class="settings">
      <label for="service">Tutor
      <select use:dropdown id="service" bind:value={mode} disabled={busy}>
        <option value="local">Offline desk</option>
        {#if access.demo}
          <option value="demo">Local demo</option>
        {:else}
          <option value="developer" disabled={!access.developer}>Developer API</option>
          <option value="plan" disabled={!access.connected}>ChatGPT plan</option>
        {/if}
      </select></label>
      {#if mode==='developer' || mode==='plan'}
        <label for="model">Model
        <select use:dropdown id="model" bind:value={model} disabled={busy}>
          {#each access.models ?? [access.model] as item}<option value={item}>{display(item)}</option>{/each}
        </select></label>
        <label for="effort">Reasoning
        <select use:dropdown id="effort" bind:value={effort} disabled={busy}>
          {#each access.efforts ?? ['low'] as level}<option value={level}>{level}</option>{/each}
        </select></label>
        <label for="speed">Speed
        <select use:dropdown id="speed" bind:value={speed} disabled={busy}>
          <option value="standard">Standard</option>
          <option value="fast">Fast · {mode==='plan'?'Higher usage':'Higher cost'}</option>
        </select></label>
      {/if}
    </div>
    <div class="actions">
      <button onclick={voice} disabled={busy}><Icon name="audio" size={16}/>Voice</button>
      {#if !access.demo}<button onclick={configure} disabled={busy}>Tutor access<Icon name="right" size={14}/></button>{/if}
    </div>
  </details>
  <footer>
    <button class="primary" disabled={busy || preparing}
      onclick={() => start({ mode, model, effort, speed:mode==='local'?'standard':speed, selection, watching: false, planConsent: mode === 'plan' })}>
      {busy ? 'Checking access…' : mode === 'local' ? 'Open desk' : mode === 'demo' ? 'Start demo' : mode === 'plan' ? 'Start with ChatGPT' : 'Start with API'}<Icon name="forward" size={18}/>
    </button>
  </footer>
</div>
<style>
  .bottom {display:grid; grid-template-columns:minmax(0,1fr) auto; align-items:center; margin-top:20px; padding-top:17px; border-top:1px solid var(--line)}
  details {min-width:0}
  summary {list-style:none; display:inline-flex; align-items:center; gap:7px; font-size:13px; font-weight:500;
    color:var(--muted); padding:8px 4px; margin-left:-4px; border-radius:6px; cursor:pointer; user-select:none}
  summary::-webkit-details-marker {display:none}
  summary:hover {color:var(--ink); background:#2646350e}
  summary:focus-visible {outline:2px solid #777670}
  details[open] summary :global(svg:last-child) {transform:rotate(180deg)}
  details[open] {grid-column:1/-1}
  .settings {display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:11px 14px; font-size:13px; margin-top:10px}
  .settings label {display:grid; gap:6px; color:var(--muted)}
  .actions {display:flex; gap:15px; margin:18px 0 0; align-items:center; height:40px}
  details[open] + footer {margin-top:-40px; align-self:end; position:relative}
  .actions button {color:var(--blue); font-size:13px; min-height:28px}
  .actions button:hover {text-decoration:underline}
  footer {grid-column:2; justify-self:end}
  footer button {min-height:40px; padding:0 17px}
</style>
