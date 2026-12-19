<script lang="ts">
  import Icon from '../Icon.svelte'
  import type { DeskModel } from './model.svelte'
  let {desk,compact=false}:{desk:DeskModel;compact?:boolean}=$props()
  const voice=$derived(desk.voice)
</script>
<div class="actions" class:compact>
  <button class="icon" class:active={voice.mic} aria-label="Microphone" aria-pressed={voice.mic}
    aria-busy={voice.startingMic} disabled={desk.paused} onclick={()=>voice.toggleMic()}
    title={voice.startingMic?'Cancel microphone startup':voice.mic?'Mute microphone':'Turn on microphone'}>
    <Icon name={voice.mic || voice.startingMic?'mic':'micOff'} size={18}/>
  </button>
  <button class="icon" class:active={voice.speaker} aria-label="Speaker" aria-pressed={voice.speaker}
    aria-busy={voice.startingSpeaker} disabled={desk.paused} onclick={()=>voice.toggleSpeaker()}
    title={voice.startingSpeaker?'Cancel voice startup':voice.speaker?'Mute Hoot':'Hear Hoot'}>
    <Icon name={voice.speaker?'speaker':'muted'} size={18}/>
  </button>
  {#if voice.playing}
    <button class="icon stop" aria-label="Stop playback" title="Stop playback" onclick={()=>voice.interrupt()}><Icon name="stop" size={13}/></button>
  {/if}
  <div class="space"></div>
  {#if !desk.limited}
    <button class="pause" aria-label={desk.paused?'Resume':'Pause'} class:active={desk.paused}
      onclick={()=>desk.pause(!desk.paused)}>
      <Icon name={desk.paused?'play':'pause'} size={14}/>{#if !compact}{desk.paused?'Resume':'Pause'}{/if}
    </button>
  {/if}
  <button class="end" disabled={!!desk.uploading} aria-label="End session" onclick={()=>desk.open('end')}>End</button>
</div>
<style>
  .actions {display:flex; align-items:center; margin:4px 17px 8px; gap:4px; color:#304d47; flex:none}
  button {height:31px; background:#fffef9c7; border-radius:9px; font-size:13px; gap:4px}
  button[aria-busy=true] {position:relative; color:var(--blue)}
  button[aria-busy=true]::after {content:''; position:absolute; inset:1px; border:1.5px solid #295e5826;
    border-top-color:var(--blue); border-radius:50%; animation:loading .95s linear infinite; pointer-events:none}
  @keyframes loading {to {transform:rotate(1turn)}}
  @media(prefers-reduced-motion:reduce){button[aria-busy=true]::after {animation:none}}
  .space {flex:1}
  .active,button:enabled:hover {color:var(--green); background:#dce9df}
  .pause {padding:0 10px 0 7px}
  .end,.stop {color:#933f2f}
  .end {padding:0 12px; background:#faeae3}
  .end:hover {color:#853928; background:#f4d6ca}
  .compact {margin:0;gap:2px}
  .compact .space {display:none}
  .compact .pause {padding:0 7px}
</style>
