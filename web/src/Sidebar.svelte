<script lang="ts">
  import {untrack} from 'svelte'
  import NewClass from './materials/NewClass.svelte'
  import Icon from './Icon.svelte'
  import LibraryActions, {type Edit} from './LibraryActions.svelte'
  import {command, type Item} from './materials'
  import type {Chat} from './chats'

  let {account,identity,chats,edit,open=$bindable(),selected=$bindable(),newChat,resume,voice,profile,idle}:{
    account:string; identity:string; chats:Chat[]; selected?:Item; edit:(item:Edit)=>void; open:boolean; newChat:(course?:string)=>void; resume:(chat:Chat)=>void
    voice:()=>void; profile:()=>void; idle:boolean
  }=$props()
  let classes=$state<Item[]>([])
  let closed=$state<string[]>([])
  let adding=$state(false)
  let error=$state('')
  const others=$derived(chats.filter(chat=>!classes.some(group=>group.name===chat.course)))
  $effect(()=>{
    if (!idle) return
    let active=true
    error=''
    command<{items:Item[]}>('list',{account}).then(data=>{
      if(!active)return
      classes=data.items.filter(item=>item.type==='class')
      const current=untrack(()=>selected)
      if(current) selected=classes.find(item=>item.id===current.id)
    },()=>{if(active)error='Could not load classes.'})
    return ()=>{active=false}
  })
  function created(item:Item) {
    classes=[item,...classes.filter(n=>n.id!==item.id)]
    selected=item
    adding=false
  }
  function toggle(group:string) {
    closed=closed.includes(group)?closed.filter(c=>c!==group):[...closed,group]
  }
</script>
{#snippet threads(list:Chat[])}
  {#each list as chat (chat.id)}
    <div class="row thread library-row">
      <button class="target" title={chat.title} onclick={()=>resume(chat)}><span>{chat.title}</span></button>
      <LibraryActions kind="chat" id={chat.id} name={chat.title} {edit}/>
    </div>
  {/each}
{/snippet}

<button class="icon toggle" aria-label={open?'Hide classes':'Show classes'} aria-expanded={open}
  aria-controls="classes" title={(open?'Hide':'Show')+' classes · ⌘B'} onclick={()=>open=!open}>
  <Icon name="sidebar"/>
</button>
<nav id="classes" aria-label="Classes and chats" inert={!open} aria-hidden={!open}>
  <div class="top" data-tauri-drag-region>
    <button class="brand" aria-label="Home" onclick={()=>selected=undefined}><img src="./owl.svg" alt=""/>Hootorial</button>
  </div>
  <button class="new" onclick={()=>newChat(selected?.name)}><Icon name="compose" size={19}/>New chat</button>
  <div class="scroll">
    <div class="heading">
      <span>Classes</span>
      <button class="icon" aria-label="New class" title="New class" aria-haspopup="dialog"
        onclick={()=>{error='';adding=true}}><Icon name="plus" size={16}/></button>
    </div>
    {#if error}<p class="error" role="alert">{error}</p>{/if}
    {#each classes as item (item.id)}
      {@const group=item.name}
      {@const expanded=!closed.includes(item.id)}
      <div class="row folder library-row" class:selected={item.id===selected?.id}>
        <button class="disclose" aria-label={(expanded?'Collapse ':'Expand ')+group} aria-expanded={expanded} onclick={()=>toggle(item.id)}>
          <Icon name={expanded?'down':'right'} size={13}/>
        </button>
        <button class="target" aria-current={item.id===selected?.id?'page':undefined} title={group} onclick={()=>selected=item}>
          <Icon name={expanded?'folderOpen':'folder'} size={17}/><span>{group}</span>
        </button>
        <button class="extra" title="New chat" aria-label={'New chat in '+group} onclick={()=>newChat(group)}>
          <Icon name="compose" size={16}/>
        </button>
        <LibraryActions kind="class" id={item.id} name={group} {edit}/>
      </div>
      {#if expanded}
        {#if !chats.some(c=>c.course===group)}<small>No chats</small>{/if}
        {@render threads(chats.filter(c=>c.course===group))}
      {/if}
    {/each}
    {#if others.length}
      <div class="heading"><span>Other chats</span></div>
      <div class="other">{@render threads(others)}</div>
    {/if}
  </div>
  <div class="bottom">
    <button class="target" aria-label="Account" title={identity} onclick={profile}><Icon name="user" size={17}/><span>{identity}</span></button>
    <button class="icon" aria-label="Voice" title="Voice" onclick={voice}><Icon name="audio" size={18}/></button>
  </div>
</nav>
{#if adding}
  <NewClass {account} {created} close={()=>adding=false}/>
{/if}
<style>
  nav,.toggle {--width:clamp(225px,21vw,278px); --slide:240ms cubic-bezier(.22,.75,.25,1)}
  nav {width:var(--width); flex:none; display:flex; flex-direction:column; background:#f5f4ed; padding:0 11px 12px; border-right:1px solid var(--line); user-select:none; transition:margin-left var(--slide)}
  nav[inert] {margin-left:calc(-1 * var(--width))}
  .toggle {position:absolute; top:36px; left:calc(var(--width) - 46px); z-index:8; transition:left var(--slide),background 160ms}
  .toggle[aria-expanded="false"] {left:15px; background:#fefdf8cb}
  .top,.heading,.bottom,.row {display:flex; align-items:center; justify-content:space-between}
  .top {padding:36px 2px 21px 9px; min-height:89px}
  .brand {font-size:23px; font-weight:500; padding:0; gap:9px}
  .brand img {width:28px}
  .new,.target {justify-content:flex-start; min-width:0; padding:0 10px; border-radius:8px; height:35px; font-size:14px; gap:9px}
  .target {flex:1; text-align:left}
  .target span {white-space:nowrap; overflow:hidden; text-overflow:ellipsis}
  .new {height:44px; flex:none; padding:0 13px; font-size:16px; gap:10px}
  .new:hover {background:#fffdf5b0}
  .new:focus-visible {outline:none; text-decoration:underline; text-underline-offset:4px}
  .scroll {flex:1; min-height:0; overflow:auto; scrollbar-width:thin}
  .heading {margin:18px 0 3px; padding:0 2px 0 10px; font-size:12px; font-weight:600; color:var(--muted); height:29px}
  .row {position:relative; border-radius:8px; margin:1px 0}
  .row:hover,.row:focus-within,.bottom .target:hover {background:#223b3a0a}
  .folder {margin-top:5px}
  .folder .target {font-weight:550;padding-left:0;gap:7px}
  .folder.selected {background:#295e5813}
  .disclose {width:21px;height:30px;color:var(--muted);flex:none}
  .disclose:hover {color:var(--ink)}
  .thread .target {padding-left:46px; font-weight:400; color:#41554f; height:32px; font-size:13px}
  .other .target {padding-left:10px}
  .extra {width:27px; height:27px; margin-right:4px; border-radius:6px; flex:none; opacity:0}
  .row:hover .extra,.row:focus-within .extra {opacity:1}
  .extra:hover {background:#223b3a14}
  small {color:var(--muted); font-size:13px; font-weight:400}
  small {display:block; padding:5px 10px 7px 46px}
  .bottom {border-top:1px solid var(--line); padding-top:10px; margin-top:8px}
  .error {overflow-wrap:anywhere}
  @media(hover:none){.extra{opacity:1}}
</style>
