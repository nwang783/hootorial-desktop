// node --test src/voice/voice.test.mjs. Fake only the Tauri transport and output device.
import { strict as assert } from 'node:assert'
import { test } from 'node:test'
import { fileURLToPath } from 'node:url'
import { build } from 'vite'
import { svelte } from '@sveltejs/vite-plugin-svelte'

const entry = fileURLToPath(new URL('./index.ts', import.meta.url))
const bundle = await build({
  configFile: false, plugins: [svelte()], logLevel: 'error',
  build: { lib: { entry, formats: ['es'], fileName: 'voice' }, write: false },
})
const code = (Array.isArray(bundle) ? bundle[0] : bundle).output[0].code
const commands = []
globalThis.window = new EventTarget()
window.setTimeout = setTimeout
window.clearTimeout = clearTimeout
window.__TAURI__ = {core: {invoke: async (method, args) => {
  if (method === 'media') assert.equal(args.channel, 'voice')
  commands.push(JSON.parse(args.line))
}}}
const {Voice} = await import('data:text/javascript;base64,' + Buffer.from(code).toString('base64'))

test('interruption keeps the spoken prefix and rejects stale output, noise and echo', async () => {
  const answers = []
  const voice = new Voice(text => answers.push(text), assert.fail, () => {})
  const dispatch = (type, id, text) => window.dispatchEvent(new CustomEvent('native-voice', {
    detail: {type: 'voice.' + type, id, text},
  }))
  voice.prepare({...voice.settings, provider:'mac'})
  dispatch('ready', commands.at(-1).id)
  voice.toggleSpeaker()
  await voice.toggleMic()
  const mic = commands.at(-1).id
  voice.speak('Try the other side.')
  const id = commands.at(-1).id
  dispatch('start', id)
  dispatch('heard', id, 'Try the ')
  voice.speak('This phrase will be cancelled.')
  dispatch('speech', mic)
  assert.equal(commands.at(-2).type,'voice.hold')
  dispatch('transcript', mic, 'Try the other side')
  assert.equal(commands.at(-1).type,'voice.resume')
  for (const noise of ['', 'Um...', '...']) {
    dispatch('speech', mic)
    dispatch('transcript', mic, noise)
    assert.equal(voice.playing,true)
    assert.equal(commands.at(-1).type,'voice.resume')
  }
  assert.ok(!commands.some(c => c.state === 'interrupted'))
  dispatch('speech', mic)
  dispatch('transcript', mic, 'No.')
  dispatch('end', id)
  assert.equal(voice.playing, false)
  assert.equal(commands.find(c => c.state === 'interrupted').heard, 'Try the')
  voice.speak('<svg>do not read this</svg>')
  assert.equal(commands.filter(c => c.type === 'voice.speak').length, 1)
  voice.stop()
  dispatch('transcript', mic, 'old question')
  assert.deepEqual(answers, ['No.'])
  assert.equal(voice.mic, false)
  voice.destroy()
})

