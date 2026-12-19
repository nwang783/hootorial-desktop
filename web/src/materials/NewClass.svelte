<script lang="ts">
  import { onMount, tick } from 'svelte'
  import Modal from '../Modal.svelte'
  import Icon from '../Icon.svelte'
  import { command, fileTypes, uploadFile, type Item } from './index'

  let {account, close, created}:{
    account:string; close:()=>void; created:(course:Item, files:Item[])=>void
  } = $props()
  let field: HTMLInputElement
  let picker: HTMLInputElement
  let name = $state('')
  let pending = $state<File[]>([])
  let course = $state<Item>()
  let saved = $state<Item[]>([])
  let error = $state('')
  let busy = $state(false)

  onMount(async () => {await tick(); field?.focus()})

  function choose() {
    error = ''
    for (const file of Array.from(picker.files ?? [])) {
      if (!file.size || file.size > 8*1024*1024) {
        error = file.name + ' must be nonempty and at most 8 MB.'
      } else if (!pending.some(f=>f.name===file.name && f.size===file.size && f.lastModified===file.lastModified)) {
        pending.push(file)
      }
    }
    picker.value = ''
  }

  function dismiss() {
    if (busy) return
    if (course) created(course,saved)
    else close()
  }

  async function submit(event: SubmitEvent) {
    event.preventDefault()
    if (!name.trim() || busy) return
    busy = true
    error = ''
    try {
      // Retain the class and completed uploads if a later file needs a retry.
      course ??= await command<Item>('class',{account,name:name.trim()})
      while (pending.length) {
        const item=await uploadFile(account,course.id,pending[0])
        if(!saved.some(row=>row.id===item.id))saved.push(item)
        pending.shift()
      }
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Could not save this class.'
      error = course ? 'Class saved. ' + pending[0].name + ' — ' + message : message
      return
    } finally {
      busy = false
    }
    dismiss()
  }
</script>

<Modal title="New class" width={448} close={dismiss}>
  <form onsubmit={submit}>
    <fieldset disabled={busy}>
      <label for="new-class-name">Class name</label>
      <input id="new-class-name" aria-label="Class name" type="text" placeholder="e.g. Calculus I"
        bind:this={field} bind:value={name} readonly={!!course} required maxlength="80" autocomplete="off"/>
      <div class="heading">Class files <span>Optional</span></div>
      <input hidden bind:this={picker} type="file" multiple accept={fileTypes} aria-label="Choose class files" onchange={choose}/>
      <button type="button" class="upload" onclick={()=>picker.click()}>
        <Icon name="upload" size={17}/>{pending.length || saved.length ? 'Add more files' : 'Upload files'}
      </button>
      {#if pending.length || saved.length}
        <ul>
          {#each saved as item (item.id)}
            <li><Icon name="check" size={16}/><span title={item.name}>{item.name}</span></li>
          {/each}
          {#each pending as file, i (file)}
            <li><Icon name="file" size={16}/><span title={file.name}>{file.name}</span>
              <button type="button" class="icon" aria-label={'Remove '+file.name}
                onclick={()=>{pending.splice(i,1);error=''}}><Icon name="close" size={15}/></button>
            </li>
          {/each}
        </ul>
      {/if}
      {#if error}<p class="error" role="alert">{error}</p>{/if}
      <div class="actions-end">
        {#if !course || pending.length}
          <button type="button" class="quiet" onclick={dismiss}>{course?'Done':'Cancel'}</button>
        {/if}
        <button class="primary" type="submit" disabled={!name.trim()}>
          {busy?'Saving…':course ? pending.length?'Retry upload':'Done' : 'Create class'}
        </button>
      </div>
    </fieldset>
  </form>
</Modal>

<style>
  fieldset {padding:0; margin:0; border:0; min-width:0}
  label,.heading {display:flex; align-items:baseline; gap:8px; font-size:14px; font-weight:550; margin-bottom:8px}
  .heading {margin-top:21px}
  .heading span {color:var(--muted); font-size:12px; font-weight:400}
  input[type=text] {width:100%; padding:0 12px; height:41px; border-radius:9px; background:#fffefa;
    font-size:15px; border:1px solid var(--line); outline:none}
  input[type=text]:focus {border-color:#96948d}
  .upload {width:100%; border:1px dashed #c3c0b8; border-radius:10px; height:62px;
    background:#f8f7f2; color:var(--blue); font-weight:550}
  .upload:hover {background:#e7efe8}
  ul {margin:8px 0 0; padding:0; max-height:24svh; overflow:auto}
  li {display:flex; gap:9px; align-items:center; height:37px; font-size:14px; padding-left:4px}
  li+li {border-top:1px solid var(--line)}
  li span {min-width:0; flex:1; white-space:nowrap; overflow:hidden; text-overflow:ellipsis}
  p {margin:10px 0 0}
</style>
