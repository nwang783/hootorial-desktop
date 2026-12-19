import { listen, send } from '../bridge'

export type Material = {
  id: string
  name: string
  text: string
  images: string[]
  tokens: number
  sourceId?: string
  first?: number
  last?: number
  total?: number
  notice?: string
}
export type Selection = { course: string; materials: Material[] }
export type Item = {
  id: string
  name: string
  type: 'class' | 'file'
  size: number
  pages: number
  course: string
}

let next = 0
export function command<T>(op: string, fields: Record<string, unknown> = {}): Promise<T> {
  const requestId = 'library-' + ++next
  return new Promise((resolve, reject) => {
    const stop = listen(event => {
      if (event.type !== 'library' || event.requestId !== requestId) return
      clearTimeout(timer)
      stop()
      if (event.error) reject(new Error(event.error))
      else resolve(event.result as T)
    })
    const timer = setTimeout(() => {
      stop()
      reject(new Error('The library did not respond. Close this panel and try again.'))
    }, 30_000)
    send({ type: 'library', op, requestId, ...fields })
  })
}

let email = ''
const accounts = new Set<(email: string) => void>()

export function updateAccount(address: string) {
  if (address === email) return
  email = address
  accounts.forEach(callback => callback(email))
}

export function watchAccount(callback: (email: string) => void) {
  accounts.add(callback)
  callback(email)
  if (accounts.size === 1) {
    // A webview reload can leave the local Python service signed in.
    queueMicrotask(() => {
      void command<{ email: string }>('account').then(user => updateAccount(user.email), () => {})
    })
  }
  return () => { accounts.delete(callback) }
}

export async function signIn(op: 'login' | 'register' | 'google' | 'logout', address = '', password = '') {
  const user = await command<{ email: string }>(op, { email: address, password })
  updateAccount(user.email)
}

export const logout = () => signIn('logout')

export const fileTypes = '.pdf,.pptx,.docx,.txt,.md,.markdown,.jpg,.jpeg,.png,.webp'

export const pageUnit = (name:string) => /\.pptx$/i.test(name) ? 'Slide' : 'Page'

export function checkSelection(materials:Material[]) {
  if (new TextEncoder().encode(JSON.stringify(materials)).length > 14 * 1024 * 1024) {
    throw new Error('The selected files are too large together. Choose fewer files or pages.')
  }
}

export function applyMaterials(materials:Material[]) {
  const requestId = 'attachments-' + ++next
  return new Promise<void>((resolve,reject)=>{
    const stop=listen(event=>{
      if (!('requestId' in event) || event.requestId!==requestId) return
      if (event.type==='materials_accepted') resolve()
      else if (event.type==='error') reject(new Error(event.message))
      else return
      clearTimeout(timer)
      stop()
    })
    const timer=setTimeout(()=>{
      stop()
      reject(new Error('Could not confirm the attachment. Check Materials.'))
    },10000)
    send({type:'materials',materials,requestId})
  })
}

export async function uploadFile(account:string, course:string | undefined, file:File) {
  // Finder uses a narrow no-break space before AM/PM in screenshot names.
  const name = file.name.replace(/[\u00a0\u202f]/g,' ')
  if (!fileTypes.split(',').some(ext=>name.toLowerCase().endsWith(ext))) {
    throw new Error('Use a PDF, PPTX, DOCX, TXT, Markdown, JPEG, PNG or WebP file.')
  }
  const data = await readFile(file)
  return command<Item>('upload', { account, course, name, data })
}

export async function readFile(file: File) {
  if (!file.size || file.size > 8 * 1024 * 1024) throw new Error('Select a nonempty file of up to 8 MB.')
  return new Promise<string>((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result).split(',')[1])
    reader.onerror = () => reject(new Error('Cannot read the file. Try a new copy.'))
    reader.readAsDataURL(file)
  })
}

// WebKit can decode WebP even on systems where the local PDF reader cannot.
// Render once to remove metadata. The original remains unchanged.
export async function prepare(account: string, id: string, first?: number, last?: number) {
  const material = await command<Material>('prepare', { account, id, first, last })
  // Changing an excerpt must invalidate earlier copies just like removing a file.
  if (material.total && (material.first !== 1 || material.last !== material.total)) {
    material.sourceId = material.id
    material.id += ':' + material.first + '-' + material.last
  }
  if (!material.images[0]?.startsWith('data:image/webp;')) return material
  const image = new Image()
  image.src = material.images[0]
  try {
    await image.decode()
    const canvas = document.createElement('canvas')
    const ratio = Math.min(1536 / Math.max(image.width, image.height), 1)
    canvas.width = Math.max(1, Math.round(image.width * ratio))
    canvas.height = Math.max(1, Math.round(image.height * ratio))
    const ctx = canvas.getContext('2d')!
    ctx.fillStyle = 'white'
    ctx.fillRect(0, 0, canvas.width, canvas.height)
    ctx.drawImage(image, 0, 0, canvas.width, canvas.height)
    material.images = [canvas.toDataURL('image/jpeg', .91)]
    return material
  } catch {
    throw new Error('Cannot read this WebP image. Try a JPEG or PNG copy.')
  }
}
