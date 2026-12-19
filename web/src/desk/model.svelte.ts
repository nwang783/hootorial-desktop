import { SvelteMap } from 'svelte/reactivity'
import type { Lesson, Page, Entry, Artifact, Submission } from '../types'
import { send, native } from '../bridge'
import type { DeskEvent } from '../events'
import type { Voice } from '../voice'

import { applyMaterials, checkSelection, command, prepare, uploadFile, type Item } from '../materials'
import type { Capture } from '../paper/media'
export type Sheet = 'materials' | 'voice' | 'end' | 'restart' | 'info'
export class DeskModel {
  config = $state<Lesson>(undefined!)
  id: string
  voice: Voice
  pages = $state<Page[]>([])
  active = $state('')
  artifact = $state<Artifact>()
  practicing = $state(false)
  private lastSubmission?: Submission
  overlay = $state('')
  status = $state('ready')
  problem = $state('')
  source = $state('')
  usage = $state(0)
  remaining = $state(888000)
  watching = $state(false)
  entries = $state<Entry[]>([])
  uploading = $state('')
  private uploads = Promise.resolve()
  private lastMessage = $derived(this.entries.findLastIndex(e=>e.who!=='File'))
  sheet = $state<Sheet>()
  issue = $state('')
  retryable = $state(false)
  // Keep direct questions separate from background paper reviews.
  waitingSince = $state<number>()
  paperSince = $state<number>()
  waiting = $derived(this.waitingSince !== undefined)
  interruptions = new SvelteMap<number,string>()
  tool = $state('')
  awaitingSpeech = $state(false)
  checking = $state(false)
  drawing = $state(false)
  drawingCue = $state('')
  responseSpeed = $state('')
  paused = $derived(['paused','limited','warning'].includes(this.status))
  limited = $derived(this.status === 'limited')
  local = $derived(this.config.mode === 'local')
  live = $derived(!this.local)
  title = $derived((this.artifact?.title || this.entries.find(e=>e.who==='You')?.text ||
    this.entries.find(e=>e.who==='File')?.file.name ||
    (this.local ? this.pages[0]?.revisions[0]?.[0]?.source : this.pages[0]?.title) ||
    'New chat').trim().replace(/\s+/g,' ').slice(0,80))
  capture: () => Promise<Capture> = async () => ({source:''})
  private version = 0
  private closed = false

  constructor(lesson: Lesson, voice: Voice) {
    this.id = lesson.chatId ?? crypto.randomUUID()
    this.config = lesson
    this.voice = voice
    this.watching = lesson.watching
  }

  open(key: Sheet) {
    this.activity()
    this.voice.stop()
    this.sheet = key
    this.issue = ''
    this.retryable = false
  }

  activity() {
    if (!this.paused && !this.closed) send({type:'activity'})
  }

  changeSource(id: string, review: boolean, camera:boolean) {
    this.source = id
    this.overlay = ''
    // A question still capturing can proceed without the old frame.
    if (this.closed || this.paused) return
    send({type:'source',source:id, camera, review:!!id && review})
    this.voice.sourceChanged()
  }

  private settle() {
    this.drawingCue = ''
    this.tool = ''
    this.awaitingSpeech = false
    this.waitingSince = undefined
    this.drawing = this.checking = false
  }

  private respond(text: string, streamed = false, direct = true) {
    if (direct) {
      this.retryable = false
      this.settle()
    }
    this.entries.push({who:'Hoot',text})
    if (!streamed && !this.sheet) this.voice.speak(text)
  }

  retry() {
    const last = this.entries[this.lastMessage]
    if (this.retryable && last?.who === 'You') void this.ask(last.text, {retry:true,submission:this.lastSubmission})
  }

  async ask(input: string, options: {retry?:boolean; spoken?:boolean; interrupted?:boolean; submission?:Submission} = {}) {
    if (this.uploading) await this.uploads
    const text = input.trim()
    if (this.paused || this.closed || !text || this.sheet) return
    if (this.waiting || options.interrupted) {
      const what = this.waiting ? 'Reply' : 'Audio'
      this.interruptions.set(this.lastMessage, what + (options.spoken ? ' interrupted by voice' : ' interrupted'))
    }
    this.voice.interrupt()
    this.voice.discardInput()
    this.retryable = false
    this.issue = ''
    if (this.local) {
      this.note(text)
      return
    }
    this.lastSubmission=options.submission
    if (!options.retry) this.entries.push({who:'You',text})
    this.drawingCue = ''
    this.tool = ''
    this.awaitingSpeech = false
    this.waitingSince = performance.now()
    this.checking = false
    this.drawing = false
    const ticket = ++this.version
    const fresh = options.submission ? {source:''} : await this.readPaper()
    if (ticket !== this.version || this.closed || this.paused) return
    const view = fresh.source === this.source ? fresh : {source:''}
    send({ type:'question', questionId:ticket, text, spoken:!!options.spoken, submission:options.submission, ...view })
  }

  dropFiles(account:string, files:File[]) {
    if (!files.length || this.closed || this.paused || this.sheet) return
    this.activity()
    this.uploading ||= files[0].name || 'file'
    // Read one file at a time so multiple drops preserve order and bound memory.
    const batch = this.uploads.then(()=>this.uploadBatch(account,files))
      .catch(error=>{this.issue=error.message})
      .finally(()=>{if (this.uploads===batch) this.uploading=''})
    this.uploads = batch
  }

