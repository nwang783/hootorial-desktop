<script lang="ts" module>
  export type Topic={id:string;name:string;correct:number}
</script>
<script lang="ts">
  import {tick} from 'svelte'
  import {command} from '../materials'
  import Icon from '../Icon.svelte'
  let {topics=$bindable(),course,account}:{topics:Topic[];course:string;account:string}=$props()
  let selected=$state<Topic>()
  let adding=$state(false)
  let name=$state('')
  let filter=$state('')
  let field=$state<HTMLInputElement>()
  let busy=$state(false)
  let error=$state('')
  function open(item?:Topic){
    error=''
    selected=item
    name=item?.name??''
    adding=true
    void tick().then(()=>{field?.focus();field?.select()})
  }
  async function change(remove=false){
    if(busy||(!remove&&!name.trim()))return
    busy=true
    try{
      await command(remove?'delete_topic':'save_topic',{course,account,name,id:selected?.id})
      topics=(await command<{topics:Topic[]}>('class_info',{account,course})).topics
      adding=false
      filter=''
      error=''
    }catch(e){error=(e as Error).message}
    finally{busy=false}
  }
</script>
<section aria-label="Topics to review">
  <header><h2>Topics to review</h2>
    <button class="icon" title="Add topic" aria-label="Add topic" onclick={()=>open()} disabled={busy || topics.length>=200}><Icon name="plus" size={17}/></button>
  </header>
  {#if adding}
    <form onsubmit={e=>{e.preventDefault();void change()}}>
      <input aria-label="Topic" placeholder="Topic" bind:this={field} bind:value={name} maxlength="100"
        onkeydown={e=>{if(e.key==='Escape')adding=false}} disabled={busy}/>
      <div>
        {#if selected}<button class="icon" type="button" aria-label="Remove topic" disabled={busy} onclick={()=>change(true)}><Icon name="trash" size={15}/></button>{/if}
        <button class="quiet" type="button" disabled={busy} onclick={()=>adding=false}>Cancel</button>
        <button class="primary compact-action" disabled={busy||!name.trim()}>{selected?'Save':'Add'}</button>
      </div>
    </form>
  {/if}
  {#if error}<p class="error" role="alert">{error}</p>{/if}
  {#if topics.length>8}<input type="search" aria-label="Filter topics" placeholder="Filter topics" bind:value={filter}/>{/if}
  {#each topics.filter(t=>t.name.toLowerCase().includes(filter.toLowerCase())) as topic (topic.id)}
    <button class="topic" aria-label={'Edit topic '+topic.name} title={topic.correct+' of 2 correct'} onclick={()=>open(topic)} disabled={busy}>
      <span>{topic.name}</span><small>{topic.correct}/2</small>
    </button>
  {:else}{#if !adding}
    <p>{filter?'No matches':'No topics yet'}</p>
  {/if}{/each}
</section>
<style>
  header,.topic,form div {display:flex;align-items:center;justify-content:space-between}
  header {padding-bottom:8px; border-bottom:1px solid #52665f36}
  h2 {font-size:22px}
  .icon {color:var(--muted)}
  input {min-width:0; width:100%; padding:9px; border-radius:8px; background:#fffefa; border:1px solid var(--line); font-size:14px; margin-top:10px}
  form div {justify-content:flex-end; gap:6px; margin:7px 0}
  form button {font-size:13px; min-height:30px}
  form .icon {margin-right:auto;color:var(--red)}
  .topic {width:100%; text-align:left; padding:12px 2px; border-bottom:1px solid var(--line); line-height:1.45}
  .topic span {overflow-wrap:anywhere; min-width:0}
  .topic:hover {background:#fffdf795}
  small,p {font:13px var(--sans); color:var(--muted)}
  p {margin-top:14px}
  .error {color:var(--red)}
</style>
