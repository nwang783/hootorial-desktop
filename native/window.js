// Convert a selected macOS window into the same kind of stream as a camera.
(() => {
  const post = id => window.__TAURI__.core.invoke('media', { channel: 'windowShare', line: String(id) })
  let serial = 0
  let active
  window.hootorialWindowShare = () => new Promise((resolve, reject) => {
    if (active) active.stop()
    const id = ++serial
    const canvas = document.createElement('canvas')
    const ctx = canvas.getContext('2d')
    let stream
    let drawing = false
    function stop() {
      if (active?.id !== id) return
      active = null
      clearTimeout(timer)
      void post(-id).catch(() => {})
      if (!stream) reject(new Error('Window sharing canceled or unavailable.'))
      else {
        const track = stream.getVideoTracks()[0]
        MediaStreamTrack.prototype.stop.call(track)
        track.dispatchEvent(new Event('ended'))
      }
    }
    const timer = setTimeout(stop, 60000)
    active = {
      id, stop,
      frame(jpeg) {
        if (!jpeg) return stop()
        if (drawing) return
        drawing = true
        const image = new Image()
        image.onerror = stop
        image.onload = () => {
          drawing = false
          if (active?.id !== id) return
          if (!stream) {
            canvas.width = image.naturalWidth
            canvas.height = image.naturalHeight
            stream = canvas.captureStream(12)
            stream.getVideoTracks()[0].stop = stop
            clearTimeout(timer)
            resolve(stream)
          }
          ctx.drawImage(image, 0, 0)
        }
        image.src = 'data:image/jpeg;base64,' + jpeg
      }
    }
    void post(id).catch(stop)
  })
  window.hootorialCancelWindowShare = () => active?.stop()
  window.hootWindowFrame = ({ id, jpeg }) => {
    if (active?.id === id) active.frame(jpeg)
  }
  window.addEventListener('pagehide', () => active?.stop())
})()
