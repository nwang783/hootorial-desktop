<script lang="ts">
  import { send, native } from '../bridge'
  import type { Access } from '../types'
  let { access, busy, run }: {access: Access; busy: boolean; run: () => void} = $props()
  let key = $state('')
  let editing = $state(false)
  function apply(event: SubmitEvent) {
    event.preventDefault()
    run()
    send({type: 'key', value: key.trim()})
    key = ''
    editing = false
  }
</script>

<div class="row">
  <div><strong>Developer API</strong><p>{access.developer ? 'Connected' : ''}</p></div>
  <button class="secondary" disabled={busy || !native} onclick={() => editing = !editing}>
    {editing ? 'Cancel' : access.developer ? 'Change key' : 'Add key'}
  </button>
</div>
{#if editing}
  <form onsubmit={apply}>
    <label for="key">OpenAI API key</label>
    <div class="row"><input id="key" type="password" placeholder="Paste your API key" autocomplete="off" spellcheck="false" bind:value={key}/>
      <button class="primary" disabled={key.trim().length < 9 || busy}>Use key</button>
    </div>
  </form>
{/if}
<div class="row">
  <div><strong>ChatGPT plan</strong>
    <p>{access.connected ? 'Connected · ' + access.account : access.plan ? '' : 'Unavailable'}</p>
  </div>
  {#if access.plan}
    <button class="secondary" disabled={busy} onclick={() => {run(); send({type: access.connected ? 'disconnect' : 'connect'})}}>
      {access.connected ? 'Disconnect' : 'Continue with ChatGPT'}
    </button>
  {/if}
</div>
{#if !native}<p>Open the Mac app to configure live services.</p>{/if}
{#if busy}<p role="status">Waiting for the service…</p>{/if}
{#if access.warning}<p class="error">{access.warning}</p>{/if}
<style>
  .row {display:flex; align-items:center; justify-content:space-between; gap:14px}
  .row + .row, form + .row {margin-top:18px; border-top:1px solid var(--line); padding-top:18px}
  p, label {font-size:13px}
  p {margin-top:4px}
  form {margin-top:14px}
  input {width:100%; border:1px solid var(--line); border-radius:9px; padding:9px; background:#fff}
</style>