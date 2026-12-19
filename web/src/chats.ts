import { command, prepare } from './materials'
import type { DeskModel } from './desk/model.svelte'
import type { Lesson } from './types'

export type Chat = {id: string; title: string; course: string; updated:number}
type Saved = Pick<Lesson,'mode'|'model'|'effort'> & {files:{id:string;first?:number;last?:number}[]}

export async function saveChat(account:string, desk:DeskModel) {
  if (!desk.entries.length && !desk.pages.length) return
  const {mode,model,effort,selection} = desk.config
  const files = selection.materials.map(item=>({id:item.sourceId ?? item.id,first:item.first,last:item.last}))
  return command<Chat>('save_chat', {account, id:desk.id, title:desk.config.chatTitle ?? desk.title, course:selection.course,
    chat:{mode,model,effort,files,artifactId:desk.artifact?.id,entries:desk.entries,pages:desk.pages,active:desk.active}})
}

export async function loadChat(account:string, chat:Chat) {
  const saved = await command<Saved>('get_chat',{account,id:chat.id})
  const materials = []
  let missing = false
  for (const file of saved.files) {
    try { materials.push(await prepare(account,file.id,file.first,file.last)) }
    catch { missing = true }
  }
  const lesson:Lesson = {chatId:chat.id,chatTitle:chat.title,mode:saved.mode,model:saved.model,effort:saved.effort,
    planConsent:saved.mode==='plan',watching:false,selection:{course:chat.course,materials}}
  return {lesson,missing}
}
