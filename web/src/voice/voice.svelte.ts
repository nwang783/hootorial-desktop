import { core, native as hasHost, send } from '../bridge'
import type { VoiceEvent } from '../events'
import { speechChunks } from './prose'
import { microphone, Player } from './audio'

type Settings = {provider:'mac'|'pipecat', size:string, detector:string, voice:string}
const words = (s:string) => s.toLowerCase().match(/[a-z0-9']+/g)?.join(' ') ?? ''

export class Voice {
  hasMac = !!core && /Mac/.test(navigator.platform)
  installed = $state<boolean | undefined>()
  missing = $state<number|null>()
  offline = $state(false)
  private cacheID = -1
  mic = $state(false)
  startingMic = $state(false)
  speaker = $state(false)
  listening = $state(false)
  partial = $state('')
  playing = $state(false)
  ready = $state(false)
  busy = $state(false)
  progress = $state(0)
  message = $state('')
  settings = $state<Settings>({provider:'pipecat', size:'medium', detector:'firered', voice:'af_heart'})

  startingSpeaker = $derived(this.speaker && !this.ready)
  startup = $derived.by(() => {
    if (!this.startingMic && !this.startingSpeaker) return ''
    if (this.busy && this.progress > 0 && this.progress < 1) return 'Preparing voice · ' + Math.floor(100*this.progress) + '%'
    return this.startingMic ? 'Starting microphone' : 'Preparing voice'
  })

  private seq = 0
  private setupID = -1
  private inputID = -1
  private outputID = -1
  private release?: () => void
  private player = new Player()
  private buffered = Promise.resolve()
  private queue: string[] = []
  private phrase = $state('')
  preparing = $derived(!!this.phrase && !this.playing)
  private heard = ''
  private reference = ''
  private echo = ''
  private ended = -Infinity
  private timer?: number

  constructor(private transcript:(text:string, interrupted:boolean)=>void, private error:(message:string)=>void,
              private changed:()=>void) {
    window.addEventListener('native-voice', this.nativeEvent)
  }

  private nativeEvent = (e:Event) => this.handle((e as CustomEvent).detail)
  private command(type:string, id:number, fields = {}) {
    const event = {type: 'voice.' + type, id, ...fields}
    if (this.settings.provider !== 'mac') return send(event)
    void core!.invoke('media', {channel:'voice', line:JSON.stringify(event)}).catch(() => {
      if (id === this.setupID) this.handle({type:'voice.failed', id, text:'Mac speech is unavailable. You can still type.'})
      else if (id === this.outputID) this.outputFailure()
      else if (id === this.inputID) this.inputFailure('Mac dictation is unavailable. You can still type.')
    })
  }

  checkPackages() {
    if (hasHost) send({type:'voice.status', id:0})
  }

  inspectCache(size:string, detector:string) {
    if (!hasHost) return
    this.missing = undefined
    this.cacheID = ++this.seq
    send({type:'voice.cache', id:this.cacheID, size, detector})
  }

  chooseVoice(value:string) {
    if (this.busy) return
    this.stop()
    this.speaker = this.ready = false
    this.message = ''
    this.settings.provider = value === 'mac' ? 'mac' : 'pipecat'
    if (value !== 'mac') this.settings.voice = value
  }

  prepare(settings:Settings) {
    if (this.busy) return
    if (!hasHost) {
      this.message = 'Open the desktop app to use local speech. You can still type.'
      return
    }
    this.stop()
    this.speaker = this.ready = false
    this.load(settings)
  }

  private load(settings:Settings) {
    this.settings = {...settings}
    this.busy = true
    this.progress = 0
    this.message = ''
    this.setupID = ++this.seq
    this.command(settings.provider === 'mac' ? 'check' : 'prepare', this.setupID, settings)
  }

  private ensureVoice() {
    if (this.ready || this.busy) return true
    const useMac = this.hasMac && this.installed === false
    this.prepare(useMac ? {...this.settings, provider:'mac'} : this.settings)
    if (!this.busy) this.error(this.message)
    return this.busy
  }

  async toggleMic() {
    if (this.mic || this.startingMic) return this.mute()
    if (!this.ensureVoice()) return
    this.startingMic = true
    this.changed()
    if (this.ready) await this.startMic()
  }

  private async startMic() {
    const id = this.inputID = ++this.seq
    if (this.settings.provider === 'pipecat') {
      try {
        const release = await microphone(
          audio => { if (id === this.inputID) this.command('pcm', id, {audio}) },
          () => { if (id === this.inputID) this.inputFailure('The microphone disconnected. You can still type.') }
        )
        if (id !== this.inputID) return release()
        this.release = release
      } catch (error) {
        if (id === this.inputID) this.inputFailure(error instanceof DOMException && error.name === 'NotAllowedError'
          ? 'Allow microphone access in System Settings and try again.' : 'Could not start the microphone. Check your input device and try again.')
        return
      }
    }
    this.command('listen', id)
  }

  private mute() {
    if (!this.mic && !this.startingMic) return
    this.startingMic = false
    if (this.inputID >= 0) this.command('mute', this.inputID)
    this.inputID = -1
    this.release?.()
    this.release = undefined
    this.discardInput()
    this.mic = this.listening = false
    this.changed()
  }

  private inputFailure(message:string) {
    this.mute()
    this.error(message)
  }

  sourceChanged() {
    this.interrupt()
    if (this.inputID < 0) return
    this.mute()
    void this.toggleMic()
  }

  toggleSpeaker() {
    if (!this.speaker && !this.ensureVoice()) return
    this.speaker = !this.speaker
    if (!this.speaker) this.interrupt()
    else if (this.settings.provider === 'pipecat') void this.player.enable().catch(() => this.outputFailure())
    this.changed()
  }

  speak(text:string) {
    if (!this.speaker) return
    this.queue.push(...speechChunks(text))
    this.next()
  }

  private next() {
    if (!this.ready || this.listening || this.phrase || !this.queue.length) return
    this.phrase = this.queue.shift()!
    const id = this.outputID = ++this.seq
    this.timer = window.setTimeout(() => { if (this.outputID === id) this.outputFailure() }, 60000)
    this.command('speak', id, {text:this.phrase})
  }

  private start() {
    if (this.playing) return
    this.playing = true
    this.reference = this.phrase
    send({type:'playback', state:'start'})
    this.changed()
  }

  private finish(interrupted:boolean) {
    this.player.cancel()
    window.clearTimeout(this.timer)
    this.outputID = -1
    if (this.playing || interrupted) {
      send({type:'playback', state:interrupted ? 'interrupted' : 'end',
            heard:interrupted ? this.heard.trim() : this.phrase})
    }
    this.ended = performance.now()
    this.playing = false
    this.phrase = this.heard = ''
    this.changed()
    this.next()
  }

  interrupt() {
    this.queue = []
    if (!this.phrase) return
    this.command('cancel', this.outputID)
    this.finish(true)
  }

  private hold(value:boolean) {
    if (!this.phrase) return
    if (this.settings.provider === 'mac') this.command(value ? 'hold' : 'resume', this.outputID)
    else {
      const id = this.outputID
      void this.player.hold(value).catch(() => { if (id === this.outputID) this.outputFailure() })
    }
  }

  discardInput() {
    if (!this.listening) return
    this.listening = false
    this.partial = ''
    this.echo = ''
    send({type:'speaking', active:false, cancelled:true})
    this.hold(false)
    this.next()
    this.changed()
  }

  private outputFailure() {
    this.speaker = false
    this.interrupt()
    this.error('Playback stopped. You can read the transcript.')
  }

  handle({type,id,text='',audio,rate,progress,installed,missing,offline}:VoiceEvent) {
    if (id < 0) return
    if (type === 'voice.cache') {
      if (this.cacheID === id) {
        this.missing = missing
        this.offline = !!offline
      }
      return
    }
    if (type === 'voice.status') {
      this.installed = installed
      return
    }
    if (this.setupID === id) {
      if (type === 'voice.progress') this.progress = progress ?? 0
      if (type === 'voice.ready' || type === 'voice.failed') {
        const requested = this.startingMic || this.startingSpeaker
        if (type === 'voice.failed' && requested && this.hasMac && this.settings.provider !== 'mac') {
          // Both paths stay on the device. The offline demo may have no saved models.
          this.player.close()
          this.load({...this.settings, provider:'mac'})
          return
        }
        this.busy = false
        this.ready = type === 'voice.ready'
        this.message = this.ready ? '' : 'Voice could not start. Try again.'
        this.setupID = -1
        if (this.ready) {
          if (this.startingMic) void this.startMic()
          this.next()
        } else if (requested) {
          this.stop()
          this.error(this.message)
        }
        this.changed()
      }
    } else if (this.inputID === id) {
      if ((type === 'voice.listening' || type === 'voice.speech') && this.startingMic) {
        this.startingMic = false
        this.mic = true
        this.changed()
      }
      if (type === 'voice.inputError') return this.inputFailure(text)
      if (type === 'voice.gap' && this.listening) {
        this.discardInput()
        this.error('Audio skipped. Please repeat that.')
      }
      if (type === 'voice.speech' && !this.listening) {
        this.echo = this.playing || performance.now() - this.ended < 700 ? words(this.reference) : ''
        this.listening = true
        this.hold(true)
        send({type:'speaking', active:true})
        this.changed()
      }
      if ((type === 'voice.partial' || type === 'voice.transcript') && this.listening) {
        const normalized = words(text)
        const echo = normalized.split(' ').length >= 3 && (' ' + this.echo + ' ').includes(' ' + normalized + ' ')
        if (type === 'voice.partial') {
          this.partial = echo ? '' : text.trim()
          return
        }
        this.partial = ''
        if (!normalized || echo || /^(?:uh+|um+|hmm+|erm+)$/.test(normalized)) return this.discardInput()
        this.listening = false
        this.echo = ''
        const interrupted = !!this.phrase
        this.interrupt()
        send({type:'speaking', active:false})
        this.transcript(text, interrupted)
        this.changed()
      }
    } else if (this.outputID === id) {
      if (type === 'voice.start') {
        this.start()
        if (this.listening) this.hold(true)
      }
      if (type === 'voice.heard') this.heard = text
      if (type === 'voice.end') this.finish(false)
      if (type === 'voice.outputError') this.outputFailure()
      if (type === 'voice.audio' && audio && rate) {
        this.buffered = this.buffered.then(async () => {
          if (id !== this.outputID) return
          await this.player.append(audio, rate, () => this.outputID === id, () => this.start())
        }).catch(() => { if (id === this.outputID) this.outputFailure() })
      }
      if (type === 'voice.synthesized') {
        void this.buffered.then(() => {
          if (id === this.outputID) this.player.drain(() => this.finish(false))
        })
      }
    }
  }

  stop() {
    // A late setup result may warm the cache, but must never open a device.
    if (this.startingSpeaker) this.speaker = false
    this.mute()
    this.interrupt()
    this.player.close()
    this.echo = this.reference = ''
    this.ended = -Infinity
  }

  destroy() {
    this.stop()
    window.removeEventListener('native-voice', this.nativeEvent)
  }
}
