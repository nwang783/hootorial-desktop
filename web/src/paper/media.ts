// Both the native host and browser provide a video-only MediaStream.
const host = window as Window & {
  hootorialWindowShare?: () => Promise<MediaStream>
  hootorialCancelWindowShare?: () => void
}

export function cancelWindowPicker() {
  host.hootorialCancelWindowShare?.()
}

export type Capture = {source:string; image?:string; captureError?:string}

export async function listCameras() {
  const devices = await navigator.mediaDevices.enumerateDevices().catch(() => [])
  return devices.filter(item => item.kind === 'videoinput')
}

export function deskViewId(cameras: MediaDeviceInfo[]) {
  return cameras.find(camera => camera.deviceId && /desk[\s-]*view/i.test(camera.label))?.deviceId
}

export function requestStream(kind: 'camera' | 'window', deviceId = '') {
  const devices = navigator.mediaDevices
  if (kind === 'window') {
    if (host.hootorialWindowShare) return host.hootorialWindowShare()
    return devices.getDisplayMedia({ video: { displaySurface: 'window' }, audio: false })
  }
  return devices.getUserMedia({
    video: {
      ...(deviceId ? { deviceId: { exact: deviceId } } : { facingMode: { ideal: 'environment' } }),
      width: { ideal: 1920 }, height: { ideal: 1440 }
    },
    audio: false
  })
}

export function release(stream?: MediaStream) {
  stream?.getTracks().forEach(track => track.stop())
}

export function sourceId() {
  return Array.from(crypto.getRandomValues(new Uint32Array(4)), n => n.toString(16).padStart(8, '0')).join('')
}

/** Draw the original pixels with exactly the orientation shown in the preview.
 * The tutor's SVG and the surrounding empty space never enter this canvas. */
export async function snapshot(input: HTMLVideoElement | HTMLImageElement, turns: number, mirror: boolean) {
  const video = input instanceof HTMLVideoElement
  if (video && input.readyState < 2) return
  const w = video ? input.videoWidth : input.naturalWidth
  const h = video ? input.videoHeight : input.naturalHeight
  if (!w || !h) return
  const scale = Math.min(1, 1536 / Math.max(w, h))
  const width = Math.round(scale * w)
  const height = Math.round(scale * h)
  if (Math.min(width, height) < 8) throw new Error('Invalid dimensions')
  const canvas = document.createElement('canvas')
  canvas.width = turns % 2 ? height : width
  canvas.height = turns % 2 ? width : height
  const ctx = canvas.getContext('2d')!
  ctx.fillStyle = 'white'
  ctx.fillRect(0, 0, canvas.width, canvas.height)
  ctx.translate(canvas.width / 2, canvas.height / 2)
  ctx.scale(mirror ? -1 : 1, 1)
  ctx.rotate(turns * Math.PI / 2)
  ctx.drawImage(input, -width / 2, -height / 2, width, height)
  // Keep JPEG compression off the synchronous path of the live preview.
  return new Promise<string>((resolve, reject) => {
    canvas.toBlob(blob => {
      if (!blob) return reject(new Error('No image'))
      const reader = new FileReader()
      reader.onload = () => resolve(reader.result as string)
      reader.onerror = () => reject(reader.error)
      reader.readAsDataURL(blob)
    }, 'image/jpeg', .93)
  })
}
