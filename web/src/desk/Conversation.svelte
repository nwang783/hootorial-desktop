<script lang="ts">
  import { tick } from 'svelte'
  import Icon from '../Icon.svelte'
  import type { ChatFile } from '../types'
  import Reader from '../study/Reader.svelte'
  import FileMessage from './FileMessage.svelte'
  import Message from './Message.svelte'
  import SessionActions from './SessionActions.svelte'
  import Progress from './Progress.svelte'
  import type { DeskModel } from './model.svelte'
  let { desk, visible, account }: {desk: DeskModel; visible:boolean; account:string} = $props()
  let chat: HTMLElement
  let reading = $state<ChatFile>()
  let dragging = $state(false)
  const canDrop = $derived(visible && !desk.paused && !desk.sheet && !reading)

  function drag(event:DragEvent) {
    const data = event.dataTransfer
    if (!data || (!data.types.includes('Files') && !data.files.length)) return
    event.preventDefault()
    const inside = canDrop && event.composedPath().includes(chat)
    dragging = inside && event.type!=='drop'
    if (event.type==='drop') {
      if (inside) attach(data.files)
    } else data.dropEffect=inside?'copy':'none'
  }
  function leave(event:DragEvent) {
    if (!(event.relatedTarget instanceof Node) || !chat.contains(event.relatedTarget)) dragging=false
  }
  function paste(event:ClipboardEvent) {
    const files=event.clipboardData?.files
    if (!canDrop || !files?.length || !event.composedPath().includes(chat)) return
    event.preventDefault()
    attach(files,true)
  }
  function attach(files:FileList, pasted=false) {
    follow=true
    desk.dropFiles(account, Array.from(files, file=>{
      if ((!file.name.includes('.') || (pasted && file.name==='image.png')) && /^image\/(png|jpeg|webp)$/.test(file.type)) {
        const name='Screenshot '+new Date().toTimeString().slice(0,8).replaceAll(':','.')
        return new File([file],name+'.'+file.type.slice(6),{type:file.type})
      }
      return file
    }))
    input.focus({preventScroll:true})
  }
  let text = $state('')
  let log: HTMLElement
  let input: HTMLTextAreaElement
  let follow = true
  let contentHeight = $state(0)
  export async function focus() { await tick(); input.focus() }
  $effect(() => {
    void desk.entries.length
    void contentHeight
    if (visible && follow) void tick().then(() => log.scrollTop = log.scrollHeight)
  })
  function fit() {
    input.style.height = 'auto'
    input.style.height = Math.min(150,input.scrollHeight)+'px'
  }
  function submit(event:Event) {
    event.preventDefault()
    if (!text.trim() || desk.paused || desk.uploading) return
    follow = true
    void desk.ask(text)
    text = ''
    void tick().then(fit)
    input.focus()
  }
</script>
<svelte:window ondragenter={drag} ondragover={drag} ondrop={drag} ondragleave={leave} ondragend={()=>dragging=false} onpaste={paste}/>
<aside aria-label="Conversation" bind:this={chat}>
  {#if dragging && canDrop}
    <div class="drop"><Icon name="upload" size={24}/>Drop files here</div>
  {/if}
  <div class="log" role="log" bind:this={log} onscroll={() => follow = log.scrollHeight - log.scrollTop - log.clientHeight < 40}>
    <div class="messages" bind:clientHeight={contentHeight}>
      {#each desk.entries as entry, i (i)}
        {#if entry.who === 'File'}
          <FileMessage file={entry.file} open={()=>reading=entry.file}
            material={desk.config.selection.materials.find(m=>(m.sourceId??m.id)===entry.file.id)}/>
        {:else if entry.who === 'Hoot'}
          <Message text={entry.text}/>
        {:else}<p class="you" aria-label={'You: ' + entry.text}>{entry.text}</p>{/if}
        {#if desk.interruptions.has(i)}
          <small class:mine={entry.who==='You'}>{desk.interruptions.get(i)}
            {#if entry.who==='You'}<button disabled={desk.paused} onclick={()=>desk.ask(entry.text)}>Ask again</button>{/if}
          </small>
        {/if}
      {/each}
      {#if desk.uploading}
        <div class="uploading" role="status"><Icon name="upload" size={15}/><span>Uploading {desk.uploading}</span></div>
      {/if}
      {#if visible}<Progress {desk}/>{/if}
    </div>
  </div>
  {#if visible}<SessionActions {desk}/>{/if}
  <form onsubmit={submit}>
    <button type="button" class="icon materials" aria-label="Materials" title="Materials" disabled={desk.paused || !!desk.uploading}
      onclick={()=>desk.open('materials')}>
      <Icon name="file" size={18}/>
      {#if desk.config.selection.materials.length}<b>{desk.config.selection.materials.length}</b>{/if}
    </button>
    <textarea rows="1" bind:this={input} aria-label={desk.local?'Quick note':'Question'} disabled={desk.paused} maxlength="3000"
      placeholder={desk.local?'Note…':'Ask Hoot…'} bind:value={text} oninput={fit}
      onkeydown={e=>{if(e.key==='Enter' && !e.shiftKey && !e.isComposing)submit(e)}}></textarea>
    <button class="primary compact-action" aria-label={desk.local?'Save note':'Send'} disabled={!text.trim() || desk.paused || !!desk.uploading}><Icon name="up" size={17}/></button>
  </form>
</aside>
{#if reading}
  <Reader file={reading} {account} initial={1} close={()=>reading=undefined}/>
{/if}
<style>
  .drop {position:absolute; inset:6px 10px 12px; z-index:8; pointer-events:none; display:flex; gap:12px;
    flex-direction:column; align-items:center; justify-content:center; color:var(--blue); border-radius:16px;
    background:#f6f8f1ed; border:1.5px dashed #568078; font:21px var(--serif)}
  .uploading {display:flex; max-width:92%; align-items:center; align-self:flex-end; gap:8px;
    font:13px var(--sans); color:var(--muted)}
  .uploading span {min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap}
  aside {position:relative;display:flex; flex-direction:column; flex:1; min-height:0}
  .materials {position:relative; color:var(--muted); flex:none}
  .materials b {position:absolute; top:-1px; right:-2px; min-width:14px; border-radius:10px; font:10px/14px var(--sans); color:white; background:var(--green)}
  .log {flex:1; min-height:0; overflow:auto; padding:12px 22px 22px}
  .messages {display:flex; flex-direction:column; gap:19px}
  p {color:var(--ink); overflow-wrap:anywhere; white-space:pre-wrap}
  .you {align-self:flex-end; max-width:91%; background:#e5ede6; font:14px/1.5 var(--sans); padding:10px 14px; border-radius:16px 16px 4px 16px}
  small {color:var(--muted); font:12px var(--sans); margin-top:-13px}
  small.mine {align-self:flex-end}
  small button {font:inherit; font-weight:600; color:var(--green); padding:3px 0 3px 6px}
  form {display:flex; align-items:flex-end; gap:6px; padding:9px 10px 9px 8px; margin:0 16px 18px; border-radius:17px; border:1px solid #2c3d362c; background:#fffefa; box-shadow:0 2px 5px #1f3a2907}
  form:focus-within {border-color:#96948d}
  textarea {flex:1; min-width:0; border:0; outline:none; color:var(--ink); font:15px/22px var(--sans); padding:5px 0; background:transparent; resize:none}
  form textarea:focus-visible {outline:none}
  form button,form .primary {border-radius:50%; min-height:32px; width:32px; height:32px; padding:0}
  form .primary:disabled {opacity:1; background:#e6ebe4; color:#83928c; box-shadow:none}
</style>
