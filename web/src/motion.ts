import {tick} from 'svelte'

const reduced = () => document.hidden || matchMedia('(prefers-reduced-motion: reduce)').matches

// The spine stays on the side the reader is returning to.
export function turn(element:HTMLElement|null, back=false) {
  if(!element || reduced())return
  element.animate([
    {transform:'perspective(1350px) translateX('+(back?'-2%':'2%')+') rotateY('+(back?'-5deg':'5deg')+')',
     transformOrigin:back?'right center':'left center',opacity:.72},
    {transform:'none',opacity:1}
  ],{duration:270,easing:'cubic-bezier(.2,.72,.25,1)'})
}

export function navigatePage(change:()=>void,back:boolean){
  if(reduced()){change();return}
  if(!document.startViewTransition){
    change()
    void tick().then(()=>turn(document.querySelector('.dashboard .content'),back))
    return
  }
  document.documentElement.dataset.turn=back?'back':'forward'
  document.startViewTransition(async()=>{change();await tick()})
}

export function popup(_node:HTMLElement,_params:unknown,{direction}:{direction:string}){
  const opening=direction==='in'
  return {
    duration:reduced()?0:opening?210:135,
    easing:(t:number)=>1-(1-t)**3,
    css:(t:number)=>'opacity:'+t+';transform:perspective(950px) translateY('+((1-t)*10)+'px) rotateX('+((1-t)*3)+'deg) scale('+(0.98+t*.02)+')'
  }
}
