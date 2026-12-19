<script lang="ts">
  import Icon from '../Icon.svelte'
  import {pageUnit, type Material} from '../materials'
  import type {ChatFile} from '../types'

  let {file,material,open}:{file:ChatFile;material?:Material;open:()=>void}=$props()
  const kind=$derived(file.name.split('.').at(-1)?.toUpperCase())
  const image=$derived(!file.pages && material?.images[0])
  const unit=$derived(pageUnit(file.name).toLowerCase())
  const size=$derived(file.size<1048576 ? Math.max(1,Math.round(file.size/1024))+' KB' : (file.size/1048576).toFixed(1)+' MB')
</script>

<button class="attachment" onclick={open} aria-label={'Preview '+file.name} title={file.name}>
  {#if image}<img src={image} alt="" loading="lazy"/>{/if}
  <span class="details">
    <Icon name={image?'image':'file'} size={18}/>
    <span class="caption">
      <span class="filename">{file.name}</span>
      <small>{kind} · {size}{#if file.pages} · {file.pages} {unit}{file.pages===1?'':'s'}{/if}</small>
      {#if !material}<small>Not attached</small>
      {:else if material.sourceId && material.first && material.last}<small>Attached · {material.first}–{material.last}</small>{/if}
    </span>
    <Icon name="expand" size={14}/>
  </span>
</button>

<style>
  .attachment {align-self:flex-end; display:flex; flex-direction:column; align-items:stretch;
    width:min(91%,280px); gap:0; text-align:left; overflow:hidden; background:#fffef9;
    border:1px solid #29473a30; border-radius:14px 14px 4px 14px; box-shadow:0 1px 3px #263a3509}
  .attachment:hover {background:#f4f7ef; border-color:#91a59a}
  img {display:block; width:100%; max-height:168px; object-fit:contain; background:#f4f4ee; border-bottom:1px solid var(--line)}
  .details {display:flex; align-items:center; gap:10px; padding:11px 12px; color:var(--blue)}
  .caption {display:grid; min-width:0; gap:3px; flex:1}
  .filename {white-space:nowrap; overflow:hidden; text-overflow:ellipsis; color:var(--ink)}
  small {color:var(--muted); font-size:12px; font-weight:400}
  .details :global(svg:last-child) {color:var(--muted)}
</style>
