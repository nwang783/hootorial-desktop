<script lang="ts">
  import {dropdown} from '../dropdown'
  import { onMount } from 'svelte'
  import { SvelteSet } from 'svelte/reactivity'
  import Icon from '../Icon.svelte'
  import NewClass from './NewClass.svelte'
  import FileRow from './FileRow.svelte'
  import { command, prepare, pageUnit, checkSelection, fileTypes, uploadFile, type Item, type Material, type Selection } from './index'

  let { selection, account, remaining, onChange, onBusy, inSession = false }: {
    selection: Selection
    account: string
    remaining: number
    inSession?: boolean
    onBusy?: (busy: boolean) => void
    onChange: (next: Selection) => void
  } = $props()

  let items = $state<Item[]>([])
  let addClass = $state(false)
  let showAll = $state(false)
  let expanded = $state(false)
  const optional = $derived(!inSession && !!selection.course && !!account)
  let remove = $state<Item>()
  let busy = $state('')
  const drafts = new SvelteSet<string>()
  $effect(() => { onBusy?.(!!busy || drafts.size>0) })
  let error = $state('')
  let picker=$state<HTMLInputElement>(undefined!)
  let closed = false
  const classes = $derived(items.filter(item => item.type === 'class'))
  const files = $derived(items.filter(item => item.type === 'file'))
  const current = $derived(classes.find(item => item.name === selection.course))
  const selected = $derived(selection.materials)
  const source = (item: Material) => item.sourceId ?? item.id
  const chosen = (id: string) => selected.find(item => source(item) === id)
  const visible = $derived(files.filter(file => !current || showAll || file.course === current.id || chosen(file.id)))
  const tokens = $derived(selected.reduce((total, item) => total + item.tokens, 0))

  onMount(() => {
    void run('Opening files…', async () => {
      items = (await command<{items: Item[]}>('list', { account })).items
    })
    return () => { closed = true; onBusy?.(false) }
  })

  async function run(label: string, task: () => Promise<void>) {
    if (busy) return false
    error = ''
    busy = label
    try {
      await task()
      return true
    } catch (err) {
      error = err instanceof Error ? err.message : 'Cannot access the saved materials. Try again.'
      return false
    } finally {
      busy = ''
    }
  }

  function course(title: string) {
    if (closed) return
    error = ''
    remove = undefined
    showAll = false
    expanded = !!selected.length
    onChange({ course: title, materials: selected })
  }

  function created(entry:Item, files:Item[]) {
    items.unshift(entry,...files)
    course(entry.name)
    addClass=false
  }

  async function upload() {
    const list = Array.from(picker.files || [])
    picker.value = ''
    await run('Saving files…', async () => {
      for (const file of list) {
        if (closed) return
        try {
          const entry = await uploadFile(account, current?.id, file)
          if(!items.some(row=>row.id===entry.id))items.unshift(entry)
        } catch (err) {
          error += file.name + ' — ' + (err instanceof Error ? err.message : 'Cannot save this file.') + ' '
        }
      }
    })
  }

  async function toggle(id: string, first?: number, last?: number) {
    error = ''
    remove = undefined
    const previous=chosen(id)
    if (previous && first === undefined) {
      onChange({ ...selection, materials: selected.filter(item => source(item) !== id) })
      return true
    }
    const file = items.find(item=>item.id===id)
    const count = first && last ? last-first+1 : file?.pages
    const unit = pageUnit(file?.name??'').toLowerCase()
    return run(count ? 'Preparing '+count+' '+unit+(count===1?'':'s')+'…' : 'Checking the file…', async () => {
      const item = await prepare(account, id, first, last)
      if (closed) return
      if (tokens - (previous?.tokens ?? 0) + item.tokens > remaining) {
        throw new Error('This file needs about ' + item.tokens.toLocaleString() +
          ' tokens. Select fewer pages or files, or use a shorter excerpt.')
      }
      const materials = previous ? selected.map(old=>source(old)===id ? item : old) : [...selected,item]
      checkSelection(materials)
      onChange({ ...selection, materials })
    })
  }

  function deleteItem(item: Item) {
    void run('Deleting…', async () => {
      await command('delete', { account, id: item.id })
      items = items.filter(row => row.id !== item.id)
      if (item.type === 'class') course('')
      remove = undefined
    })
  }
</script>

