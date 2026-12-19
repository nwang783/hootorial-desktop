// Events delivered by the desktop shell. Payloads stay in their owning domain.
import type { Access, Artifact, Entry, Mode, Page } from './types'

export type VoiceEvent = {
  type: `voice.${string}`
  id: number
  text?: string
  audio?: string
  rate?: number
  progress?: number
  installed?: boolean
  missing?: number | null
  offline?: boolean
}

export type DeskEvent = {questionId?: number | null} & (
  | {type: 'state'; status: 'ready' | 'reviewing' | 'paused' | 'limited' | 'warning' | 'suspended'
     usage: number; remaining: number; watching: boolean; problem: string
     work: 'answer' | 'paper' | ''; workId: number | null; tool: string; awaitingSpeech: boolean}
  | {type: 'restored'; entries: Entry[]}
  | {type: 'pages'; pages: Page[]; active: string}
  | {type: 'artifact'; item: Artifact}
  | {type: 'capture_paper'; id: string; source: string}
  | {type: 'overlay'; source: string; svg: string}
  | {type: 'question_end'; interrupted: boolean; deferred: boolean}
  | {type: 'response_speed'; speed: 'fast' | 'standard'}
  | {type: 'stop_audio'}
  | {type: 'phrase' | 'drawing'; text: string}
  | {type: 'reply'; text: string; streamed: boolean}
  | {type: 'error'; message: string; code?: string; fatal?: boolean; retryable?: boolean; requestId?: string | null}
)

export type EngineEvent =
  | DeskEvent
  | VoiceEvent
  | ({type: 'providers'} & Access)
  | {type: 'signed_in'; email: string}
  | {type: 'started'; mode: Mode}
  | {type: 'end'; reason: string}
  | {type: 'materials_accepted'; ids: string[]; requestId?: string | null}
  | {type: 'library'; requestId?: string; error?: string; result?: unknown}

export function isVoiceEvent(event: EngineEvent): event is VoiceEvent {
  return event.type.startsWith('voice.')
}