  private async uploadBatch(account:string, files:File[]) {
    const course = this.config.selection.course
    let courseId: string | undefined
    if (course) {
      const {items} = await command<{items:Item[]}>('list',{account})
      courseId = items.find(i=>i.type==='class' && i.name===course)?.id
      if (!courseId) throw new Error('This class is no longer available.')
    }
    for (const file of files) {
      if (this.closed || this.paused) return
      this.uploading = file.name || 'file'
      let saved:Item
      try {
        saved = await uploadFile(account,courseId,file)
      } catch (error) {
        this.issue = file.name + ' — ' + (error as Error).message
        continue
      }
      if (this.closed) return
      const {id,name,pages,size} = saved
      try {
        await this.attach(account,id)
      } catch (error) {
        this.issue = 'Saved to Materials. ' + (error as Error).message
      }
      if (!this.closed) this.entries.push({who:'File',file:{id,name,pages,size}})
    }
  }

  private async attach(account:string, id:string) {
    const selected = this.config.selection.materials
    if (this.paused || selected.some(m=>(m.sourceId ?? m.id)===id)) return
    const item = await prepare(account,id)
    if (this.closed || this.paused) return
    const next = [...selected,item]
    checkSelection(next)
    if (this.live) await applyMaterials(next)
    if (!this.closed) this.config.selection.materials = next
  }

  private async readPaper(): Promise<Capture> {
    const source = this.source
    if (!source) return {source:''}
    let timeout: number | undefined
    try {
      return await Promise.race([
        this.capture(),
        new Promise<Capture>(resolve => {
          timeout = window.setTimeout(() => resolve({source,captureError:'capture_timeout'}), 2500)
        })
      ])
    } catch { return {source,captureError:'encoding_failed'} }
    finally { window.clearTimeout(timeout) }
  }

  private async refreshPaper(id:string, source:string) {
    if (!this.waiting || this.paused || !source || source !== this.source) return
    const version = this.version
    this.checking = true
    let fresh = await this.readPaper()
    if (fresh.captureError === 'track_muted' || fresh.captureError === 'frame_not_ready') {
      await new Promise(resolve => window.setTimeout(resolve, 180))
      if (!this.waiting || this.closed || this.paused || version !== this.version || source !== this.source) return
      fresh = await this.readPaper()
    }
    if (!this.waiting || this.closed || this.paused || version !== this.version || source !== this.source) return
    send({type:'paper_snapshot', id, source, image:fresh.source === source ? fresh.image : undefined,
      captureError:fresh.captureError})
  }

  note(text: string) {
    this.activity()
    const id = 'note-' + (this.pages.length + 1)
    this.pages.push({id, title:'Note ' + (this.pages.length + 1), revisions:[[{id,format:'note',source:text}]]})
    this.active = id
  }

  pause(value: boolean) {
    if (this.waiting) this.unanswered(true)
    this.version++
    this.settle()
    this.paperSince = undefined
    this.voice.stop()
    this.sheet = undefined
    this.overlay = ''
    this.status = value ? 'paused' : 'ready'
    if (native) send({type:value ? 'pause' : 'resume'})
  }

  clear() {
    this.overlay = ''
    send({type:'clear'})
  }

  private unanswered(interrupted:boolean) {
    this.settle()
    this.issue = interrupted ? 'Reply interrupted.' : 'Hoot finished without a reply.'
    this.retryable = this.entries[this.lastMessage]?.who === 'You'
  }

  handle(event: DeskEvent) {
    if (this.closed || (event.questionId != null && event.questionId !== this.version)) return
    switch (event.type) {
      case 'restored': this.entries = event.entries; break
      case 'state':
        this.status = event.status
        this.usage = event.usage
        this.remaining = event.remaining
        this.watching = event.watching
        this.problem = event.problem
        if (!this.waiting || event.workId === this.version) {
          this.tool = event.tool ?? ''
          this.awaitingSpeech = !!event.awaitingSpeech
        }
        if (event.work === 'paper') this.paperSince ??= performance.now()
        else this.paperSince = undefined
        if (this.paused) {
          if (this.waiting && event.work !== 'answer') this.unanswered(true)
          if (!this.waiting) this.version++
          this.voice.stop()
          this.sheet = undefined
        }
        break
      case 'capture_paper': void this.refreshPaper(event.id, event.source); break
      case 'question_end':
        if (this.waiting && event.deferred && !event.interrupted) this.settle()
        else if (this.waiting) this.unanswered(event.interrupted)
        break
      case 'stop_audio': this.voice.interrupt(); break
      case 'response_speed': this.responseSpeed=event.speed; break
      case 'drawing':
        if (this.waiting && !this.paused && !this.sheet && !this.drawingCue) {
          this.drawing = true
          this.drawingCue = event.text
          this.voice.speak(event.text)
        }
        break
      case 'reply': this.respond(event.text,event.streamed,event.questionId !== null); break
      case 'phrase': if (!this.sheet && !this.paused) this.voice.speak(event.text); break
      case 'artifact':
        this.artifact=event.item
        this.practicing=true
        break
      case 'pages':
        if(event.active && this.artifact)this.practicing=false
        this.pages = event.pages; this.active = event.active; this.drawing = this.waiting; break
      case 'overlay': if (event.source === this.source) this.overlay = event.svg; break
      case 'error':
        if (event.fatal) {
          this.paperSince = undefined
          this.voice.stop()
        }
        if (event.fatal || event.questionId != null || event.retryable) {
          this.retryable = !!event.retryable && this.entries[this.lastMessage]?.who === 'You'
          this.settle()
        }
        this.issue = event.message
        break
    }
  }

  release() {
    this.closed = true
    this.voice.stop()
    this.capture = async () => ({source:''})
  }
}