<fieldset disabled={!!busy}>
  {#if !inSession}
    <div class="heading">
      <label for="course">Class</label>
      <button type="button" class="link" aria-haspopup="dialog" onclick={() => { addClass = true; error = ''; remove = undefined }}>
        <Icon name="plus" size={15}/>New class
      </button>
    </div>
    <div class="row">
      <select use:dropdown id="course" value={selection.course} onchange={event => course(event.currentTarget.value)}>
        <option value="">No class</option>
        {#each classes as item (item.id)}<option value={item.name}>{item.name}</option>{/each}
      </select>
      {#if current && !files.some(file => file.course === current?.id)}
        <button type="button" class="icon" aria-label="Delete empty class" onclick={() => remove = current}>
          <Icon name="clear" size={17}/>
        </button>
      {/if}
    </div>
  {/if}

  {#if optional}
    <button class="attachments" type="button" aria-label="Attach files" aria-expanded={expanded}
      disabled={!!drafts.size} onclick={()=>{expanded=!expanded;remove=undefined}}>
      <Icon name={expanded?'down':'right'} size={14}/>Attach files <span>Optional</span>
    </button>
  {/if}
  {#if !optional || expanded}
    <div class="heading" class:spaced={!inSession}>
      <span>{inSession && selection.course ? selection.course : 'Saved files'}</span>
      {#if current && files.some(file => file.course !== current?.id)}
        <button type="button" class="link" onclick={() => showAll = !showAll}>{showAll ? 'Class files' : 'All files'}</button>
      {/if}
    </div>
    <input hidden bind:this={picker} type="file" multiple accept={fileTypes} onchange={upload}/>
    <button type="button" class="upload" onclick={() => picker.click()}>
      <Icon name="upload" size={18}/>
      <span>Upload files</span>
    </button>
    {#if visible.length || selected.length}
      <div class="files">
        {#each visible as file (file.id)}
          <FileRow {file} course={classes.find(row => row.id === file.course)?.name || ''}
            chosen={chosen(file.id)} onDraft={pending=>pending ? drafts.add(file.id) : drafts.delete(file.id)}
            onToggle={(first, last) => toggle(file.id, first, last)} onDelete={() => remove = file}/>
        {/each}
        {#each selected.filter(item => !files.some(file => file.id === source(item))) as item (item.id)}
          <label class="missing"><input type="checkbox" checked onchange={() => toggle(source(item))}/>{item.name}</label>
        {/each}
      </div>
    {/if}
  {/if}
  {#if remove}
    {@const target = remove}
    <div class="confirm">
      <span>Delete “{target.name}” from {account ? 'this account' : 'this Mac'}?</span>
      <button type="button" class="link" onclick={() => remove = undefined}>Cancel</button>
      <button type="button" class="link danger" onclick={() => deleteItem(target)}>Delete</button>
    </div>
  {/if}
  {#if busy || drafts.size || selected.length}
    <p role="status">{busy || (drafts.size ? 'Apply or cancel the page range.' :
      selected.length + ' selected · ≈ ' + tokens.toLocaleString() + ' tokens')}</p>
  {/if}
  {#if error}<p role="alert">{error}</p>{/if}
</fieldset>
{#if addClass}
  <NewClass {account} {created} close={()=>addClass=false}/>
{/if}

<style>
  fieldset { border: 0; min-width: 0; margin: 0; padding: 0; font-size: 14px; line-height: 1.4; }
  .heading, .row, .confirm, .missing { display: flex; align-items: center; gap: 9px; }
  .heading { font-weight: 600; justify-content: space-between; margin-bottom: 7px; overflow-wrap: anywhere; }
  .heading.spaced { margin-top: 13px; }
  .attachments {margin-top:14px; gap:6px; font-weight:550; min-height:24px; width:100%; justify-content:flex-start}
  .attachments span {margin-left:auto; color:var(--muted); font-size:12px; font-weight:400}
  .link { gap: 4px; flex: none; color: var(--blue); font-size: 13px; font-weight: 500; padding: 3px 0; }
  .link:hover { text-decoration: underline; }
  select {flex:1; height:38px}
  .upload { width: 100%; padding: 12px; border: 1px dashed #8296a9; background: #e8eff538;
    border-radius: 10px; color: var(--blue); font-weight: 550; gap: 11px; text-align: left; }
  .upload:hover:not(:disabled) { background: #e8eff5a8; }
  .files { max-height: max(190px, 28vh); overflow: auto; margin-top: 4px; }
  .missing { overflow-wrap: anywhere; padding: 7px 0; }
  .confirm { margin-top: 9px; font-size: 13px; overflow-wrap: anywhere; }
  .confirm span { flex: 1; }
  p { margin: 11px 0 3px; font-size: 13px; }
  [role='status'] { font-weight: 550; font-variant-numeric: tabular-nums; }
  [role='alert'], .danger { color: var(--red); overflow-wrap: anywhere; }
</style>