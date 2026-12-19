<script lang="ts">
  import Icon from '../Icon.svelte'
  // Generated code runs only in the shell's hootframe origin: opaque, scripts only, no network.
  let { source, title, scroll, magnify, activity=false }: {activity?:boolean; source: string; title: string; scroll:(x:number,y:number)=>void; magnify:(scale:number,x:number,y:number)=>void} = $props()
  let run = $state(0)
  let frame = $state<HTMLIFrameElement>()
  let height = $state(120)
  const body = $derived(activity ? '<main class="hoot-activity">'+source+'</main>' : source)
  const hex = $derived(Array.from(new TextEncoder().encode(body), b => b.toString(16).padStart(2,'0')).join(''))
  export async function answers(): Promise<[string,string][]> {
    const target=frame?.contentWindow
    if(!activity || !target)throw new Error('Open the quiz first.')
    const {port1,port2}=new MessageChannel()
    let timer:number|undefined
    try {
      return await new Promise((resolve,reject)=>{
        timer=window.setTimeout(()=>reject(new Error('The quiz did not respond. Try again.')),2500)
        port1.onmessage=({data})=>{
          if(frame?.contentWindow!==target || !Array.isArray(data) || data.length>24 ||
            !data.every(pair=>Array.isArray(pair) && pair.length===2 && pair.every(v=>typeof v==='string')
              && pair[0].length<=80 && pair[1].length<=500) || JSON.stringify(data).length>3500){
            reject(new Error('Check the submitted answers.'))
          }else resolve(data)
        }
        target.postMessage('hoot:answers','*',[port2])
      })
    } finally {
      clearTimeout(timer)
      port1.close()
    }
  }
  function size(event: MessageEvent) {
    if (!frame || event.source !== frame.contentWindow) return
    const value = event.data?.hootHeight
    if (Number.isFinite(value)) height = Math.min(8192, Math.max(40, Math.ceil(value)))
    const pinch = event.data?.hootPinch
    if (Array.isArray(pinch) && pinch.length===3 && pinch.every(Number.isFinite) &&
        pinch[0]>=.1 && pinch[0]<=10 && pinch[1]>=0 && pinch[1]<=1 && pinch[2]>=0 && pinch[2]<=1) {
      const rect=frame.getBoundingClientRect()
      magnify(pinch[0],rect.left+rect.width*pinch[1],rect.top+rect.height*pinch[2])
    }
    const delta = event.data?.hootScroll
    if (Array.isArray(delta) && delta.length===2 && delta.every(n=>Number.isFinite(n) && Math.abs(n)<=4096)) {
      scroll(delta[0],delta[1])
    }
  }
</script>
<svelte:window onmessage={size}/>
<div>
  {#key run}<iframe bind:this={frame} sandbox="allow-scripts" referrerpolicy="no-referrer"
    allow="camera 'none'; microphone 'none'; display-capture 'none'; geolocation 'none'" style:height={height + 'px'}
    src={'hootframe://localhost/' + hex} {title}></iframe>{/key}
  {#if !activity}<button class="icon" title="Reset" aria-label="Reset" onclick={() => run++}><Icon name="refresh" size={15}/></button>{/if}
</div>
<style>
  div {position:relative}
  iframe {display:block; width:100%; border:none; background:transparent}
  button {position:absolute; top:0; right:0; color:var(--muted)}
</style>
