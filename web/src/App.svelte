<script lang="ts">
  import { onMount } from 'svelte'
  import { isVoiceEvent, type EngineEvent } from './events'
  import { listen, native, send } from './bridge'
  import {navigatePage} from './motion'
  import Icon from './Icon.svelte'
  import EditItem from './EditItem.svelte'
  import type {Edit} from './LibraryActions.svelte'
  import Sidebar from './Sidebar.svelte'
  import {loadChat, saveChat, type Chat} from './chats'
  import Home from './Home.svelte'
  import ClassPage from './study/ClassPage.svelte'
  import Preferences from './study/Preferences.svelte'
  import Modal from './Modal.svelte'
  import Setup from './setup/Setup.svelte'
  import Access from './setup/Access.svelte'
  import SignIn from './materials/SignIn.svelte'
  import { command, logout, updateAccount, watchAccount, type Item, type Selection } from './materials'
  import { Voice } from './voice'
  import VoiceSetup from './voice/VoiceSetup.svelte'
  import Desk from './desk/Desk.svelte'
  import { DeskModel } from './desk/model.svelte'
  import { unavailable, blank, type Lesson, type Activity } from './types'

  type Dialog = 'setup' | 'access' | 'voice' | 'account' | 'preferences'
  let selected=$state<Item>()
  function navigate(next?:Item) {
    if(next?.id===selected?.id){selected=next;return}
    navigatePage(()=>selected=next,!next)
  }
  let sidebar = $state(true)
  let saving = $state(false)
  let dialog = $state<Dialog>()
  let editing = $state<Edit>()
  function edit(item:Edit) {
    if (!busy && !dialog && !desk) editing=item
  }
  let previous: Dialog | undefined
  let access = $state(unavailable)
  let account = $state('')
  let chats = $state<Chat[]>([])
  let chatError = $state('')
  const identity = $derived(account.endsWith('@chatgpt.invalid') ?
    (access.account?.includes('@') ? access.account : 'My account') :
    account.endsWith('@google.invalid') ? 'My account' : account)
  $effect(()=>{
    if (!account || busy || saving || dialog || editing || desk) return
    let current=true
    chatError=''
    command<{chats:Chat[]}>('list_chats',{account}).then(result=>{
      if (current) chats=result.chats
    },()=>{if (current) chatError='Could not load saved chats.'})
    return ()=>{current=false}
  })
  let selection = $state(blank())
  let desk = $state<DeskModel>()
  let busy = $state(false)
  let error = $state('')
  let starting: DeskModel | undefined
  const voice = new Voice((text, interrupted) => void desk?.ask(text, {spoken:true, interrupted}), message => {
    if (desk) {desk.retryable = false; desk.issue = message}
    else error = message
  }, () => {})

  function open(which: Dialog) {
    previous = dialog === 'setup' ? 'setup' : undefined
    error = ''
    dialog = which
  }

  function close() {
    if (busy) send({type:'end'})
    starting?.release()
    starting = undefined
    busy = false
    dialog = previous
    previous = undefined
    error = ''
    if (!dialog) selection = blank()
  }

  function enter() {
    desk = starting
    starting = undefined
    dialog = previous = undefined
    selection = blank()
    busy = false
    error = ''
    if (desk?.config.request) void desk.ask(desk.config.request)
  }

  function practice(item?:Activity,request?:string) {
    if (!selected || busy || desk) return
    const mode=access.demo?'demo':access.connected?'plan':access.developer?'developer':undefined
    if(!mode){open('access');return}
    start({mode,selection:{course:selected.name,materials:[]},model:access.model,effort:access.effort,
      speed:'standard',watching:false,planConsent:mode==='plan',artifactId:item?.id,request})
  }

  function start(lesson: Lesson) {
    if (busy) return
    error = ''
    starting = new DeskModel(lesson,voice)
    if (!native && !starting.live) { enter(); return }
    busy = true
    send({type:'start',mode:lesson.mode,artifactId:lesson.artifactId,chatId:lesson.chatId,speed:lesson.speed,model:lesson.model,effort:lesson.effort,online:lesson.mode==='plan'||lesson.mode==='developer',...lesson.selection,
      watching:lesson.watching,consent:lesson.watching,planConsent:lesson.planConsent})
  }

  function finish(notify=true) {
    desk?.release()
    desk = undefined
    selection = blank()
    busy = false
    error = ''
    if (notify) send({type:'end'})
  }

  function newChat(course='') {
    if (desk || busy || dialog) return
    selection = {course, materials:[]}
    open('setup')
  }

  async function resume(chat:Chat) {
    if (desk || busy || dialog) return
    busy=true
    error=''
    try {
      const {lesson,missing}=await loadChat(account,chat)
      busy=false
      start(lesson)
      if (missing && starting) starting.issue='Some saved files are unavailable.'
    } catch (err) {
      busy=false
      error=(err as Error).message
    }
  }

  async function leave(discard=false, fresh?:Selection) {
    if (!desk || saving) return
    const current=desk
    saving=true
    try {
      if (!current.paused) current.pause(true)
      current.sheet=undefined
      if (!discard) await saveChat(account,current)
      if (desk!==current) return
      finish()
      if (fresh) {
        selection=fresh
        open('setup')
      }
    } catch(err) {
      current.issue=(err as Error).message
    } finally {
      saving=false
    }
  }

  function shortcut(event:KeyboardEvent) {
    if(!account || dialog || desk || saving || busy || !(event.metaKey||event.ctrlKey)) return
    if(document.querySelector('dialog[open]')) return
    if(event.key.toLowerCase()==='b') {event.preventDefault();sidebar=!sidebar}
    if(event.key.toLowerCase()==='n') {event.preventDefault();newChat(selected?.name)}
  }

  function receive(event:EngineEvent) {
    if (isVoiceEvent(event)) { voice.handle(event); return }
    switch(event.type) {
      case 'library':
      case 'materials_accepted':
        return // Handled by the request-scoped listener in materials.
      case 'signed_in':
        updateAccount(event.email)
        busy = false
        close()
        return
      case 'providers':
        access = event
        if (!starting) busy = false
        return
      case 'started':
        if (starting) enter()
        return
      case 'end':
        if (desk) finish(false)
        if (event.reason === 'timeout') error = 'Hoot cleared the session after 15 minutes of inactivity.'
        return
      case 'error':
        busy = false
        if (!desk) {
          starting?.release()
          starting = undefined
          error = event.message
          return
        }
    }
    ;(desk ?? starting)?.handle(event)
  }

  onMount(() => {
    const unsubscribe = listen(receive)
    const stopAccount = watchAccount(next => {
      if (account !== next) {selection = blank();sidebar=true;chats=[];selected=undefined;editing=undefined;chatError=''}
      account = next
    })
    send({type:'hello'})
    voice.checkPackages()
    return () => {desk?.release(); voice.destroy(); stopAccount(); unsubscribe()}
  })
