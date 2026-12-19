<script lang="ts">
  import {turn as animatePage} from '../motion'
  import {onMount,untrack} from 'svelte'
  import {command,pageUnit,type Material} from '../materials'
  import type {ChatFile} from '../types'
  import Modal from '../Modal.svelte'
  import Icon from '../Icon.svelte'
  let {file,initial,account,close}:{file:ChatFile;initial:number;account:string;close:()=>void}=$props()
  const reader=crypto.randomUUID()
  const unit=$derived(pageUnit(file.name))
  let page=$state(untrack(()=>initial))
  let data=$state<Material>()
  let error=$state('')
  let ratio=$state<number>()
  let loading=$state(false)
  let closed=false
  let displayed=0
  let frame=$state<HTMLDivElement>(undefined!)
  const recent=new Map<number,HTMLImageElement>()

  async function load(){
    if(loading||closed)return
    const target=page
    loading=true
    error=''
    try {
      if(!file.pages){
        data=await command<Material>('prepare',{account,id:file.id})
        return
      }
      let image=recent.get(target)
      if(!image){
        const result=await command<{image:string}>('read_page',{account,id:file.id,reader,page:target})
        if(closed||target!==page)return
        image=new Image()
        image.alt=file.name+' · '+unit+' '+target
        image.src=result.image
        await image.decode()
      }
      if(closed||target!==page)return
      // Keep the same frame and controls while decoding, even for mixed page sizes.
      ratio??=image.naturalWidth/image.naturalHeight
      frame.replaceChildren(image)
      if(displayed && displayed!==target)animatePage(image,target<displayed)
      displayed=target
      recent.delete(target)
      recent.set(target,image)
      if(recent.size>3)recent.delete(recent.keys().next().value!)
    }catch(e){
      if(!closed&&target===page)error=(e as Error).message
    }finally{
      loading=false
      // Coalesce rapid navigation rather than rendering every intermediate slide.
      if(!closed&&target!==page)void load()
    }
  }
  function turn(delta:number){
    if(page+delta<1||page+delta>file.pages)return
    page+=delta
    void load()
  }
  function keydown(e:KeyboardEvent){
    if(file.pages<2||e.altKey||e.metaKey||e.ctrlKey||e.shiftKey)return
    if(e.key==='ArrowLeft'||e.key==='ArrowRight'){
      e.preventDefault()
      turn(e.key==='ArrowLeft'?-1:1)
    }
  }
  onMount(()=>{
    const paged=file.pages>0, owner=account
    void load()
    return ()=>{
      closed=true
      recent.clear()
      if(paged)void command('close_reader',{account:owner,reader}).catch(()=>{})
    }
  })
</script>
<svelte:window onkeydown={keydown}/>
<Modal title={file.name} width={760} {close}>
  {#if file.pages>1}
    <div class="pages">
      <button class="icon" aria-label={'Previous '+unit.toLowerCase()} disabled={page<=1} onclick={()=>turn(-1)}><Icon name="left"/></button>
      <span aria-live="polite">{page} / {file.pages}</span>
      <button class="icon" aria-label={'Next '+unit.toLowerCase()} disabled={page>=file.pages} onclick={()=>turn(1)}><Icon name="right"/></button>
    </div>
  {/if}
  {#if file.pages}
    <div class="stage" style:aspect-ratio={ratio??16/9} aria-busy={loading}>
      <div class="frame" bind:this={frame}></div>
      {#if error}
        <div class="overlay"><p class="error">{error}</p><button class="secondary" onclick={load}>Retry</button></div>
      {:else if !ratio}<div class="overlay" role="status">Opening…</div>{/if}
    </div>
  {:else if error}<p class="error">{error}</p>
  {:else if !data}<p role="status">Opening…</p>
  {:else if data.images.length}<img src={data.images[0]} alt={file.name}/>
  {:else}<pre>{data.text}</pre>{/if}
</Modal>
<style>
  img {width:100%; height:auto; display:block}
  pre {white-space:pre-wrap; overflow-wrap:anywhere; font:17px/1.55 var(--serif)}
  .pages {display:flex;align-items:center;justify-content:center;gap:6px;color:var(--muted);margin-bottom:10px;font-size:13px}
  .pages span {min-width:10ch; text-align:center; font-variant-numeric:tabular-nums}
  .stage {position:relative; width:100%; max-height:calc(100svh - 216px)}
  .frame,.overlay {position:absolute;inset:0}
  .frame :global(img) {display:block; width:100%; height:100%; object-fit:contain}
  .overlay {display:grid;place-content:center;justify-items:center;gap:12px;background:var(--paper);color:var(--muted)}
</style>
