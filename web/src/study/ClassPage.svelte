<script lang="ts">
  import {dropdown} from '../dropdown'
  import {onMount} from 'svelte'
  import Icon from '../Icon.svelte'
  import Modal from '../Modal.svelte'
  import {command, pageUnit, fileTypes, uploadFile, type Item} from '../materials'
  import LibraryActions,{type Edit} from '../LibraryActions.svelte'
  import type {Chat} from '../chats'
  import Artifacts from './Artifacts.svelte'
  import type {Activity} from '../types'
  import Topics,{type Topic} from './Topics.svelte'
  import Reader from './Reader.svelte'
  let {account,group,chats,start,resume,edit,home,busy,practice}:{
    practice:(item?:Activity,request?:string)=>void
    account:string;group:Item;chats:Chat[];start:()=>void;resume:(c:Chat)=>void;edit:(e:Edit)=>void;home:()=>void;busy:boolean
  }=$props()
  type States=Record<string,string>
  type Results={hits:{file:string;name:string;page:number;excerpt:string}[];next_offset:number|null;indexing:boolean}
  const course=$derived(group.id)
  const list=$derived(chats.filter(c=>c.course===group.name))
  const day = new Intl.DateTimeFormat(undefined,{month:'short',day:'numeric'})
  let files=$state<Item[]>([])
  let topics=$state<Topic[]>([])
  let artifacts=$state<Activity[]>([])
  let status=$state<States>({})
  let reading=$state<{file:Item;page:number}>()
  let deleting=$state<Item>()
  let query=$state('')
  let vector=$state(false)
  let results=$state<Results>()
  let offset=$state(0)
  let searching=$state(false)
  let picker:HTMLInputElement
  let working=$state(false)
  let error=$state('')
  let searchError=$state('')
  let revision=0
  let loaded=$state(false)
  let all=$state(false)
  let refresh=$state(0)
  const indexing=$derived(Object.values(status).some(s=>s==='indexing'||s==='embedding'))
  async function load(){
    const data=await command<{files:Item[];topics:Topic[];artifacts:Activity[];status:States}>('class_info',{account,course})
    files=data.files
    topics=data.topics
    artifacts=data.artifacts??[]
    status=data.status
    loaded=true
    refresh++
  }
  onMount(()=>{void load().catch(e=>error=e.message)})
  $effect(()=>{
    if(!indexing)return
    const id=course
    const timer=setInterval(()=>{
      command<States>('index_status',{account,course:id}).then(next=>{
        if(Object.keys(next).some(k=>next[k]!==status[k]))refresh++
        status=next
      },()=>clearInterval(timer))
    },2000)
    return ()=>clearInterval(timer)
  })
  $effect(()=>{
    const text=query.trim(), semantic=vector, from=offset, id=course
    void refresh
    const ticket=++revision
    searchError=''
    results=undefined
    searching=!!text
    if(!text)return
    const timer=setTimeout(()=>{
      command<Results>('search_class',{account,course:id,query:text,offset:from,vector:semantic})
        .then(data=>{if(ticket===revision)results=data},e=>{if(ticket===revision)searchError=e.message})
        .finally(()=>{if(ticket===revision)searching=false})
    },semantic?400:170)
    return ()=>clearTimeout(timer)
  })
  async function modify(action:()=>Promise<void>){
    working=true
    error=''
    try{await action()}catch(e){error=(e as Error).message}
    try{await load()}catch(e){error=(e as Error).message}
    finally{working=false}
  }
  function upload(){
    const chosen=Array.from(picker.files??[])
    picker.value=''
    query=''
    void modify(async()=>{for(const file of chosen)await uploadFile(account,course,file)})
  }
  function remove(file:Item){
    deleting=undefined
    void modify(async()=>{await command('delete',{account,id:file.id})})
  }
  function read(id:string,page=1){
    const file=files.find(f=>f.id===id)
    if(file)reading={file,page}
  }