test('Kokoro playback waits for the device and drops cancelled buffers', async () => {
  const nodes = [], devices = []
  globalThis.AudioContext = class {
    constructor({sampleRate} = {}) { this.sampleRate = sampleRate; devices.push(this) }
    createMediaStreamSource() {return {connect:node=>node}}
    createScriptProcessor() {return {connect(){}, disconnect(){}}}
    currentTime = 0
    state = 'running'
    resume() { this.state = 'running' }
    suspend() { this.state = 'suspended' }
    createBufferSource() {
      const node = {connect(){}, disconnect(){}, start(){}, stop(){this.stopped = true}}
      nodes.push(node)
      return node
    }
    createBuffer() {return {duration: .25, getChannelData: () => new Float32Array(1)}}
    close() {}
  }
  const voice = new Voice(assert.fail, assert.fail, () => {})
  voice.prepare(voice.settings)
  voice.handle({type:'voice.ready', id:commands.at(-1).id})
  voice.toggleSpeaker()
  const play = async () => {
    voice.speak('Think about the next step.')
    const id = commands.at(-1).id
    voice.handle({type:'voice.audio', id, audio:'AAA=', rate:24000})
    voice.handle({type:'voice.synthesized', id})
    await new Promise(resolve => setImmediate(resolve))
    assert.equal(voice.playing, true)
    return id
  }
  const track = {getSettings:()=>({echoCancellation:true}),stop(){}}
  Object.defineProperty(navigator, 'mediaDevices', {configurable:true, value:{
    getUserMedia:async()=>({getAudioTracks:()=>[track],getTracks:()=>[track]})
  }})
  await voice.toggleMic()
  const mic = commands.at(-1).id
  await play()
  voice.handle({type:'voice.speech', id:mic})
  assert.equal(devices[0].state,'suspended')
  voice.handle({type:'voice.transcript', id:mic, text:''})
  assert.equal(devices[0].state,'running')
  assert.equal(nodes.length,1)
  assert.ok(!nodes[0].stopped)
  nodes[0].onended()
  assert.equal(commands.at(-1).state, 'end')
  voice.handle({type:'voice.speech', id:mic})
  voice.speak('A reply arrived during noise.')
  assert.equal(commands.at(-1).type,'speaking')
  voice.handle({type:'voice.transcript', id:mic, text:'Um.'})
  assert.equal(commands.at(-1).text,'A reply arrived during noise.')
  voice.interrupt()
  const id = await play()
  voice.stop()
  delete navigator.mediaDevices
  voice.handle({type:'voice.audio', id, audio:'AAA=', rate:24000})
  await new Promise(resolve => setImmediate(resolve))
  assert.equal(nodes.length, 2)
  assert.ok(nodes[1].stopped)
  assert.equal(commands.at(-1).state, 'interrupted')
  voice.destroy()
})

test('a backlog clears a partial utterance without muting or submitting it', async () => {
  const errors = [], replies = []
  const v = new Voice(t => replies.push(t), m => errors.push(m), () => {})
  v.prepare({...v.settings,provider:'mac'})
  v.handle({type:'voice.ready', id:commands.at(-1).id})
  await v.toggleMic()
  const id = commands.at(-1).id
  v.handle({type:'voice.speech',id})
  v.handle({type:'voice.gap',id})
  assert.equal(v.mic,true)
  assert.equal(v.listening,false)
  assert.equal(commands.at(-1).cancelled,true)
  assert.equal(errors.length,1)
  v.handle({type:'voice.speech',id})
  v.handle({type:'voice.transcript',id,text:'Two'})
  assert.deepEqual(replies,['Two'])
  v.destroy()
})

test('Markdown lists and emphasis leave speech intact and code stays silent', () => {
  const v = new Voice(()=>{},assert.fail,()=>{})
  v.prepare({...v.settings,provider:'mac'})
  v.handle({type:'voice.ready',id:commands.at(-1).id})
  v.toggleSpeaker()
  const start=commands.length
  v.speak('Imagine a combination lock.\n\n- **Checking:** Try a code.\n- **Solving:** Find a code.\n\n```js\nalert(1)\n```\n\nWhat is the *difference*?')
  for(let i=0;i<4;i++) {
    const id=commands.at(-1).id
    v.handle({type:'voice.start',id})
    v.handle({type:'voice.end',id})
  }
  assert.deepEqual(commands.slice(start).filter(c=>c.type==='voice.speak').map(c=>c.text),[
    'Imagine a combination lock.', 'Checking: Try a code.', 'Solving: Find a code.', 'What is the difference?'
  ])
  v.destroy()
})

test('microphone starts after loading and reuses the same setup for a new lesson', async () => {
  const v=new Voice(assert.fail,assert.fail,()=>{})
  v.hasMac=true
  v.handle({type:'voice.status',id:0,installed:false})
  const before=commands.length
  await v.toggleMic()
  const setup=commands.at(-1)
  assert.equal(setup.type,'voice.check')
  assert.equal(v.startingMic,true)
  assert.equal(v.mic,false)
  v.handle({type:'voice.ready',id:setup.id})
  const input=commands.at(-1)
  assert.equal(input.type,'voice.listen')
  v.handle({type:'voice.listening',id:input.id})
  assert.equal(v.mic,true)
  assert.equal(v.speaker,false)
  v.stop()
  await v.toggleMic()
  assert.deepEqual(commands.slice(before).map(c=>c.type),['voice.check','voice.listen','voice.mute','voice.listen'])
  v.destroy()
})

