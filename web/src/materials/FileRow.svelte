<script lang="ts">
  import { tick } from 'svelte'
  import Icon from '../Icon.svelte'
  import { pageUnit, type Item, type Material } from './index'

  let { file, course, chosen, onDraft, onToggle, onDelete }: {
    file: Item
    course: string
    chosen?: Material
    onDraft: (pending:boolean) => void
    onToggle: (first?: number, last?: number) => Promise<boolean>
    onDelete: () => void
  } = $props()

  let editing = $state(false)
  let first = $state(1)
  let last = $state(1)
  let text = $state('')
  let invalid = $state(false)
  let checking = $state(false)
  let input = $state<HTMLInputElement>()
  let row: HTMLDivElement
  const total = $derived(file.pages)
  const unit = $derived(pageUnit(file.name))
  const noun = $derived(unit.toLowerCase())
  const all = $derived(first===1 && last===total)
  const count = $derived(last-first+1)
  const from = $derived(100*(first-1)/Math.max(1,total-1))
  const to = $derived(100*(last-1)/Math.max(1,total-1))
  const label = (a:number,b:number)=>a===b ? String(a) : a+'–'+b
  const summary = $derived(chosen?.first && chosen.last && (chosen.first!==1 || chosen.last!==total)
    ? label(chosen.first,chosen.last) : 'All '+noun+'s')

  // Never start with a previously selected full document while an excerpt is pending.
  $effect(()=>{
    if (!editing || (!invalid && first===(chosen?.first??1) && last===(chosen?.last??total))) return
    onDraft(true)
    return ()=>onDraft(false)
  })

  function set(a:number,b:number) {
    first=a
    last=b
    text=label(a,b)
    invalid=false
  }

  function parse(value:string) {
    text=value
    const match=value.trim().match(/^(\d+)(?:\s*[-–—]\s*(\d+))?$/)
    const a=Number(match?.[1]), b=Number(match?.[2] ?? a)
    invalid=!(a>=1 && a<=b && b<=total)
    if (!invalid) { first=a; last=b }
  }

  async function edit() {
    editing=!editing
    if(!editing)return
    set(chosen?.first ?? 1,chosen?.last ?? total)
    await tick()
    row.scrollIntoView({block:'nearest'})
    input?.select()
  }

  async function apply(range:boolean) {
    if (checking || (range && invalid)) return
    checking=true
    try {
      const accepted = range ? await onToggle(first,last) : await onToggle()
      if (accepted) editing=false
      else if (!editing && total>1) await edit()
    } finally {checking=false}
  }

  function toggle(event:Event) {
    // An unchecked file always has a valid default selection: the whole file.
    ;(event.target as HTMLInputElement).checked=!!chosen
    if (!chosen && editing && invalid) { input?.focus();return }
    void apply(!chosen && editing)
  }

  let drag:{thumb:'start'|'end'|'both'; at:number; first:number; last:number} | undefined
  function position(e:PointerEvent) {
    const box=(e.currentTarget as HTMLElement).getBoundingClientRect()
    const fraction=(e.clientX-box.left)/box.width
    return Math.max(1,Math.min(total,1+Math.round(fraction*(total-1))))
  }
  function begin(e:PointerEvent) {
    if(e.button!==0 || checking || row.closest('fieldset')?.disabled)return
    const at=position(e)
    const near=Math.ceil(10*(total-1)/(e.currentTarget as HTMLElement).clientWidth)
    const thumb = at>first+near && at<last-near && !all ? 'both' :
      at<(first+last)/2 || first===total ? 'start':'end'
    drag={thumb,at,first,last}
    ;(e.currentTarget as HTMLElement).setPointerCapture(e.pointerId)
    move(e)
  }
  function move(e:PointerEvent) {
    if(!drag)return
    const page=position(e)
    if(drag.thumb==='start') set(Math.min(page,last),last)
    if(drag.thumb==='end') set(first,Math.max(first,page))
    if(drag.thumb==='both') {
      const delta=Math.max(1-drag.first,Math.min(total-drag.last,page-drag.at))
      set(drag.first+delta,drag.last+delta)
    }
  }
</script>

