<script lang="ts">
  import LibraryActions, {type Edit} from './LibraryActions.svelte'
  import type {Chat} from './chats'
  import Icon from './Icon.svelte'
  let { account, chats, edit, identity, chatError, resume, plan, busy, chatgpt, cancel, demo = false, signIn, start, quick }: { chats:Chat[]; edit:(item:Edit)=>void; identity:string; chatError:string; resume:(chat:Chat)=>void; plan:boolean; busy:boolean; chatgpt:()=>void; cancel:()=>void; quick:()=>void; signIn:()=>void; demo?: boolean; account: string; start: () => void } = $props()
  const first = $derived(identity.includes('@') ? identity.split('@')[0].split(/[._+-]/)[0] : '')
  const day = new Intl.DateTimeFormat(undefined,{month:'short',day:'numeric'})
  function date(time?:number){
    if(!time) return ''
    const stamp=new Date(time)
    return stamp.toDateString()===new Date().toDateString() ? 'Today' : day.format(stamp)
  }
  const name = $derived(/^[a-z]{2,14}$/i.test(first) ? first[0].toUpperCase() + first.slice(1).toLowerCase() : first)
</script>
<main class="home-screen" class:signed={!!account}>
  {#if account}
    <header data-tauri-drag-region>
      {#if demo}<span class="demo">Local demo</span>{/if}
      <div class="space" data-tauri-drag-region></div>
    </header>
    <div class="column">
      <div class="welcome">
        <h1 class:long={name.length>15}>{name ? 'Hello, ' + name : 'Welcome back'}</h1>
        <div class="start">
          <button class="primary feature" disabled={busy} onclick={() => demo ? quick() : start()}>{demo ? 'Start demo' : 'Start a session'} <Icon name="forward" size={22}/></button>
          {#if demo}<button class="options" aria-label="Session options" title="Session options" onclick={()=>start()}><Icon name="sliders"/></button>{/if}
        </div>
      </div>
      {#if chats.length}
        <section aria-label="Recent chats">
          <h2>Recent chats</h2>
          {#each chats.slice(0,3) as chat (chat.id)}
            <div class="library-row">
              <button class="recent" aria-label={'Resume '+chat.title} disabled={busy} onclick={()=>resume(chat)}>
                <span>{chat.title}</span>
                {#if chat.course}<small>{chat.course}</small>{/if}
                <time>{date(chat.updated)}</time>
                <Icon name="right" size={14}/>
              </button>
              <LibraryActions kind="chat" id={chat.id} name={chat.title} {edit} recent/>
            </div>
          {/each}
        </section>
      {:else if chatError}<p role="alert">{chatError}</p>
      {/if}
    </div>
  {:else}
    <div class="drag" data-tauri-drag-region></div>
    <div class="intro">
      <div class="brand"><img src="./owl.svg" alt=""/>Hootorial</div>
      <h1>AI Tutoring That <em>Actually Works</em></h1>
      <div class="signin">
        {#if busy}
          <button class="secondary feature cancel" onclick={cancel}>Cancel sign-in</button>
        {:else}
          {#if plan}
            <button class="primary feature" onclick={chatgpt}>
              <img src="./chatgpt.svg" width="21" height="21" alt=""/>
              <span>Continue with ChatGPT</span><Icon name="forward" size={22}/>
            </button>
          {/if}
          <button class="feature" class:primary={!plan} class:secondary={plan} onclick={signIn}>
            <Icon name="mail" size={21}/>
            <span>Continue with email</span><Icon name="forward" size={22}/>
          </button>
        {/if}
      </div>
      {#if demo}<small class="demo">Local demo</small>{/if}
    </div>
  {/if}
</main>
<style>
  main {height:100svh; overflow:clip; overscroll-behavior:none; display:flex; flex-direction:column; background:linear-gradient(#fff8e927,#fffbef13), #fbf4e6 url('/aegean.webp') center bottom / cover}
  header {height:56px; flex:none; display:flex; align-items:center; padding-left:128px; gap:8px;
    background:linear-gradient(#fffcf4b8,transparent)}
  .drag {position:absolute; top:0; left:0; right:0; height:54px}
  .brand {font-size:29px; font-weight:500; gap:10px}
  .brand img {width:35px}
  .demo {font-size:12px; color:var(--muted)}
  .intro {margin:auto; text-align:center; padding:0 24px 13svh}
  .intro h1 {margin:clamp(20px,3.5svh,40px) 0 clamp(30px,5.3svh,54px);
    font-size:clamp(42px,min(5.38vw,8.6svh),80px); letter-spacing:-.046em; line-height:1.14}
  .signin {display:grid; width:304px; margin:auto; gap:14px}
  .signin .feature {display:grid; grid-template-columns:22px 1fr 22px; height:56px; gap:14px; text-align:left}
  .signin .cancel {display:flex;justify-content:center}
  .intro .demo {display:inline-block; margin-top:15px}
  .space {flex:1; height:100%}
  .signed {background:none}
  .column {text-align:center; margin:auto; width:min(674px,92%); padding:20px 24px clamp(110px,24svh,235px); min-height:0;}
  .welcome {display:flex; align-items:center; justify-content:space-between; gap:22px; padding-left:4px}
  .welcome h1 {font-size:clamp(29px,2.9vw,36px); min-width:0; text-align:left; overflow-wrap:anywhere; letter-spacing:-.035em; line-height:1.42}
  .welcome h1.long {font-size:clamp(24px,2.3vw,29px)}
  .column .primary {min-height:49px; padding:0 23px}
  time,small {font-size:13px; color:#52665f}
  section {text-align:left; margin-top:clamp(30px,5.5svh,52px)}
  h2 {font-size:23px; margin:0 0 10px 4px}
  .library-row {position:relative; display:flex; align-items:center; border-top:1px solid #52665f36}
  .library-row:is(:hover,:focus-within) .recent :global(svg) {display:none}
  .recent {flex:1; min-width:0; padding:14px 6px; gap:14px; text-align:left}
  .library-row:is(:hover,:focus-within) {background:#fffdf798; color:var(--blue)}
  .recent span,small {overflow:hidden; white-space:nowrap; text-overflow:ellipsis}
  .recent span {flex:1; font-size:15px}
  small {max-width:26%; font-weight:400}
  time {min-width:53px; text-align:right; font-weight:400}
  @media(max-height:680px){.column{padding:14px 15px 20svh}.recent{padding:12px 5px}}
  h1 {font-size:clamp(50px,8svh,82px); letter-spacing:-.05em}
  em {color:#416a5c}
  .start {display:flex; align-items:center; gap:10px; flex:none}
  .options { border-radius:50%; width:41px; height:41px; background:#fffcf4b0; border:1px solid var(--line)}
  .options:hover {background:var(--paper)}
</style>
