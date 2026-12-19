<script lang="ts">
  import { untrack } from 'svelte'
  import Modal from '../Modal.svelte'
  import Materials from '../materials/Materials.svelte'
  import VoiceSetup from '../voice/VoiceSetup.svelte'
  import { applyMaterials, type Selection } from '../materials'
  import type { DeskModel } from './model.svelte'
  let { desk, account, finish, restart }: {
    desk:DeskModel; account:string; finish:(discard?:boolean)=>void; restart:(next:Selection)=>void
  } = $props()
  let draft = $state(untrack(() => desk.config.selection))
  let busy = $state(false)
  let saving = $state(false)
  let removal = $derived(desk.config.selection.materials.some(old => !draft.materials.find(f => old.id === f.id)))
  let remaining = $derived(desk.remaining + desk.config.selection.materials.reduce((n,m) => n+m.tokens,0))
  function close() { if(!saving) desk.sheet = undefined }
  async function save() {
    if (desk.paused) return
    if (removal && desk.live) {desk.sheet='restart';return}
    saving = true
    try {
      if (desk.live) await applyMaterials(draft.materials)
      desk.config.selection = draft
      desk.sheet = undefined
    } catch (error) {
      desk.issue = (error as Error).message
    } finally {saving=false}
  }
</script>
{#if desk.sheet === 'voice'}
  <Modal title="Voice" {close}><VoiceSetup voice={desk.voice}/></Modal>
{:else if desk.sheet === 'materials'}
  <Modal title="Materials" {close}>
    <Materials selection={draft} {account} {remaining} inSession onBusy={b=>busy=b} onChange={next=>draft=next}/>
    {#if desk.issue}<p class="error">{desk.issue}</p>{/if}
    <div class="actions-end">
      <button class="quiet" onclick={close}>Cancel</button>
      <button class="primary" disabled={busy || saving || desk.paused} onclick={save}>{removal && desk.live ? 'Review changes' : 'Apply changes'}</button>
    </div>
  </Modal>
{:else if desk.sheet === 'end'}
  {@const hasWork = desk.entries.length > 0 || desk.pages.length > 0}
  <Modal title="End this chat?" {close} width={460}>
    {#if hasWork}<p>Save the conversation and scratchpad on this Mac?</p>{/if}
    <div class="actions-end">
      {#if hasWork}
        <button class="quiet discard" onclick={()=>finish(true)}>Don’t save</button>
      {/if}
      <button class="secondary" onclick={close}>Cancel</button>
      <button class="primary" onclick={()=>finish()}>{hasWork ? 'Save and end' : 'End session'}</button>
    </div>
  </Modal>
{:else if desk.sheet === 'restart'}
  <Modal title="Start a new session?" {close} width={488}>
    {#if removal}<p>Restart without the removed files?</p>{/if}
    <div class="actions-end">
      <button class="secondary" onclick={close}>Cancel</button>
      <button class="primary" onclick={()=>restart(draft)}>Start new session</button>
    </div>
  </Modal>
{:else if desk.sheet === 'info'}
  <Modal title="Session" {close} width={420}>
    {#if desk.config.selection.course}<p>{desk.config.selection.course}</p>{/if}
    <p>{({plan:'ChatGPT plan', developer:'OpenAI API', local:'Offline', demo:'Local demo'})[desk.config.mode]}</p>
    {#if desk.live}
      {#if desk.config.model && desk.config.mode !== 'demo'}<p>{desk.config.model} · {desk.config.effort} · {desk.config.speed==='fast'?'Fast':'Standard'}</p>{/if}
      {#if desk.responseSpeed}<p>Last reply · {desk.responseSpeed === 'fast' ? 'Fast' : 'Standard'}</p>{/if}
      <p>Context · {(desk.usage*100).toFixed(1)}%</p>
      <div class="actions-end"><button class="secondary" onclick={()=>desk.open('restart')}>Start fresh</button></div>
    {/if}
  </Modal>
{/if}

<style>
  .discard {margin-right:auto; color:var(--muted)}
  .discard:enabled:hover {color:#923e35; background:#b453450c}
</style>
