<script lang="ts">
  import {onDestroy} from 'svelte'
  import Frame from '../board/Frame.svelte'
  import Icon from '../Icon.svelte'
  import type {Artifact,Submission} from '../types'
  let {item,submit,disabled=false}:{item:Artifact;submit?:(attempt:Submission)=>void;disabled?:boolean}=$props()
  let frame=$state<Frame>(undefined!)
  let scroll:HTMLDivElement
  let run=$state(0)
  let error=$state('')
  let reading=$state(false)
  let closed=false
  onDestroy(()=>closed=true)
  async function send(){
    if(!submit||reading||disabled)return
    reading=true
    error=''
    try{
      const answers=item.listener==='submit'?await frame.answers():[]
      if(closed||disabled)return
      if(item.listener==='submit'&&!answers.length){error='Enter an answer first.';return}
      submit({id:item.id,answers})
    }catch(e){error=(e as Error).message}
    finally{reading=false}
  }
</script>
<div class="viewer" class:preview={!submit} bind:this={scroll}>
  <div class="sheet">
    <header>
      {#if submit}<h2>{item.title}</h2>{/if}
      <button class="icon" title="Start over" aria-label="Start over" disabled={disabled||reading}
        onclick={()=>{run++;error='';scroll.scrollTop=0}}><Icon name="refresh" size={16}/></button>
    </header>
    {#key run}
      <Frame bind:this={frame} source={item.html} title={item.title} activity
        scroll={(x,y)=>scroll.scrollBy(x,y)} magnify={()=>{}}/>
    {/key}
    {#if submit && item.listener!=='none'}
      <footer>
        {#if error}<span class="error" role="alert">{error}</span>{/if}
        <button class="primary" disabled={disabled || reading} onclick={send}>
          {item.listener==='submit'?'Submit':'Ask Hoot'}<Icon name="forward" size={18}/>
        </button>
      </footer>
    {/if}
  </div>
</div>
<style>
  .viewer {height:100%;overflow:auto;padding:30px 44px 88px;background:radial-gradient(#233e3420 .8px,transparent 1px) 0 0/22px 22px}
  .sheet {max-width:610px; margin:0 auto}
  .preview {max-height:54svh;padding:0 8px 4px;background:none}
  header,footer {display:flex;align-items:center;justify-content:space-between;gap:12px}
  header {margin-bottom:24px}
  .preview header {display:none}
  h2 {font-size:30px;overflow-wrap:anywhere}
  .icon {color:var(--muted)}
  footer {margin-top:20px;justify-content:flex-end}
  .primary {padding-inline:21px; min-height:42px}
  @media(max-height:680px){
    .viewer:not(.preview){padding-top:12px}
    header {margin-bottom:10px}
    footer {margin-top:12px}
    h2 {font-size:26px}
  }
</style>
