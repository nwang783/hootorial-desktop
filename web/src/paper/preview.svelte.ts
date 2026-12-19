// Geometry is relative to the scratchpad.
const margin = 16
const clamp = (n:number, low:number, high:number) => Math.max(low,Math.min(n,high))
export class Preview {
  areaWidth = $state(0)
  areaHeight = $state(0)
  ratio = $state(4/3)
  width = $state<number>()
  collapsed = $state(false)
  // Start in the bottom right corner. Retain the relative position on window resize.
  x = $state(1)
  y = $state(1)
  maxWidth = $derived(Math.min(this.areaWidth - 2*margin, (this.areaHeight - 2*margin - 36)*this.ratio))
  minWidth = $derived(Math.min(184,this.maxWidth))
  expandedWidth = $derived(Math.max(176,clamp(this.width ?? Math.min(258,this.areaWidth*.29),this.minWidth,this.maxWidth)))
  w = $derived(this.collapsed ? Math.min(202,this.expandedWidth) : this.expandedWidth)
  h = $derived(this.collapsed ? 36 : Math.min(this.areaHeight - 2*margin,36 + this.w/this.ratio))
  dx = $derived(Math.max(0,this.areaWidth-this.w-2*margin))
  dy = $derived(Math.max(0,this.areaHeight-this.h-2*margin))
  left = $derived(margin+this.x*this.dx)
  top = $derived(margin+this.y*this.dy)
  private drag?: {x:number; y:number; left:number; top:number; width:number; resize:boolean}

  private place(left:number, top:number) {
    if(this.dx) this.x = clamp((left-margin)/this.dx,0,1)
    if(this.dy) this.y = clamp((top-margin)/this.dy,0,1)
  }

  start(event:PointerEvent, resize=false) {
    if(event.button !== 0) return
    const el = event.currentTarget as HTMLElement
    el.setPointerCapture(event.pointerId)
    this.drag = {x:event.clientX, y:event.clientY, left:this.left, top:this.top, width:this.w, resize}
  }
  move(event:PointerEvent) {
    const d = this.drag
    if(!d || !(event.currentTarget as HTMLElement).hasPointerCapture(event.pointerId)) return
    const dx = event.clientX-d.x, dy = event.clientY-d.y
    if(!d.resize) return this.place(d.left+dx,d.top+dy)
    // Top-left grip grows away from the lower-right corner.
    const right = d.left+d.width
    const bottom = d.top+36+d.width/this.ratio
    const amount = Math.abs(dx)>Math.abs(dy) ? dx : dy*this.ratio
    const limit = Math.min(right-margin,(bottom-margin-36)*this.ratio,this.maxWidth)
    this.width = clamp(d.width-amount,this.minWidth,limit)
    this.place(right-this.w,bottom-this.h)
  }
  end() { this.drag = undefined }
  key(event:KeyboardEvent, resize=false) {
    const moves:Record<string,number[]> = {ArrowLeft:[-1,0],ArrowUp:[0,-1],ArrowRight:[1,0],ArrowDown:[0,1]}
    const move = moves[event.key]
    if(!move) return
    event.preventDefault()
    const [x,y] = move
    if(resize) this.width = clamp(this.w-(x+y)*20,this.minWidth,this.maxWidth)
    else this.place(this.left+20*x,this.top+20*y)
  }
}
