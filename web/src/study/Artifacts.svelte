<script lang="ts">
  import Icon from '../Icon.svelte'
  import Modal from '../Modal.svelte'
  import {command} from '../materials'
  import {dropdown} from '../dropdown'
  import {artifactKinds, type Activity as Item, type Artifact} from '../types'
  import Activity from './Activity.svelte'
  let {account,course,items=$bindable(),start,busy}:{account:string;course:string;items:Item[];
    start:(item?:Item,request?:string)=>void;busy:boolean}=$props()
  let query=$state('')
  let filtering=$state(false)
  let removing=$state<Item>()
  let preview=$state<Artifact>()
  let making=$state(false)
  let kind=$state<keyof typeof artifactKinds>('quiz')
  let topic=$state('')
  let working=$state(false)
  let error=$state('')
  let filter=$state<HTMLInputElement>()
  const visible=$derived(items.filter(item=>query.toLowerCase().trim().split(/\s+/).every(
    word=>(item.title+' '+item.description+' '+item.kind).toLowerCase().includes(word))))
  async function show(item:Item){
    if(working)return
    working=true
    error=''
    try{preview=await command<Artifact>('get_artifact',{id:item.id,course,account})}
    catch(e){error=(e as Error).message}
    finally{working=false}
  }
  async function remove(item:Item){
    working=true
    error=''
    try{
      await command('delete_artifact',{account,course,id:item.id})
      items=items.filter(i=>i.id!==item.id)
      removing=undefined
      if(!items.length){filtering=false;query=''}
    }catch(e){error=(e as Error).message}
    finally{working=false}
  }
  function create(e:SubmitEvent){
    e.preventDefault()
    if(!topic.trim()||busy)return
    making=false
    start(undefined,'Create a reusable '+artifactKinds[kind].toLowerCase()+' activity on '+topic.trim()+'. Save it to this class and open it.')
  }
</script>

<section aria-label="Artifacts">
  <header>
    <h2>Artifacts</h2>
    {#if items.length}
      <button class="icon" title="Search artifacts" aria-label="Search artifacts" aria-expanded={filtering}
        onclick={()=>{filtering=!filtering;query='';requestAnimationFrame(()=>filter?.focus())}}>
        <Icon name="search" size={15}/>
      </button>
    {/if}
    <button class="icon" aria-label="New artifact" title="New artifact" disabled={busy} onclick={()=>{making=true;error=''}}><Icon name="plus" size={17}/></button>
  </header>
  {#if filtering}<input type="search" aria-label="Filter artifacts" placeholder="Find an artifact" bind:this={filter} bind:value={query}/>{/if}
  {#each visible as item (item.id)}
    <div class="row">
      <button class="title" onclick={()=>show(item)} disabled={working} title={item.description}>
        <Icon name={item.kind} size={17}/><span>{item.title}<small>{artifactKinds[item.kind]}</small></span>
      </button>
      <button class="icon play" aria-label={'Start session with '+item.title} title="Start session" disabled={busy}
        onclick={()=>start(item)}><Icon name="play" size={16}/></button>
    </div>
  {:else}
    {#if query}<p>No matches</p>
    {:else}<button class="link" disabled={busy} onclick={()=>{kind='quiz';making=true}}>Create a quiz <Icon name="arrow" size={14}/></button>{/if}
  {/each}
  {#if error&&!removing}<p class="error" role="alert">{error}</p>{/if}
</section>
{#if preview}
  {@const item=preview}
  <Modal title={item.title} width={650} close={()=>preview=undefined}>
    <Activity {item}/>
    <div class="actions-end">
      <button class="quiet danger" onclick={()=>{removing=item;preview=undefined}}>Delete</button>
      <button class="primary" disabled={busy} onclick={()=>{start(item);preview=undefined}}>Start session <Icon name="forward" size={18}/></button>
    </div>
  </Modal>
{:else if removing}
  {@const item=removing}
  <Modal title="Delete this artifact?" width={400} close={()=>{if(!working)removing=undefined}}>
    <p>{item.title}</p>
    {#if error}<p class="error" role="alert">{error}</p>{/if}
    <div class="actions-end">
      <button class="quiet" disabled={working} onclick={()=>removing=undefined}>Cancel</button>
      <button class="primary danger" disabled={working} onclick={()=>remove(item)}>Delete</button>
    </div>
  </Modal>
{:else if making}
  <Modal title="New artifact" width={414} close={()=>making=false}>
    <form onsubmit={create}>
      <label>Type
        <select use:dropdown bind:value={kind}>
          {#each Object.entries(artifactKinds) as [key,title]}<option value={key}>{title}</option>{/each}
        </select>
      </label>
      <label>Topic<input bind:value={topic} placeholder="e.g. Area and perimeter" maxlength="180" required/></label>
      <div class="actions-end">
        <button type="button" class="quiet" onclick={()=>making=false}>Cancel</button>
        <button class="primary" disabled={!topic.trim() || busy}>Create with Hoot</button>
      </div>
    </form>
  </Modal>
{/if}
<style>
  section {margin-top:33px}
  header,.row {display:flex;align-items:center;border-bottom:1px solid var(--line)}
  header {padding-bottom:8px;border-color:#52665f36}
  h2 {font-size:22px;margin-right:auto}
  .icon,small {color:var(--muted)}
  .row {gap:6px}
  .row:hover {background:#fffdf795}
  .title {flex:1;min-width:0;text-align:left;justify-content:flex-start;gap:11px;line-height:1.35;padding:12px 3px}
  .title span,p {min-width:0;overflow-wrap:anywhere}
  .title :global(svg),.link,.play:hover {color:var(--teal,#295e58)}
  small {display:block;font-size:12px;margin-top:2px;font-weight:400}
  .link {font-size:13px;padding:14px 0}
  label {display:grid;gap:7px;margin-top:14px;font-size:14px}
  input {background:#fffefa;border:1px solid var(--line);border-radius:9px;width:100%;padding:10px 12px;min-width:0}
  input[type=search] {margin-top:12px;font-size:13px}
  input:focus-visible {outline:none;border-color:#879990}
  .quiet.danger {margin-right:auto;color:var(--red)}
  .error {margin-top:8px}
</style>
