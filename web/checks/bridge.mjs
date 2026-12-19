// Playwright serializes this function into each test page. Keep the fixture self-contained.
export function bridge() {
  const svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 150"><path d="M20 130H225M30 140V12" stroke="#192F45" fill="none"/><path d="M30 125Q120 120 215 20" stroke="#295A8F" stroke-width="3" fill="none"/><path d="M70 118L190 40" stroke="#39745A" stroke-width="2" stroke-dasharray="6 5"/><circle cx="70" cy="118" r="4" fill="#39745A"/><circle cx="190" cy="40" r="4" fill="#39745A"/></svg>'
  const items = [
    { id: 'c1', name: 'Calculus I', type: 'class', size: 0, pages: 0, course: '' },
    { id: 'c2', name: 'Physics 2', type: 'class', size: 0, pages: 0, course: '' },
    { id: 'slides', name:'05-ComplexityTheory.pdf', type:'file', size:5984773, pages:144, course:'c1'},
    { id: 'f1', name: 'Limits worksheet.pdf', type: 'file', size: 82000, pages: 3, course: 'c1' },
    { id: 'f2', name: 'Derivatives notes.md', type: 'file', size: 4000, pages: 1, course: 'c1' },
    { id: 'f3', name: 'Lab 4 handout.pdf', type: 'file', size: 120000, pages: 2, course: 'c2' }
  ]
  const chats = [
    {id:'demo1',course:'Calculus I',title:'The chain rule'},
    {id:'demo2',course:'Calculus I',title:'Limits at infinity'},
    {id:'demo3',course:'Physics 2',title:'Electric potential'},
    {id:'demo4',course:'',title:'Reading a phase diagram'}
  ]
  chats.forEach((c,i)=>Object.assign(c,{updated:Date.now()-i*86400000}))
  const replies = [
    'Good start. The secant line joins two points on the curve. What happens to its slope as h gets smaller?',
    'Yes. The limit of the secant slopes is the slope of the tangent, so f\'(1) = 2.'
  ]
  const artifacts=[
    {id:'q',kind:'quiz',title:'Reading a tangent line',description:'Estimate the slope from a graph',listener:'submit'},
    {id:'f',kind:'flashcards',title:'Derivative rules',description:'Practice differentiation',listener:'none'},
    {id:'a',kind:'animation',title:'From secant to tangent',description:'Limits in motion',listener:'discuss'},
    {id:'d',kind:'diagram',title:'Unit circle',description:'Trigonometric functions',listener:'discuss'}
  ]
  let asked = 0, watching = false
  const rules=[{id:'r0',course:'',rule:'Give one hint at a time.'}]
  const topics=[{id:'t1',name:'Implicit differentiation',correct:1},{id:'t2',name:'Limits at infinity',correct:0}]
  const reply = event => setTimeout(() => window.hootReceive(event))
  const state = status => reply({ type: 'state', status, usage: .12, remaining: 800000, watching, problem: '' })
  window.__TAURI__ = { core: { invoke: async (command, args) => {
    if (command !== 'send') return
    const event = JSON.parse(args.line)
    if (event.type === 'voice.status') reply({type:'voice.status',id:event.id,installed:true})
    if (event.type === 'voice.prepare') {
      window.voiceLoads=(window.voiceLoads??0)+1
      window.finishLoad=()=>window.hootReceive({type:'voice.ready',id:event.id})
    }
    if (event.type === 'voice.listen') {
      window.micId=event.id
      reply({type:'voice.listening',id:event.id})
    }
    if (event.type === 'hello') reply({ type: 'providers', developer: false, decisions: true, hosted: true, plan: true,
      connected: true, account: 'you@example.com', model: 'gpt-6.3-astra', models:['gpt-6.3-astra','gpt-6.2-sol'], efforts:['low','medium'], effort:'low', window: 1050000 })
    if(['class_info','preferences','save_topic','delete_topic','save_preference','search_class'].includes(event.op)){
      let result={}
      if(event.op==='class_info')result={artifacts,files:items.filter(i=>i.course===event.course),topics:[...topics],status:{slides:'ready',f1:'ready',f2:'ready'}}
      if(event.op==='preferences')result={rules:[...rules],classes:items.filter(i=>i.type==='class')}
      if(event.op==='save_preference'){
        result={id:'r1',course:event.course,rule:event.rule}
        rules.push(result)
      }
      if(event.op==='save_topic') {
        if(event.id) topics.find(t=>t.id===event.id).name=event.name
        else topics.push({id:'t3',name:event.name,correct:0})
      }
      if(event.op==='delete_topic')topics.splice(topics.findIndex(t=>t.id===event.id),1)
      if(event.op==='search_class')result={hits:[{file:'slides',name:'05-ComplexityTheory.pdf',page:13,excerpt:event.vector?'How to verify a solution':'Check the solution'}],next_offset:null}
      reply({type:'library',requestId:event.requestId,result:structuredClone(result)})
      return
    }
    if(event.op==='read_page'){
      const canvas=document.createElement('canvas')
      canvas.width=event.page===10?360:640
      canvas.height=event.page===10?640:360
      const ctx=canvas.getContext('2d')
      ctx.fillStyle='#314955'
      ctx.fillRect(0,0,canvas.width,canvas.height)
      ctx.font='24px Georgia'
      ctx.fillStyle='white'
      ctx.fillText('Page '+event.page,30,45)
      const image=canvas.toDataURL('image/jpeg')
      window.readerCalls??=[]
      window.readerCalls.push(event.page)
      setTimeout(()=>reply({type:'library',requestId:event.requestId,result:{image}}),150)
      return
    }
    if(event.op==='prepare' && event.id==='slides'){
      const first=event.first??1, last=event.last??144
      reply({type:'library',requestId:event.requestId,result:{first,last,total:144,id:event.id,name:'05-ComplexityTheory.pdf',
        text:'Sample',images:[],tokens:Math.round(116585*(last-first+1)/144)}})
      return
    }
    if (event.type==='materials') {
      window.attached=event.materials
      reply({type:'materials_accepted',ids:event.materials.map(f=>f.id),requestId:event.requestId})
      return
    }
    if (event.op==='prepare' && event.id.startsWith('mock-')) {
      const {id,name,pages,original}=items.find(f=>f.id===event.id)
      const images=name.endsWith('.png')?['data:image/png;base64,'+original]:[]
      reply({type:'library',requestId:event.requestId,result:{id,name,images,text:images.length?'':'Sample text',tokens:200,total:pages,first:1,last:pages}})
      return
    }
    if (event.op==='class' || event.op==='upload') {
      const result = {id:'mock-'+items.length,name:event.name,type:event.op==='class'?'class':'file',course:event.course||'',size:40,pages:0}
      if(event.op==='upload'){
        result.size=atob(event.data).length
        result.original=event.data
        if(result.name.endsWith('.pdf')) result.pages=2
        window.lastUpload=event
      }
      items.push(result)
      reply({type:'library',requestId:event.requestId,result})
      return
    }
    if (event.op==='rename_chat') chats.find(c=>c.id===event.id).title=event.name
    if (event.op==='rename_class' || event.op==='delete_class') {
      const course=items.find(c=>c.id===event.id)
      const name=event.op==='delete_class'?'':event.name
      for (const chat of chats) if(chat.course===course.name) chat.course=name
      if(name)course.name=name
      else items.splice(items.indexOf(course),1)
    }
    if (event.op==='list_chats') {reply({type:'library',requestId:event.requestId,result:{chats}});return}
    if (event.type === 'library') reply({ type: 'library', requestId: event.requestId,
      result: event.op === 'account' ? { email:location.search==='?welcome'?'':'ada@example.test' } : { items } })
    if (event.type === 'start') { window.selected = event; reply({ type: 'started', mode: event.mode }); state('ready') }
    if (event.type === 'source') {
      watching = !!event.source && event.review
      state('ready')
    }
    if (event.type === 'paper_snapshot') window.snapshot = event
    if (event.type === 'question') {
      window.lastQuestion = event
      if (event.text === 'Wait for me') {
        state('reviewing')
        return
      }
      if (event.text === 'Retry this' && !window.failed) {
        window.failed = true
        reply({type:'error',message:'The connection closed.',retryable:true})
        return
      }
      const text = replies[asked++ % replies.length]
      state('reviewing')
      if (asked===1) setTimeout(()=>window.hootReceive({type:'drawing',text:'I’ll sketch that on the scratchpad.'}),500)
      setTimeout(() => {
        window.hootReceive({ type: 'pages', active: 'p1', pages: [{ id: 'p1', title: 'Secant to tangent', revisions: [[
          { id: 'g', format: 'svg', source: svg },
          { id: 'f', format: 'latex', source: 'f\'(1) = \\lim_{h \\to 0} \\frac{(1+h)^2 - 1}{h} = 2' }
        ]] }] })
        window.hootReceive({ type: 'reply', text, questionId:event.questionId })
        window.hootReceive({ type:'question_end', questionId:event.questionId })
        window.hootReceive({ type: 'state', status: 'ready', usage: .12, remaining: 800000, watching, problem: '' })
      }, 1500)
    }
  } } }
}