test('cancelling startup, pausing or closing never turns on the microphone later', async ()=>{
  for(const cancel of [v=>v.toggleMic(),v=>v.stop(),v=>v.destroy()]){
    const v=new Voice(assert.fail,assert.fail,()=>{})
    await v.toggleMic()
    const setup=commands.at(-1)
    assert.equal(setup.type,'voice.prepare')
    await cancel(v)
    v.handle({type:'voice.ready',id:setup.id})
    assert.equal(v.mic,false)
    assert.equal(v.startingMic,false)
    assert.equal(v.startup,'')
    assert.equal(commands.at(-1),setup)
    v.destroy()
  }
})

test('speaker and mic share startup and can be cancelled independently', async ()=>{
  const v=new Voice(assert.fail,assert.fail,()=>{})
  v.hasMac=true
  v.installed=false
  v.toggleSpeaker()
  const setup=commands.at(-1)
  assert.equal(setup.type,'voice.check')
  assert.equal(v.startingMic,false)
  await v.toggleMic()
  assert.equal(v.startingSpeaker,true)
  assert.equal(v.startingMic,true)
  await v.toggleMic()
  v.speak('Take your time.')
  assert.equal(commands.at(-1),setup)
  v.handle({type:'voice.ready',id:setup.id})
  assert.equal(commands.at(-1).type,'voice.speak')
  assert.equal(v.mic,false)
  assert.equal(v.speaker,true)
  v.destroy()
})

test('failed startup can retry and does not accept stale setup replies', async ()=>{
  const errors=[]
  const v=new Voice(assert.fail,e=>errors.push(e),()=>{})
  v.hasMac=false
  await v.toggleMic()
  const failed=commands.at(-1)
  v.handle({type:'voice.failed',id:failed.id})
  assert.equal(errors.length,1)
  assert.ok(!v.startingMic && !v.mic && !v.busy)
  await v.toggleMic()
  const second=commands.at(-1)
  assert.notEqual(failed.id,second.id)
  v.handle({type:'voice.ready',id:failed.id})
  assert.equal(v.ready,false)
  v.hasMac=true
  v.handle({type:'voice.failed',id:second.id})
  const fallback=commands.at(-1)
  assert.equal(fallback.type,'voice.check')
  v.handle({type:'voice.ready',id:fallback.id})
  assert.equal(commands.at(-1).type,'voice.listen')
  assert.equal(errors.length,1)
  v.destroy()
})

test('cancelling while permission is pending releases a late stream without listening', async ()=>{
  let grant,stops=0
  const track={getSettings:()=>({echoCancellation:true}),stop(){stops++}}
  Object.defineProperty(navigator,'mediaDevices',{configurable:true,value:{
    getUserMedia:()=>new Promise(resolve=>grant=resolve)
  }})
  const v=new Voice(assert.fail,assert.fail,()=>{})
  try{
    await v.toggleMic()
    const start=commands.length
    v.handle({type:'voice.ready',id:commands.at(-1).id})
    v.stop()
    grant({getAudioTracks:()=>[track],getTracks:()=>[track]})
    await new Promise(resolve=>setImmediate(resolve))
    assert.equal(stops,1)
    assert.ok(!commands.slice(start).some(c=>c.type==='voice.listen'))
    assert.equal(v.mic,false)
  } finally {
    delete navigator.mediaDevices
    v.destroy()
  }
})

test('drafts stay local, follow corrections and clear on submit, discard and mute',async()=>{
  const messages=[]
  const v=new Voice(text=>messages.push(text),assert.fail,()=>{})
  v.prepare({...v.settings,provider:'mac'})
  v.handle({type:'voice.ready',id:commands.at(-1).id})
  await v.toggleMic()
  const id=commands.at(-1).id
  const emit=(name,text='')=>v.handle({type:'voice.'+name,id,text})
  emit('speech')
  const before=commands.length
  emit('partial','Find a')
  emit('partial','Find the slope')
  assert.equal(v.partial,'Find the slope')
  assert.equal(commands.length,before)
  assert.deepEqual(messages,[])
  emit('transcript','Find the slope.')
  assert.equal(v.partial,'')
  emit('partial','Stale draft')
  assert.equal(v.partial,'')
  emit('speech')
  emit('partial','A second question')
  v.discardInput()
  emit('transcript','Discarded.')
  assert.equal(v.partial,'')
  emit('speech')
  emit('partial','A third question')
  await v.toggleMic()
  emit('partial','Late')
  assert.equal(v.partial,'')
  assert.deepEqual(messages,['Find the slope.'])
  v.destroy()
})
