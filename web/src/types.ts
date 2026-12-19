import type { Item, Selection } from './materials'

export type Billing = 'plan' | 'developer'
export type Mode = Billing | 'local' | 'demo'
export type Access = {
  google?:boolean; demo?: boolean; developer: boolean; decisions: boolean; hosted?: boolean; plan: boolean; connected: boolean; account: string
  models?:string[]; efforts?:string[]; effort?:string; model: string; window: number; warning?: string
}
export const unavailable: Access = {
  developer: false, decisions: false, connected: false, plan: false,
  account: '', model: '', window: 0
}
export const artifactKinds = {quiz:'Quiz',flashcards:'Flashcards',diagram:'Diagram',animation:'Animation'}
export type Activity = {
  id:string; title:string; kind:keyof typeof artifactKinds; description:string; listener:'submit'|'discuss'|'none'
}
export type Artifact = Activity & {html:string}
export type Submission = {id:string;answers:[string,string][]}
export interface Lesson {
  artifactId?:string
  request?:string
  speed?: "standard" | "fast"
  chatId?: string
  chatTitle?: string
  mode: Mode
  model?: string
  effort?: string
  selection: Selection
  watching: boolean
  planConsent: boolean
}
export const blank = (): Selection => ({ course: '', materials: [] })
export interface Block { id: string; format: 'svg' | 'latex' | 'html' | 'note'; source: string }
export interface Page { id: string; title: string; revisions: Block[][] }
export type ChatFile = Pick<Item,'id'|'name'|'size'|'pages'>
export type Entry = {who:'Hoot'; text:string} | {who:'You'; text:string} | {who:'File'; file:ChatFile}
