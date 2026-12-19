<script lang="ts">
  import {dropdown} from '../dropdown'
  import type {Voice} from './index'

  let {voice}:{voice:Voice} = $props()
  const systemOnly = $derived(voice.hasMac && voice.installed === false)
  const selected = $derived(systemOnly || voice.settings.provider === 'mac' ? 'mac' : voice.settings.voice)
  $effect(() => {
    if (selected !== 'mac' && voice.installed && !voice.busy && !voice.ready)
      voice.inspectCache(voice.settings.size, voice.settings.detector)
  })
</script>

<label>Hoot’s voice
  <select use:dropdown value={selected} disabled={voice.busy || systemOnly}
    onchange={e=>voice.chooseVoice(e.currentTarget.value)}>
    {#if !systemOnly}
      <option value="af_heart">Heart</option>
      <option value="am_michael">Michael</option>
    {/if}
    {#if voice.hasMac}<option value="mac">Mac voice</option>{/if}
  </select>
</label>
{#if voice.busy}
  <progress aria-label="Preparing voice" value={voice.progress} max="1"></progress>
{:else if selected !== 'mac' && !voice.ready && voice.missing && !voice.offline}
  <button class="secondary" onclick={()=>voice.prepare(voice.settings)}>
    Download for offline use · {Math.ceil(voice.missing/1e6)} MB
  </button>
{/if}
{#if voice.message}<p class="error" role="alert">{voice.message}</p>{/if}

<style>
  label {display:grid; grid-template-columns:1fr 1fr; align-items:center; gap:12px; font-size:14px; font-weight:500}
  button,progress,p {margin-top:16px}
  progress {width:100%; accent-color:var(--blue)}
</style>