</script>

<svelte:window onkeydown={shortcut}/>
<div class="app" class:dashboard={!!account && !desk} inert={saving}>
  {#if desk}
    <div class="content">
      <Desk {desk} {account} decisions={access.decisions} finish={leave} restart={next=>leave(false,next)}/>
    </div>
  {:else}
    {#if account}
      {#key account}
        <Sidebar {account} {identity} {chats} {edit} {newChat} {resume} idle={!dialog && !editing && !busy && !saving} bind:open={sidebar} bind:selected={()=>selected,navigate}
          voice={()=>open('voice')} profile={()=>open('account')}/>
      {/key}
    {/if}
    <div class="content">
      {#if selected && account}
        {#key selected.id}
          <ClassPage {account} {practice} group={selected} {chats} {edit} {resume} {busy}
            start={()=>newChat(selected?.name)} home={()=>navigate()}/>
        {/key}
      {:else}
      <Home {edit} {chats} {identity} {chatError} {resume} demo={access.demo} {account} plan={access.plan} {busy}
        chatgpt={()=>{error='';busy=true;send({type:'chatgpt'})}}
        cancel={()=>{send({type:'end'});busy=false}} signIn={()=>open('account')}
        quick={()=>start({mode:'demo',selection:blank(),watching:false,planConsent:false})}
        start={newChat}/>
      {/if}
    </div>
  {/if}
</div>
{#if !desk}
  {#if editing}
    <EditItem {account} item={editing} close={()=>editing=undefined}/>
  {:else if dialog === 'setup'}
    <Modal title="New session" {close} width={512}>
      <Setup {access} {account} {start} {busy} bind:selection configure={()=>open('access')}
        voice={()=>open('voice')}/>
      {#if error}<p class="error" role="alert">{error}</p>{/if}
    </Modal>
  {:else if dialog === 'access'}
    <Modal title="Tutor access" {close}>
      <Access {access} {busy} run={()=>{busy=true;error=''}}/>
      {#if error}<p class="error" role="alert">{error}</p>{/if}
      <div class="actions-end"><button class="primary" disabled={busy} onclick={close}>Done</button></div>
    </Modal>
  {:else if dialog === 'voice'}
    <Modal title="Voice" {close}>
      <VoiceSetup {voice}/>
      <div class="actions-end"><button class="primary" onclick={close}>Done</button></div>
    </Modal>
  {:else if dialog === 'preferences'}
    <Preferences {account} initial={selected?.id} {close}/>
  {:else if dialog === 'account'}
    <Modal title={account?'Account':'Sign in'} {close} width={account?374:466} minimal={!!account}>
      {#if account}
        <div class="identity">
          <span class="monogram" aria-hidden="true">{identity[0]?.toUpperCase()}</span>
          <p>{identity}</p>
        </div>
        <div class="account-actions">
          <button onclick={()=>open('preferences')}>
            <Icon name="book" size={17}/>Tutor preferences<span></span><Icon name="right" size={15}/>
          </button>
          {#if access.plan}
            <button onclick={()=>open('access')} aria-label="Tutor access">
              <Icon name="sliders" size={17}/>Tutor access
              <span>{access.connected?'ChatGPT':''}</span>
              <Icon name="right" size={15}/>
            </button>
          {/if}
          <button class="sign-out" onclick={()=>logout().then(close).catch(e=>error=e.message)}>
            <Icon name="logout" size={17}/>Sign out
          </button>
        </div>
      {:else}
        <SignIn onDone={close} google={access.google?()=>{close();busy=true;send({type:'google_login'})}:undefined}/>
      {/if}
      {#if error}<p class="error" role="alert">{error}</p>{/if}
    </Modal>
  {:else if error}
    <aside role="alert">{error}<button class="quiet" onclick={()=>error=''}>Dismiss</button></aside>
  {/if}
{/if}
<style>
  .app {display:flex; height:100svh; overflow:hidden}
  .dashboard {background:linear-gradient(#fdfaf1a6 0%,#fdfaf1ab 42%,#fdfaf1cc 72%,#fdfaf17a), #fbf4e6 url('/aegean.webp') center bottom / cover}
  .content {min-width:0; flex:1}
  .identity {display:grid; justify-items:center; text-align:center; gap:12px; margin:9px 0 22px}
  .identity p {max-width:100%; color:var(--ink); font-weight:500; overflow-wrap:anywhere}
  .monogram {display:grid; place-items:center; height:52px; width:52px; color:#28554f; background:#e6eee4; border-radius:50%; font:28px var(--serif)}
  .account-actions {padding-top:8px; border-top:1px solid var(--line)}
  .account-actions button {width:100%; height:41px; padding:0 9px; justify-content:flex-start; border-radius:9px; gap:11px}
  .account-actions button:hover {background:#223b3a0a}
  .account-actions span {margin-left:auto; color:var(--muted); font-size:13px; font-weight:400}
  .sign-out {color:#914132}
  .error {margin-top:12px}
  aside {position:fixed; bottom:22px; left:50%; transform:translateX(-50%); display:flex; gap:15px; align-items:center; padding:9px 14px; background:var(--paper); border-radius:12px; box-shadow:0 6px 28px #192f452b}
</style>