</script>
<main>
  <div class="drag" data-tauri-drag-region></div>
  <div class="page">
    <button class="back" onclick={home}><Icon name="left" size={15}/>Dashboard</button>
    <header>
      <h1>{group.name}</h1>
      <button class="primary feature" disabled={busy} onclick={start}>New chat <Icon name="compose" size={17}/></button>
    </header>
    <div class="columns">
      <div>
        <section aria-label="Class chats">
          <div class="heading">
            <h2>Chats</h2>
            {#if list.length>5}<button class="link" onclick={()=>all=!all}>{all?'Show less':'Show all ('+list.length+')'}</button>{/if}
          </div>
          {#each list.slice(0,all?list.length:5) as chat (chat.id)}
            <div class="row library-row">
              <button class="entry" disabled={busy} onclick={()=>resume(chat)} aria-label={'Open '+chat.title}>
                <span>{chat.title}</span><small>{day.format(chat.updated)}</small>
              </button>
              <LibraryActions kind="chat" id={chat.id} name={chat.title} {edit} recent/>
            </div>
          {:else}<p>No chats yet</p>{/each}
        </section>
        <section aria-label="Class materials">
          <div class="heading">
            <h2>Materials</h2>
            <button class="link" disabled={working} onclick={()=>picker.click()}><Icon name="upload" size={15}/>{working?'Saving…':'Upload'}</button>
            <input hidden type="file" aria-label="Upload materials" bind:this={picker} accept={fileTypes} multiple onchange={upload}/>
          </div>
          {#if error}<p class="error" role="alert">{error}</p>{/if}
          {#if files.length}
            <div class="search">
              <Icon name="search" size={16}/>
              <input type="search" aria-label="Search materials" placeholder="Search materials" bind:value={query} oninput={()=>offset=0} maxlength="240"/>
              <select use:dropdown aria-label="Search method" bind:value={vector} onchange={()=>offset=0}>
                <option value={false}>Keywords</option><option value={true}>Meaning</option>
              </select>
            </div>
          {/if}
          {#if query.trim()}
            {#if searching}<p>Searching…</p>
            {:else if searchError}<p class="error">{searchError}</p>
            {:else if results}
              {#each results.hits as hit}
                <button class="hit" onclick={()=>read(hit.file,hit.page)}>
                  <span>{hit.name}</span>
                  {#if files.find(f=>f.id===hit.file)?.pages}<small>{pageUnit(hit.name)} {hit.page}</small>{/if}
                  {#if hit.excerpt}<p>{hit.excerpt}</p>{/if}
                </button>
              {:else}<p>{results.indexing?'Indexing…':'No matches'}</p>{/each}
              {#if offset||results.next_offset}
                <div class="pager">
                  <button class="link" disabled={!offset} onclick={()=>offset=Math.max(0,offset-3)}>Previous</button>
                  <button class="link" disabled={!results.next_offset} onclick={()=>offset=results?.next_offset??0}>Next</button>
                </div>
              {/if}
            {/if}
          {:else}
            {#each files as file (file.id)}
              {@const state=status[file.id]}
              <div class="row">
                <button class="entry" onclick={()=>read(file.id)} title={file.name}>
                  <Icon name="file" size={16}/><span>{file.name}</span>
                  {#if state==='indexing'||state==='embedding'}<small>Indexing…</small>
                  {:else if state==='too_large'}<small>Too large to index</small>
                  {:else if state==='ready' && file.pages}<small>{file.pages} {pageUnit(file.name).toLowerCase()}{file.pages===1?'':'s'}</small>{/if}
                </button>
                {#if state==='failed'||state==='keyword_only'}
                  <button class="link" disabled={working} title="Retry indexing" onclick={()=>modify(async()=>{
                    await command('retry_index',{account,course,id:file.id})
                  })}>{state==='failed'?'Retry':'Keywords only'} <Icon name="refresh" size={13}/></button>
                {/if}
                <button class="icon remove" disabled={working} aria-label={'Delete file '+file.name} onclick={()=>deleting=file}><Icon name="trash" size={14}/></button>
              </div>
            {:else}{#if loaded}<p>No files yet</p>{/if}{/each}
          {/if}
        </section>
      </div>
      {#if loaded}
        <div>
          <Topics {account} {course} bind:topics/>
          <Artifacts {account} {course} {busy} bind:items={artifacts} start={practice}/>
        </div>
      {/if}
    </div>
  </div>
</main>
{#if reading}
  <Reader file={reading.file} initial={reading.page} {account} close={()=>reading=undefined}/>
{:else if deleting}
  {@const file=deleting}
  <Modal title="Delete this file?" width={400} close={()=>deleting=undefined}>
    <p>{file.name}</p>
    <div class="actions-end">
      <button class="quiet" onclick={()=>deleting=undefined}>Cancel</button>
      <button class="primary danger" onclick={()=>remove(file)}>Delete</button>
    </div>
  </Modal>
{/if}
<style>
  main {height:100svh;overflow:auto; background:linear-gradient(#fefcf6b0,#fefcf6e8 42%,#fefcf6a8); container-type:inline-size}
  .drag {height:52px}
  .page {max-width:1010px; margin:auto; padding:clamp(24px,6svh,74px) clamp(34px,7cqw,80px) 90px}
  header,.row,.heading,.pager {display:flex; align-items:center; justify-content:space-between; gap:10px}
  header {margin:16px 0 36px; gap:24px}
  h1 {font-size:clamp(31px,4.7cqw,43px); overflow-wrap:anywhere; min-width:0}
  header button {padding:0 20px; flex:none; gap:11px}
  .columns {display:grid;grid-template-columns:minmax(0,1.58fr) minmax(205px,1fr);gap:clamp(30px,6cqw,72px)}
  .heading {height:41px; padding-bottom:8px; border-bottom:1px solid #52665f36}
  section+section {margin-top:33px}
  h2 {font-size:22px}
  .row {position:relative; border-bottom:1px solid var(--line)}
  .entry {min-width:0; flex:1; padding:12px 3px; min-height:43px; gap:10px; text-align:left}
  .entry span,.hit span {overflow:hidden; white-space:nowrap; text-overflow:ellipsis; min-width:0; flex:1}
  .row:hover,.hit:hover {background:#fffdf798}
  .link,.back {font-size:13px; color:var(--blue); padding:6px 3px; gap:6px}
  .back {color:var(--muted); padding-left:0}
  .back:hover,.link:hover {color:var(--ink)}
  small,p {font-size:13px; color:var(--muted); font-weight:400; overflow-wrap:anywhere}
  small {white-space:nowrap}
  p {margin-top:12px}
  .search {margin:13px 0 5px; display:flex; align-items:center; padding:0 9px; border-radius:10px; background:#fffefaad; border:1px solid var(--line); color:var(--muted); gap:7px}
  .search input,.search select {font-size:13px; background-color:transparent; border:none; color:var(--ink); height:35px}
  .search input {min-width:0; flex:1; outline:none}
  .search select {height:27px;color:var(--muted);font-size:12px;padding-left:6px;padding-right:21px;background-position:right 2px center}
  .search:focus-within {border-color:#96948d}
  .hit {width:100%; text-align:left; flex-wrap:wrap; padding:12px 3px; border-bottom:1px solid var(--line); gap:6px}
  .hit p {width:100%;margin:0;display:-webkit-box;line-clamp:3;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
  .pager {margin-top:7px}
  .remove {color:var(--muted); opacity:0}
  .row:hover .remove,.row:focus-within .remove {opacity:1}
  .remove:hover {color:var(--red)}
  @media(hover:none){.remove{opacity:1}}
  @container(max-width:650px){.columns{grid-template-columns:1fr}}
</style>
