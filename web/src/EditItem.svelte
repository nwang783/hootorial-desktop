<script lang="ts">
  import { onMount, untrack } from 'svelte'
  import Modal from './Modal.svelte'
  import {command} from './materials'
  import type {Edit} from './LibraryActions.svelte'
  let {item,account,close}:{item:Edit; account:string; close:()=>void}=$props()
  let name = $state(untrack(()=>item.name))
  let error = $state('')
  let busy = $state(false)
  let field=$state<HTMLInputElement>()
  const rename = $derived(item.action==='rename')
  const title = $derived(rename?'Rename '+item.kind:'Delete this '+item.kind+'?')
  onMount(()=>{field?.focus();field?.select()})
  function cancel(){if(!busy)close()}
  async function submit(e:SubmitEvent) {
    e.preventDefault()
    if (busy || (rename && (!name.trim() || name.trim()===item.name))) return
    busy=true
    error=''
    try {
      await command(item.action+'_'+item.kind,{account,id:item.id,name:name.trim()})
      close()
    } catch (err) {error=(err as Error).message}
    finally {busy=false}
  }
</script>
<Modal {title} width={400} close={cancel}>
  <form onsubmit={submit}>
    {#if rename}
      <input aria-label={item.kind==='chat'?'Chat name':'Class name'} type="text" maxlength={item.kind==='chat'?100:255}
        bind:this={field} bind:value={name} required disabled={busy} autocomplete="off"/>
    {:else}
      <p>{item.name}</p>
      {#if item.kind==='class'}<p class="keep">Chats and files stay. Artifacts, topics and class preferences will be deleted.</p>{/if}
    {/if}
    {#if error}<p class="error" role="alert">{error}</p>{/if}
    <div class="actions-end">
      <button class="quiet" type="button" disabled={busy} onclick={cancel}>Cancel</button>
      <button class="primary" class:danger={!rename} disabled={busy || (rename && (!name.trim() || name.trim()===item.name))}>
        {rename?'Rename':'Delete'}
      </button>
    </div>
  </form>
</Modal>
<style>
  input {width:100%; padding:10px 12px; border-radius:9px; background:#fffefa; border:1px solid var(--line)}
  input:focus-visible {border-color:#96948d; outline:none}
  p {overflow-wrap:anywhere}
  .keep,.error {font-size:13px; margin-top:8px}
</style>
