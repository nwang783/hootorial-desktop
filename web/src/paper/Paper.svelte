<script lang="ts">
  import {canFloat} from '../bridge'
  import {dropdown} from '../dropdown'
  import ShareMenu from './ShareMenu.svelte'
  import { onDestroy, untrack } from 'svelte'
  import { command, readFile } from '../materials'
  import type { Preview } from './preview.svelte'
  import Icon from '../Icon.svelte'
  import { type Capture, cancelWindowPicker, deskViewId, listCameras, release, requestStream, snapshot, sourceId } from './media'

  let { overlay, paused, watching, sharingWindow=$bindable(false), floating=$bindable(false), account="", canWatch=false, preview, onSource, onSample, onError, onClear }: {
    account?:string; canWatch?:boolean; preview:Preview; sharingWindow?:boolean; floating?:boolean
    overlay: string
    paused: boolean
    watching: boolean
    onSource: (id: string, camera:boolean) => void
    onSample: (source: string, image: string) => void
    onError: (message: string) => void
    onClear: () => void
  } = $props()

  let video: HTMLVideoElement
  let photo = $state<HTMLImageElement>(undefined!)
  let picker: HTMLInputElement
  let stream = $state<MediaStream>()
  let cameras = $state<MediaDeviceInfo[]>([])
  let cameraId = $state('')
  let photoUrl = $state('')
  let label = $state('')
  let kind = $state<'camera' | 'window' | 'photo'>('camera')
  let source = $state('')
  let busy = $state(false)
  let launcher: ShareMenu
  export function toggleMenu() { return launcher.toggleMenu() }
  let pdf:File | undefined
  let current = $state(1)
  let total = $state(1)
  function fail(message:string) {stop();onError(message)}
  let ratio = $state(4 / 3)
  let turns = $state(0)
  let mirror = $state(false)
  let fitted = $derived(turns % 2 ? 1 / ratio : ratio)
  const toggleLabel = $derived(preview.collapsed ? 'Expand preview' : 'Collapse preview')
  $effect(()=>{ preview.ratio = fitted })
  let revision = 0

  function stop() {
    revision++
    preview.collapsed = false
    sharingWindow = false
    if (busy && kind === 'window' && !stream) cancelWindowPicker()
    release(stream)
    stream = undefined
    if (video) video.srcObject = null
    if (photoUrl.startsWith('blob:')) URL.revokeObjectURL(photoUrl)
    photoUrl = ''
    label = ''
    cameras = []
    busy = false
    turns = 0
    mirror = false
    pdf=undefined
    current=total=1
    launcher?.dismiss()
    if (source) {
      source = ''
      onSource('',false)
    }
  }

  onDestroy(stop)
  $effect(() => {
    if (paused) untrack(stop)
  })

  function ready() {
    busy = false
    sharingWindow = kind === 'window'
    source = sourceId()
    onSource(source,kind==='camera')
  }

  function resize() {
    if (!video?.videoHeight) return
    const next = video.videoWidth / video.videoHeight
    if (next === ratio) return
    ratio = next
    if (source && stream) ready()
  }

  async function start(type: 'camera' | 'window', id = '') {
    if (paused) return
    stop()
    const version = revision
    kind = type
    busy = true
    try {
      const auto = type === 'camera' && !id
      const preferred = auto ? deskViewId(await listCameras()) : undefined
      if (revision !== version) return
      let next: MediaStream
      try {
        next = await requestStream(type, preferred || id)
      } catch (error) {
        if (!preferred || revision !== version || (error as Error).name === 'NotAllowedError') throw error
        next = await requestStream('camera')
      }
      if (revision !== version) { release(next); return }
      stream = next
      if (type === 'camera') {
        // WebKit may hide device names until permission is granted. Finish
        // selection before attaching the stream or enabling paper capture.
        const devices = await listCameras()
        if (revision !== version) return
        cameras = devices
        const desk = auto && !preferred && deskViewId(devices)
        if (desk && desk !== next.getVideoTracks()[0]?.getSettings().deviceId) {
          try {
            const replacement = await requestStream('camera', desk)
            if (revision !== version) { release(replacement); return }
            release(next)
            stream = next = replacement
          } catch {
            if (revision !== version) return
            // Keep the original camera if Desk View disconnected.
          }
        }
      }
      const track = next.getVideoTracks()[0]
      if (!track || track.readyState === 'ended') throw new Error()
      track.onended = () => { if (version === revision) stop() }
      track.onmute = () => { if (version === revision && overlay) onClear() }
      label = track.label || (type === 'window' ? 'Shared window' : 'Camera')
      video.srcObject = next
      await video.play()
      if (version !== revision) return
      resize()
      ready()
      if (type === 'camera') cameraId = track.getSettings().deviceId || id
    } catch {
      if (revision !== version) return
      fail(type === 'window' ? 'No window was shared.' : 'Camera unavailable. Check camera access.')
    }
  }

  async function usePhoto(file=picker.files?.[0], page=1) {
    picker.value = ''
    if (!file || paused) return
    const document = file.type==='application/pdf' || file.name.toLowerCase().endsWith('.pdf')
    if (!document && !['image/png', 'image/jpeg', 'image/webp'].includes(file.type)) {
      onError('Choose a JPEG, PNG, WebP or PDF.')
      return
    }
    stop()
    kind = 'photo'
    busy = true
    label = file.name
    if(!document) {photoUrl=URL.createObjectURL(file);return}
    const version=revision
    try {
      const data=await readFile(file)
      if (version!==revision) return
      const result=await command<{image:string;total:number}>('share_page',{account,data,page})
      if(version!==revision || paused)return
      pdf=file
      current=page
      total=result.total
      photoUrl=result.image
    }catch(err){
      if(version===revision)fail((err as Error).message)
    }
  }

  function loaded(image: HTMLImageElement) {
    if (photoUrl && image.src === photoUrl) {
      ratio = image.naturalWidth / image.naturalHeight
      ready()
    }
  }

  export async function capture(): Promise<Capture> {
    const id = source
    if (!id || paused) return { source: '' }
    const track = stream?.getVideoTracks()[0]
    if (track?.readyState === 'ended') return { source:id, captureError:'track_ended' }
    if (track?.muted) return { source:id, captureError:'track_muted' }
    try {
      const image = await snapshot(photoUrl ? photo : video, turns, mirror)
      if (id !== source || paused) return { source:'' }
      return image ? {source:id, image} : {source:id, captureError:'frame_not_ready'}
    } catch {
      // A failed JPEG conversion must not stop sharing and cancel the question.
      if (id !== source || paused) return { source:'' }
      onError('Cannot read this image. Choose another source.')
      return {source:id, captureError:'encoding_failed'}
    }
  }

  $effect(() => {
    const id = source
    if (!id || paused || !watching) return
    let cancelled = false
    async function sample() {
      if (cancelled || paused || !watching || source !== id) return
      const result = await capture()
      if (!cancelled && result.image && result.source === id && watching) onSample(id, result.image)
    }
    untrack(() => void sample())
    const timer = photoUrl ? undefined : window.setInterval(sample, 3000)
    return () => { cancelled = true; window.clearInterval(timer) }
  })
