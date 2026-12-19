<script lang="ts">
  import {onMount} from 'svelte'
  import {scratchpad} from '../bridge'
  import type {Page} from '../types'

  let {page, open=$bindable(), failed}:{
    page?:Page; open:boolean; failed:()=>void
  }=$props()
  let ready=$state(false)
  let dismissed=false
  function close(){
    dismissed=true
    open=false
    ready=false
  }
  function error(){
    close()
    failed()
  }
  onMount(()=>{
    const started=()=>{ready=true}
    window.addEventListener('hoot-pad-ready',started)
    window.addEventListener('hoot-pad-dismiss',close)
    return ()=>{
      window.removeEventListener('hoot-pad-ready',started)
      window.removeEventListener('hoot-pad-dismiss',close)
      open=false
    }
  })
  // Start with the first drawing. Closing the pad opts out until the next share.
  $effect(()=>{
    if(!dismissed && page?.revisions.at(-1)?.length) open=true
  })
  $effect(()=>{
    if(!open)return
    const timer = window.setTimeout(()=>{if(!ready)error()}, 10000)
    void scratchpad('open').catch(error)
    return ()=>{
      clearTimeout(timer)
      dismissed=true
      ready=false
      void scratchpad('close')
    }
  })
  $effect(()=>{
    if(!ready || !open)return
    // No transcript, camera data, credentials or older revisions cross this boundary.
    const latest=page?{id:page.id,title:page.title,revisions:[page.revisions.at(-1)??[]]}:null
    void scratchpad('update',JSON.stringify(latest)).catch(error)
  })
</script>
