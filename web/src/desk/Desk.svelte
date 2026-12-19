<script lang="ts">
  import { onMount } from 'svelte'
  import Follow from '../board/Follow.svelte'
  import { send, canFloat } from '../bridge'
  import Icon from '../Icon.svelte'
  import Modal from '../Modal.svelte'
  import { Preview } from '../paper/preview.svelte'
  import Paper from '../paper/Paper.svelte'
  import Activity from '../study/Activity.svelte'
  import {artifactKinds,type Submission} from '../types'
  import Board from '../board/Board.svelte'
  import Conversation from './Conversation.svelte'
  import Toolbar from './Toolbar.svelte'
  import Divider from './Divider.svelte'
  import Sheets from './Sheets.svelte'
  import type { DeskModel } from './model.svelte'
  import type { Selection } from '../materials'
  let { desk, account, decisions, finish, restart }: {
    desk:DeskModel; account:string; decisions:boolean; finish:(discard?:boolean)=>void; restart:(next:Selection)=>void
  } = $props()
  let paper: Paper
  let conversation: Conversation
  let activity = 0
  let chat = $state(true)
  let sharingWindow = $state(false)
  let floating = $state(false)
  const latest = $derived(desk.pages.find(p=>p.id===desk.active) ?? desk.pages.at(-1))
  let width = $state(354)
  let span = $state(1250)
  const max = $derived(Math.min(620,Math.floor(span*.44)))
  const preview = new Preview()
  function submit(submission:Submission){
    const item=desk.artifact
    if(!item || submission.id!==item.id || desk.waiting || desk.paused || desk.sheet || !desk.practicing)return
    const summary=submission.answers.map(([name,value])=>name+' · '+value).join('\n')
    chat=true
    void desk.ask(summary ? item.title+'\n'+summary : 'Let’s discuss '+item.title,{submission})
  }
  function touch() {
    const t = performance.now()
    if (t - activity > 850) {activity = t; desk.activity()}
  }
  function shortcut(e:KeyboardEvent) {
    if (desk.sheet || desk.status === 'warning' || !(e.metaKey || e.ctrlKey) || e.altKey) return
    if (e.key === '2' && !desk.paused) paper.toggleMenu()
    else if (e.key === '3') chat = !chat
    else if (e.key.toLowerCase() === 'k') { chat = true; conversation.focus() }
    else return
    e.preventDefault()
  }
  onMount(() => {desk.capture = () => paper.capture()})
