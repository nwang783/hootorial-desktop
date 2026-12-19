// Give the standalone WebKit host the same two commands as the Tauri host.
(() => {
  const handlers = window.webkit.messageHandlers
  async function invoke(command, { channel, line }) {
    if (command === 'send') return handlers.hoot.postMessage(line)
    if (command === 'media' && (channel === 'voice' || channel === 'windowShare')) {
      return handlers[channel].postMessage(line)
    }
    throw new Error('Unknown desktop command.')
  }
  window.__TAURI__ = { core: { invoke } }
})()
