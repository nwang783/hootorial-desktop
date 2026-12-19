<script lang="ts">
  import {dropdown} from '../dropdown'
  import {onMount,tick,untrack} from 'svelte'
  import Icon from '../Icon.svelte'
  import Modal from '../Modal.svelte'
  import {command,type Item} from '../materials'

  let {account,initial='',close}:{account:string;initial?:string;close:()=>void}=$props()
  type Rule={id:string;course:string;rule:string}
  let rules=$state<Rule[]>([])
  let classes=$state<Item[]>([])
  let course=$state(untrack(()=>initial))
  let id=$state('')
  let text=$state('')
  let field:HTMLInputElement
  let error=$state('')
  let busy=$state(true)
  const used=$derived(rules.reduce((n,row)=>n+(row.id===id?0:Array.from(row.rule).length),Array.from(text.trim()).length))
  const full=$derived(!id && rules.length>=12)
  onMount(()=>{void load()})
  async function load(){
    try{
      const data=await command<{rules:Rule[];classes:Item[]}>('preferences',{account})
      rules=data.rules
      classes=data.classes
    }catch(e){error=(e as Error).message}
    finally{busy=false}
  }
  function edit(row?:Rule){
    id=row?.id??''
    text=row?.rule??''
    course=row?.course??initial
    error=''
    void tick().then(()=>field?.focus())
  }
  async function save(e:SubmitEvent){
    e.preventDefault()
    if(busy||!text.trim()||full||used>1200)return
    busy=true
    error=''
    try{
      const saved=await command<Rule>('save_preference',{account,course,rule:text,id:id||undefined})
      if(id)rules=rules.map(row=>row.id===saved.id?saved:row)
      else rules.push(saved)
      edit()
    }catch(e){error=(e as Error).message}
    finally{busy=false}
  }
  async function remove(row:Rule){
    busy=true
    try{
      await command('delete_preference',{account,id:row.id})
      rules=rules.filter(r=>r.id!==row.id)
      if(id===row.id)edit()
    }catch(e){error=(e as Error).message}
    finally{busy=false}
  }
</script>

<Modal title="Tutor preferences" width={486} {close}>
  <form onsubmit={save}>
    <input bind:this={field} aria-label="Preference" placeholder="e.g. Give me one hint at a time" bind:value={text}
      maxlength="180" autocomplete="off" disabled={busy || full}/>
    <div class="controls">
      <select use:dropdown bind:value={course} disabled={busy} aria-label="Applies to">
        <option value="">All classes</option>
        {#each classes as item}<option value={item.id}>{item.name}</option>{/each}
      </select>
      {#if id}<button type="button" class="quiet" disabled={busy} onclick={()=>edit()}>Cancel</button>{/if}
      <button class="primary compact-action" disabled={busy||!text.trim()||full||used>1200}>{id?'Save':'Add'}</button>
    </div>
    {#if error}<p class="error" role="alert">{error}</p>{/if}
  </form>
  <div class="rules">
    {#each rules as row (row.id)}
      <div class="rule">
        <button disabled={busy} onclick={()=>edit(row)} aria-label={'Edit '+row.rule}>
          <small>{row.course?classes.find(c=>c.id===row.course)?.name:'All classes'}</small>{row.rule}
        </button>
        <button class="icon" disabled={busy} aria-label={'Remove '+row.rule} onclick={()=>remove(row)}><Icon name="trash" size={15}/></button>
      </div>
    {/each}
  </div>
  <footer><small>From your next session</small><small class:limit={used>1200}>{rules.length}/12 · {used}/1,200</small></footer>
</Modal>
<style>
  form {display:grid; gap:10px}
  input {border:1px solid var(--line); border-radius:9px; background:#fffefa; padding:10px 12px; min-width:0}
  input:focus-visible {outline:none; border-color:#8c9891}
  select {height:33px; font-size:13px; max-width:58%; margin-right:auto}
  .controls,.rule,footer {display:flex; align-items:center; gap:8px}
  .controls button {min-height:33px}
  .rules {max-height:37svh; overflow:auto; margin-top:20px}
  .rule {border-top:1px solid var(--line)}
  .rule button:first-child {display:grid; flex:1; justify-content:start; text-align:left; padding:12px 2px; gap:3px; line-height:1.4; overflow-wrap:anywhere; min-width:0}
  .rule button:first-child:hover {color:var(--green)}
  small,.icon {color:var(--muted)}
  small {font-size:12px; font-weight:400}
  .limit,.icon:hover {color:var(--red)}
  footer {justify-content:space-between; border-top:1px solid var(--line); padding-top:13px}
</style>