<div class="entry" bind:this={row} aria-busy={checking}>
  <div class="row">
    <label>
      <input type="checkbox" checked={!!chosen || checking} onchange={toggle} aria-label={file.name}/>
      <Icon name="file" size={17}/>
      <span>{file.name}
        <small>
          {course || 'No class'} · {Math.max(1, Math.round(file.size / 1024)).toLocaleString()} KB
          {#if total} · {total} {noun}{total===1?'':'s'}{/if}
          {#if chosen} · ≈ {chosen.tokens.toLocaleString()} tokens{/if}
        </small>
      </span>
    </label>
    {#if total>1}
      <button class="range" type="button" onclick={edit} aria-expanded={editing} aria-label={unit+' range for '+file.name}>
        {editing?'Cancel':summary}<Icon name={editing?'close':'down'} size={14}/>
      </button>
    {/if}
    {#if !chosen}
      <button class="icon" type="button" aria-label={'Delete ' + file.name} title="Delete saved file" onclick={onDelete}>
        <Icon name="clear" size={16}/>
      </button>
    {/if}
  </div>
  {#if editing}
    <div class="pages">
      <div class="track" style:--from={from+'%'} style:--to={to+'%'}
        role="group" aria-label={unit+' range'} onpointerdown={begin} onpointermove={move} onlostpointercapture={()=>drag=undefined}>
        <div class="rail"></div>
        <input type="range" aria-label={'First '+noun} min="1" max={total} value={first}
          oninput={e=>set(Math.min(e.currentTarget.valueAsNumber,last),last)}/>
        <input type="range" aria-label={'Last '+noun} min="1" max={total} value={last}
          oninput={e=>set(first,Math.max(e.currentTarget.valueAsNumber,first))}/>
      </div>
      <div class="actions">
        <input type="text" bind:this={input} aria-label={unit+'s'} value={text} aria-invalid={invalid}
          placeholder="1–20" oninput={e=>parse(e.currentTarget.value)}
          onkeydown={e=>{
            if(e.key==='Enter'){e.preventDefault();void apply(true)}
            if(e.key==='Escape'){e.preventDefault();editing=false}
          }}/>
        <small>of {total}</small>
        <button type="button" class="all" disabled={all && !invalid} onclick={()=>set(1,total)}>All</button>
        <button type="button" class="primary compact-action" disabled={invalid || checking} onclick={()=>apply(true)}>
          {invalid?'Apply':'Use '+count+' '+noun+(count===1?'':'s')}
        </button>
      </div>
      {#if invalid}<small class="error">Enter a {noun} or range from 1 to {total}.</small>{/if}
    </div>
  {/if}
  {#if chosen?.notice}<small class="notice">{chosen.notice}</small>{/if}
</div>

<style>
  .entry {padding:10px 2px; border-bottom:1px solid var(--line)}
  .row,label,.actions {display:flex; align-items:center; gap:8px}
  label {flex:1; min-width:0; cursor:pointer}
  input[type=checkbox] {flex:none; width:16px; height:16px; margin:0; accent-color:var(--blue)}
  .row :global(svg) {flex:none; color:var(--muted)}
  span {font-size:14px; line-height:1.45; overflow-wrap:anywhere}
  small {display:block; margin-top:2px; color:var(--muted); font-size:12px}
  .range,.all {font-size:13px; color:var(--blue); gap:4px; white-space:nowrap; min-height:30px}
  .range:hover,.all:enabled:hover {text-decoration:underline}
  .pages,.notice {margin:6px 2px 0 25px; font-size:13px}
  .pages {background:#f5f5ee; padding:5px 13px 11px; border-radius:11px}
  .track {position:relative; height:36px; margin:0 8px 3px; cursor:pointer; touch-action:none; user-select:none}
  .rail {position:absolute; inset:16px 0; border-radius:2px; background:linear-gradient(to right,#d7dcd5 var(--from),var(--blue) var(--from),var(--blue) var(--to),#d7dcd5 var(--to))}
  .track input {appearance:none; pointer-events:none; margin:0; position:absolute; top:0; left:-8px; width:calc(100% + 16px); height:36px; background:transparent}
  .track input::-webkit-slider-thumb {appearance:none; width:16px; height:16px; border-radius:50%; border:1px solid #68877e; background:white; box-shadow:0 1px 4px #2343352b}
  .track input:focus-visible {outline:none;z-index:1}
  .track input:focus-visible::-webkit-slider-thumb {box-shadow:0 0 0 3px #77767055}
  .actions small {margin:0; white-space:nowrap}
  input[type=text] {width:92px; height:31px; border:1px solid var(--line); border-radius:7px; background:var(--paper); text-align:center; font-variant-numeric:tabular-nums}
  input[type=text]:focus {outline:none; border-color:#96948d}
  .all {margin-left:auto; padding:0 5px}
  .primary {font-size:13px; padding:0 12px; min-height:31px}
  .error {color:var(--red);margin-top:7px}
</style>
