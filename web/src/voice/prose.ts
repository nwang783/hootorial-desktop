import { marked, type Token } from 'marked'

// Keep list text, emphasis and link labels. Never read code or URL destinations.
function prose(tokens:Token[]=[]):string {
  return tokens.map((token):string=>{
    switch (token.type) {
      case 'escape': return token.text
      case 'text':
        return token.tokens ? prose(token.tokens) : token.text
      case 'strong': case 'em': case 'del': case 'link':
        return prose(token.tokens)
      case 'heading': case 'paragraph': case 'blockquote': case 'list_item':
        return prose(token.tokens)+'\n'
      case 'list':
        return prose(token.items)
      default:
        return ' '
    }
  }).join('')
}

export function speechChunks(text:string):string[] {
  if(!text.trim())return []
  // Never let an embedded drawing or markup fragment reach the synthesizer.
  const safe=text.replace(/<(svg|script|style|html|canvas)\b[^>]*>[\s\S]*?(?:<\/\1\s*>|$)/gi,' ')
    .replace(/\$\$[\s\S]*?\$\$|\$[^$\n]+\$|\\\[[\s\S]*?\\\]|\\\(.*?\\\)/g,' ')
  const plain=prose(marked.lexer(safe,{silent:true})).replace(/https?:\/\/\S+/gi,' ')
    .replace(/&amp;/g,'and').replace(/&(?:[a-z]+|#\d+);/gi,' ')
  const chunks:string[]=[]
  for(const line of plain.split(/\n+/)) {
    const phrase=line.replace(/\s+/g,' ').trim()
    if(!/[\p{L}\p{N}]/u.test(phrase) || /[{}`]|<\/?[a-z]|\\[a-z]/i.test(phrase)) continue
    for(const sentence of phrase.split(/(?<=[.!?])\s+/)) {
      let rest=sentence
      while(rest.length>400) {
        const split=rest.lastIndexOf(' ',400)
        const at=split>0?split:400
        chunks.push(rest.slice(0,at))
        rest=rest.slice(at).trim()
      }
      if(rest)chunks.push(rest)
    }
  }
  return chunks
}
