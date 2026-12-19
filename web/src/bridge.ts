import type { EngineEvent } from './events'

export interface Command {
  type: string
  id?: string | number
  requestId?: string
  questionId?: number
  [key: string]: unknown
}
type Listener = (event: EngineEvent) => void
const handlers = new Set<Listener>()
const host = window as typeof window & {
  hootReceive: Listener
  __TAURI__?: { core: { invoke(cmd: string, args: object): Promise<unknown> } }
}
export const core = host.__TAURI__?.core
export const native = Boolean(core)
host.hootReceive = event => { for (const handler of handlers) handler(event) }

export function listen(handler: Listener) {
  handlers.add(handler)
  return () => { handlers.delete(handler) }
}

export function send(event: Command) {
  const line = JSON.stringify(event)
  if (host.__TAURI__) {
    void host.__TAURI__.core.invoke('send', { line }).catch(() => {
      if (typeof event.id==='number' && (event.type==='voice.prepare' || event.type==='voice.listen')) {
        host.hootReceive({type:event.type==='voice.prepare'?'voice.failed':'voice.inputError',
          id:event.id, text:'Voice could not start. Try again.'})
      } else host.hootReceive({ type: 'error', requestId:event.requestId, questionId:event.questionId, message: 'Cannot reach the tutor. Reopen Hootorial.' })
    })
  } else if (event.type === 'library') {
    // A standalone browser can preview the desk. It has no file or account access.
    queueMicrotask(() => host.hootReceive({
      type: 'library', requestId: event.requestId,
      ...(['account', 'list'].includes(String(event.op))
        ? { result: { items: [], email: '' } } : { error: 'Open the Mac app to use saved materials.' })
    }))
  }
}

export const canFloat = native && /Mac/.test(navigator.platform)
export function scratchpad(action:'open'|'close'|'ready'|'update'|'dismiss'|'collapse'|'enlarge'|'restore',page?:string) {
  return core!.invoke('scratchpad',{action,page})
}
