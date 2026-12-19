// Keep the recording local. The audio context resamples the device to 16 kHz.
export async function microphone(pcm: (data: string) => void, lost: () => void) {
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true },
  })
  const [track] = stream.getAudioTracks()
  let context: AudioContext | undefined
  let node: ScriptProcessorNode | undefined

  function release() {
    if (node) {
      node.onaudioprocess = null
      node.disconnect()
    }
    track.onended = null
    stream.getTracks().forEach(t => t.stop())
    void context?.close()
  }

  try {
    if (track.getSettings().echoCancellation === false) throw new Error()
    context = new AudioContext({ sampleRate: 16000 })
    await context.resume()
    if (context.sampleRate !== 16000 || context.state !== 'running') throw new Error()
    // A local file webview cannot always load an AudioWorklet module.
    node = context.createScriptProcessor(512, 1, 1)
    node.onaudioprocess = event => {
      const samples = event.inputBuffer.getChannelData(0)
      const bytes = new Uint8Array(samples.length * 2)
      const view = new DataView(bytes.buffer)
      for (let i = 0; i < samples.length; ++i) {
        view.setInt16(i * 2, Math.max(-32768, Math.min(32767, samples[i] * 32768)), true)
      }
      pcm(btoa(String.fromCharCode(...bytes)))
    }
    track.onended = lost
    context.createMediaStreamSource(stream).connect(node).connect(context.destination)
    return release
  } catch (error) {
    release()
    throw error
  }
}

export class Player {
  private context?: AudioContext
  private queue = new Set<AudioBufferSourceNode>()
  private until = 0
  private done?: () => void

  private held = false

  async hold(value: boolean) {
    this.held = value
    if (!this.context) return
    if (value) await this.context.suspend()
    else await this.context.resume()
  }

  async enable() {
    this.context ??= new AudioContext()
    if (!this.held) await this.context.resume()
  }

  async append(data: string, rate: number, valid: () => boolean, started: () => void) {
    await this.enable()
    if (!valid()) return
    const ctx = this.context!
    if (!this.held && ctx.state !== 'running') throw new Error()
    const pcm = Uint8Array.from(atob(data), c => c.charCodeAt(0))
    const src = ctx.createBufferSource()
    src.buffer = ctx.createBuffer(1, pcm.length / 2, rate)
    const audio = src.buffer.getChannelData(0)
    const bytes = new DataView(pcm.buffer)
    for (let i = 0; i < audio.length; i++) audio[i] = bytes.getInt16(i * 2, true) / 32768
    src.connect(ctx.destination)
    this.queue.add(src)
    src.onended = () => {
      this.queue.delete(src)
      src.disconnect()
      if (!this.queue.size) this.done?.()
    }
    this.until = Math.max(ctx.currentTime, this.until)
    src.start(this.until)
    this.until += src.buffer.duration
    started()
  }

  drain(done: () => void) {
    if (this.queue.size) this.done = done
    else done()
  }

  cancel() {
    this.held = false
    this.done = undefined
    this.until = 0
    this.queue.forEach(src => {
      src.onended = null
      src.stop()
      src.disconnect()
    })
    this.queue.clear()
  }

  close() {
    this.cancel()
    void this.context?.close()
    this.context = undefined
  }
}