</script>

<ShareMenu bind:this={launcher} {paused} {busy} {canWatch} {start} {stop} chooseFile={()=>picker.click()}/>
<input hidden type="file" bind:this={picker} aria-label="Choose a paper photo"
  accept="image/jpeg,image/png,image/webp,application/pdf" onchange={()=>usePhoto()}/>

<section class="floating" class:collapsed={preview.collapsed} hidden={!source} aria-label="Shared work"
  style:width={preview.w+'px'} style:height={preview.h+'px'}
  style:left={preview.left+'px'} style:top={preview.top+'px'}>
<div class="panel-head compact">
    <button class="resize" hidden={preview.collapsed} aria-label="Resize preview" title="Resize preview"
      onpointerdown={e=>preview.start(e,true)} onpointermove={e=>preview.move(e)}
      onlostpointercapture={()=>preview.end()} onkeydown={e=>preview.key(e,true)}>
      <svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor" stroke-linecap="round">
        <path d="M2 7L7 2M2 11L11 2"/>
      </svg>
    </button>
    <button class="move" aria-label="Move preview" title={label}
      onpointerdown={e=>preview.start(e)} onpointermove={e=>preview.move(e)}
      onlostpointercapture={()=>preview.end()} onkeydown={e=>preview.key(e)}>
      <i class:live={watching}></i><span>{label}</span>
    </button>
  <div class="actions">
    {#if overlay && source && !preview.collapsed}
      <button class="icon" title="Clear marks" aria-label="Clear marks" onclick={onClear}>
        <Icon name="eraser" size={16}/>
      </button>
    {/if}
    {#if sharingWindow && canFloat}
      {@const label = floating?'Hide floating scratchpad':'Show floating scratchpad'}
      <button class="icon" aria-label={label} title={label} aria-pressed={floating}
        onclick={()=>floating=!floating}><Icon name="float" size={16}/></button>
    {/if}
    <button class="icon fold" aria-label={toggleLabel} title={toggleLabel} aria-expanded={!preview.collapsed}
      onclick={()=>preview.collapsed=!preview.collapsed}>
      <Icon name="down" size={17}/>
    </button>
    <button class="quiet stop" aria-label="Stop sharing" title="Stop sharing" onclick={stop}>
      <Icon name="stop" size={14}/>
    </button>
  </div>
</div>
<!-- Keep the original media mounted for automatic and on-demand captures. -->
<div class="stage" aria-hidden={preview.collapsed}>
  <div class="sheet" style:width={'min(100cqw, ' + fitted * 100 + 'cqh)'} style:aspect-ratio={fitted}>
    <div class="media" style:width={turns % 2 ? 100 / fitted + '%' : '100%'}
      style:height={turns % 2 ? 100 * fitted + '%' : '100%'}
      style:transform={'translate(-50%, -50%) scaleX(' + (mirror ? -1 : 1) + ') rotate(' + turns * 90 + 'deg)'}>
      <video bind:this={video} muted playsinline hidden={!stream} onresize={resize}></video>
      {#if photoUrl}
        {#key photoUrl}
          <img bind:this={photo} src={photoUrl} alt="Your paper"
            onload={() => loaded(photo)}
            onerror={() => fail('Cannot open this image.')}/>
        {/key}
      {/if}
    </div>
    {#if overlay && source}
      <img class="marks" alt="Marks from Hoot" src={'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(overlay)}/>
    {/if}
  </div>

</div>
{#if source && !preview.collapsed}
  <div class="tools overlayTools">
    {#if total>1}
      <button class="icon" aria-label="Previous PDF page" disabled={current<=1} onclick={()=>usePhoto(pdf,current-1)}><Icon name="left" size={16}/></button>
      <span>{current}/{total}</span>
      <button class="icon" aria-label="Next PDF page" disabled={current>=total} onclick={()=>usePhoto(pdf,current+1)}><Icon name="right" size={16}/></button>
    {:else}
    <Icon name={kind === 'photo' ? 'image' : kind === 'window' ? 'screen' : 'cam'} size={16}/>
    {#if kind === 'camera' && cameras.length > 1}
      <select use:dropdown aria-label="Camera" value={cameraId} onchange={e => start('camera', e.currentTarget.value)}>
        {#each cameras as device, i}
          <option value={device.deviceId}>{device.label || 'Camera ' + (i+1)}</option>
        {/each}
      </select>
    {/if}
    {#if kind === 'photo'}
      <button class="quiet" title="Replace photo" aria-label="Replace photo" onclick={() => picker.click()}><Icon name="image" size={17}/></button>
    {/if}
    {/if}
    <button class="icon" title="Rotate clockwise" aria-label="Rotate clockwise"
      onclick={() => { turns = (turns + 1) % 4; ready() }}><Icon name="refresh" size={17}/></button>
    <button class="icon" title="Mirror image" aria-label="Mirror image" aria-pressed={mirror}
      onclick={() => { mirror = !mirror; ready() }}>
      <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" stroke="currentColor" fill="none"
        stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">
        <path d="M12 3v18M8.5 5 2 18h6.5ZM15.5 5 22 18h-6.5Z"/>
      </svg>
    </button>
  </div>
{/if}

</section>
<style>
  .floating[hidden] {display:none}
  .floating {display:flex; flex-direction:column; position:absolute; z-index:5; border-radius:15px; overflow:hidden; background:var(--paper);
    box-shadow:0 0 0 1px #20362d24,0 2px 4px #20362d17,0 10px 30px #20362d24}
  .floating.collapsed {border-radius:18px; box-shadow:0 0 0 1px #20362d24,0 3px 12px #20362d19}
  .collapsed .stage {position:absolute; inset:0; opacity:0; pointer-events:none}
  .collapsed .move {padding-left:10px}
  .collapsed .fold :global(svg) {transform:rotate(180deg)}
  @media (prefers-reduced-motion:no-preference) {
    .fold :global(svg) {transition:transform 180ms var(--ease-out)}
  }
  .actions, .tools { display: flex; align-items: center; gap: 6px; }
  .actions {margin-left:auto; gap:4px; flex:none}
  .compact {padding:0 6px; gap:0; height:36px; min-height:36px; flex-basis:36px; background:#f9f9f5}
  .compact .quiet,.compact .icon {width:27px; min-height:27px; height:27px; padding:0}
  .compact .stop {border-radius:50%; background:#f4e5dd}
  .move,.resize {height:100%; touch-action:none; user-select:none; color:var(--muted)}
  .move {cursor:grab; min-width:0; flex:1; padding:0 6px; justify-content:flex-start; font:12px var(--sans)}
  .move:active {cursor:grabbing; transform:none}
  .move span {white-space:nowrap; overflow:hidden; text-overflow:ellipsis}
  .move i {width:6px; height:6px; background:#909891; border-radius:50%; flex:none}
  .move .live {background:#408763}
  .resize {cursor:nwse-resize; width:22px; flex:none}
  .tools.overlayTools {position:absolute; inset:auto 6px 6px; padding:1px 4px; justify-content:center; border-radius:10px; background:#fffdf5f2;
    opacity:0; transition:opacity .16s; gap:2px; box-shadow:0 1px 4px #162c3820}
  .overlayTools .icon,.overlayTools .quiet {min-height:28px; height:28px; width:28px; padding:0}
  .compact:hover ~ .overlayTools,.stage:hover ~ .overlayTools,.tools.overlayTools:hover,.tools.overlayTools:focus-within,.overlayTools:has(:global(select[aria-expanded=true])) {opacity:1}
  @media (hover:none) {.tools.overlayTools {opacity:1}}
  .actions .quiet, .tools .quiet { font-size: 13px; white-space: nowrap; padding: 0 8px; }
  .actions .stop { color: var(--red); }
  .stage {
    position: relative; flex: 1; min-height: 0; overflow: auto;
    display: grid; place-items: center; container-type: size;
  }
  .stage { background-color: #eff0ef; overflow: hidden; }
  .sheet { position: relative; overflow: hidden; }
  .media, .marks { position: absolute; }
  .media { top: 50%; left: 50%; }
  .marks { inset: 0; pointer-events: none; }
  img, video { display: block; width: 100%; height: 100%; }
  video[hidden] { display: none; }
  .tools {
    padding: 6px 12px; border-top: 1px solid var(--line); color: var(--muted);
    font-size: 13px; flex-wrap: nowrap; min-width: 0;
  }
  .tools select, .tools span { min-width: 0; flex: 1; text-overflow: ellipsis; }
  .tools span { overflow: hidden; white-space: nowrap; }
  .tools select { color:inherit; background-color:transparent; border:0; padding:0 19px 0 3px; height:27px;background-position:right 1px center }
  .tools button { flex-shrink: 0; }
  .tools button[aria-pressed="true"] { color: var(--blue); background: #e4ecf1; }
</style>