<script lang="ts">
  let {label, value, min, max, reset, change}: {
    label:string; value:number; min:number; max:number; reset:number; change:(n:number)=>void
  } = $props()
  let drag = $state<{at:number; value:number}>()
  const set = (n:number) => change(Math.min(max, Math.max(min,n)))
  const point = (event: PointerEvent) => -event.clientX
  function keyboard(e:KeyboardEvent) {
    const delta = 20
    const keys:Record<string,number> = {Home:min, End:max, Enter:reset,
      ArrowUp:value-delta, ArrowLeft:value+delta, ArrowDown:value+delta, ArrowRight:value-delta}
    if (e.key in keys) {e.preventDefault(); set(keys[e.key])}
  }
</script>
<div role="slider" tabindex="0" aria-label={label} aria-orientation="horizontal"
  aria-valuenow={Math.round(value)} aria-valuemin={min} aria-valuemax={max}
  aria-valuetext={Math.round(value)+' pixels'} class="vertical" class:held={!!drag}
  title="Double-click to reset" onkeydown={keyboard} ondblclick={()=>set(reset)}
  onpointerdown={event=>{
    event.currentTarget.setPointerCapture(event.pointerId)
    drag = {at:point(event),value}
  }} onlostpointercapture={()=>drag=undefined}
  onpointermove={event=>{
    if (!drag) return
    set(drag.value + (point(event)-drag.at))
  }}></div>
<style>
  div {position:relative; background:var(--line); flex:none; z-index:2; cursor:col-resize; touch-action:none; width:1px}
  div::before,div::after {content:''; position:absolute; inset:0 -5px}
  div::after {inset:0 -1px; height:38px; margin:auto; border-radius:4px; opacity:0}
  div:focus-visible {outline:none}
  div:hover::after,div.held::after,div:focus-visible::after {background:var(--green); opacity:1}
</style>