</script>
<svelte:window bind:innerWidth={span} onpointerdown={touch} onkeydown={e=>{touch(); shortcut(e)}}/>
<main>
  {#if desk.issue && !desk.sheet}
    <div class="notice problem" role="alert">
      {desk.issue}
      {#if desk.retryable && !desk.paused}
        <button class="quiet" onclick={()=>desk.retry()}>Retry</button>
      {/if}
      <button class="icon" aria-label="Dismiss" onclick={()=>desk.issue=''}><Icon name="close" size={17}/></button>
    </div>
  {/if}
  {#if desk.usage >= .5 || desk.limited}
    <div class="notice" role="status">
      <progress max="1" value={desk.usage}></progress>{Math.floor(desk.usage*100)}% of context
      {#if desk.limited} · Read-only{:else if desk.usage>=.75} · Limit at 85%{/if}
      <button class="quiet" onclick={()=>desk.open('restart')}>Start fresh</button>
    </div>
  {/if}
  <div class="workspace">
    <div class="sheets" class:withPreview={!!desk.source && !preview.collapsed} class:wide={!chat}
      bind:clientWidth={preview.areaWidth} bind:clientHeight={preview.areaHeight}>
      <div class="drag" data-tauri-drag-region></div>
      {#if desk.artifact}
        <div class="switcher" role="group" aria-label="Workspace">
          <button aria-pressed={desk.practicing} onclick={()=>desk.practicing=true}>
            <Icon name={desk.artifact.kind} size={15}/>{artifactKinds[desk.artifact.kind]}
          </button>
          <button aria-pressed={!desk.practicing} onclick={()=>desk.practicing=false}>Scratchpad</button>
        </div>
        <div class="activity" hidden={!desk.practicing} inert={desk.paused}>
          {#key desk.artifact}
            <Activity item={desk.artifact} {submit} disabled={desk.waiting||desk.paused||!!desk.sheet||!desk.practicing}/>
          {/key}
        </div>
      {/if}
      <div class="notebook" hidden={desk.practicing}>
        <Board pages={desk.pages} active={desk.active} local={desk.local} paused={desk.paused}
          onNote={text=>desk.note(text)}/>
      </div>
      {#if canFloat && sharingWindow && !desk.paused}
        <Follow page={latest} bind:open={floating} failed={()=>desk.issue='Could not open the floating scratchpad.'}/>
      {/if}
      <Paper bind:this={paper} bind:sharingWindow bind:floating overlay={desk.overlay} paused={desk.paused} watching={desk.watching}
        {preview} {account} canWatch={desk.live && decisions}
        onSource={(id,camera)=>desk.changeSource(id,desk.live && decisions,camera)}
        onSample={(source,image)=>send({type:'sample',source,image})}
        onError={message=>{desk.retryable=false;desk.issue=message}} onClear={()=>desk.clear()}/>
    </div>
    {#if chat}
      <Divider label="Conversation width" value={Math.min(width,max)} min={282} {max} reset={354} change={n=>width=n}/>
    {/if}
    <div class="chat" class:closed={!chat} style:width={chat ? Math.min(width,max)+'px' : '0'}>
      <Toolbar {desk} {chat} toggle={()=>chat=!chat}/>
      <div hidden={!chat} class="conversation"><Conversation bind:this={conversation} {desk} {account} visible={chat}/></div>
    </div>
  </div>
</main>
{#if desk.status === 'warning'}
  <Modal title="Still working?" close={()=>desk.pause(false)}>
    <div class="actions-end"><button class="secondary" onclick={()=>finish()}>End session</button>
      <button class="primary" onclick={()=>desk.pause(false)}>Continue</button></div>
  </Modal>
{:else if desk.sheet}
  <Sheets {desk} {account} {finish} {restart}/>
{/if}
<style>
  main {height:100svh; display:flex; flex-direction:column; background:var(--paper)}
  .workspace {min-height:0; flex:1; display:flex}
  .sheets {position:relative; flex:1; min-width:0; display:flex; flex-direction:column}
  .notebook,.activity {display:flex;flex:1;min-height:0;flex-direction:column}
  .switcher {display:flex;align-self:center;gap:2px;padding:3px;margin:10px 0 6px;border-radius:11px;
    background:#edf0ea;z-index:3;flex:none}
  .switcher button {gap:6px;font-size:13px;height:30px;padding:0 13px;border-radius:8px;color:var(--muted)}
  .switcher button[aria-pressed=true] {background:var(--paper);box-shadow:0 1px 3px #20362d22;color:var(--ink)}
  .drag {position:absolute; top:0; left:0; right:0; height:45px; z-index:1}
  .withPreview :global(.pad article) {padding-inline-end:calc(2em + clamp(0px,790px - 100cqw,132px))}
  .wide :global(.tools.board-tools) {right:306px}
  .chat {position:relative; flex:none; min-height:0; display:flex; flex-direction:column; isolation:isolate; background:#faf9f3}
  .chat.closed {z-index:6}
  .chat:not(.closed)::before {content:''; position:absolute; inset:0; z-index:-1; background:url('/aegean.webp') 70% bottom / auto 76% no-repeat;
    opacity:.23; mask-image:linear-gradient(transparent 23%,#0002 45%,#0009 79%,black); pointer-events:none}
  .conversation {display:flex; flex:1; min-height:0; flex-direction:column}
  .notice {display:flex; align-items:center; gap:12px; flex:none; background:#f7f3e6; padding:4px 18px 4px 131px; min-height:49px; font-size:13px; border-bottom:1px solid var(--line)}
  .notice button {margin-left:auto}
  .problem button + button {margin-left:0}
  .problem {color:#8f4336}
  progress {width:100px; accent-color:var(--blue)}
</style>
