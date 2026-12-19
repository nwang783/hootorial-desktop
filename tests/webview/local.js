// Run in the real Tauri debug app with a disposable home and synthetic Firebase data.
window.addEventListener('load', async () => {
  const send = message => {
    const f = document.body.appendChild(document.createElement('iframe'))
    f.hidden = true
    f.src = 'hootframe://localhost/log/' + Array.from(new TextEncoder().encode(message),
      b => b.toString(16).padStart(2,'0')).join('')
  }
  const wait = ms => new Promise(resolve => setTimeout(resolve, ms))
  const button = text => [...document.querySelectorAll('button')].find(b => b.textContent.trim() === text || b.getAttribute('aria-label') === text)
  const until = async (name, test) => {
    for (let i=0; i<100; i++) {
      if (test()) { send('STEP ' + name); return }
      if(i===15) send('STEP waiting for '+name+' ('+document.visibilityState+', '+(document.hasFocus()?'focused':'inactive')+
        ', dialog '+(document.querySelector('dialog')?.classList.contains('leaving')?'closing':!!document.querySelector('dialog'))+
        ', animations '+document.getAnimations().length+')')
      await wait(100)
    }
    throw Error(name)
  }
  try {
    if (window.__HOOT_PAD__) {
      await until('floating formula',()=>document.querySelector('.katex') && !document.querySelector('aside'))
      await until('floating page updated',()=>document.querySelector('header h1')?.textContent==='Second example')
      await wait(800)
      button('Collapse scratchpad').click()
      await until('floating bar',()=>innerHeight<60 && button('Expand scratchpad'))
      button('Expand scratchpad').click()
      await until('floating expanded',()=>innerHeight>280)
      button('Enlarge scratchpad').click()
      await until('floating enlarged',()=>innerWidth>600 && innerHeight>450)
      button('Restore size').click()
      await until('floating restored',()=>innerWidth===416 && innerHeight>280)
      button('Close floating scratchpad').click()
      return
    }
    await until('demo profile', () => document.querySelector('main .demo') && button('Continue with email'))
    if(document.querySelector('main header') || button('Google test account'))throw Error('old login controls')
    button('Continue with email').click()
    await until('email sign-in',()=>button('Create account'))
    button('Create account').click()
    await until('registration',()=>document.querySelector('form .primary')?.textContent.includes('Create account'))
    for(const [type,value] of [['email','test-'+Date.now()+'@example.test'],['password','a-test-password-1']]){
      const field=document.querySelector('form input[type='+type+']')
      field.value=value
      field.dispatchEvent(new Event('input',{bubbles:true}))
    }
    document.querySelector('form .primary').click()
    await until('signed in',()=>!document.querySelector('dialog'))
    await until('dashboard', () => button('Session options'))
    button('New class').click()
    const field=()=>document.querySelector('input[aria-label="Class name"]')
    await until('class input',()=>field() && document.activeElement===field() && button('Create class').disabled)
    if(!field().closest('dialog[open]') || !button('Upload files'))throw Error('class dialog')
    const upload=document.querySelector('input[aria-label="Choose class files"]')
    if(!['.pptx','.docx'].every(ext=>upload.accept.split(',').includes(ext)))throw Error('Office uploads unavailable')
    const files=new DataTransfer()
    // A 144-slide, entirely synthetic PDF with a distinct label on each page.
    const pages=144
    const objects=['<< /Type /Catalog /Pages 2 0 R >>',
      '<< /Type /Pages /Count '+pages+' /Kids ['+Array.from({length:pages},(_,i)=>(4+i*2)+' 0 R').join(' ')+'] >>',
      '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>']
    for(let i=0;i<pages;i++){
      const stream='BT /F1 24 Tf 60 380 Td (Page '+(i+1)+') Tj ET'
      objects.push('<< /Type /Page /Parent 2 0 R /MediaBox [0 0 960 540] /Resources << /Font << /F1 3 0 R >> >> /Contents '+(5+i*2)+' 0 R >>',
        '<< /Length '+stream.length+' >>\nstream\n'+stream+'\nendstream')
    }
    let pdf='%PDF-1.4\n', xref='0000000000 65535 f \n'
    objects.forEach((o,i)=>{
      xref+=String(pdf.length).padStart(10,'0')+' 00000 n \n'
      pdf+=(i+1)+' 0 obj\n'+o+'\nendobj\n'
    })
    const offset=pdf.length
    pdf+='xref\n0 '+(objects.length+1)+'\n'+xref+'trailer\n<< /Size '+(objects.length+1)+' /Root 1 0 R >>\nstartxref\n'+offset+'\n%%EOF'
    files.items.add(new File([pdf],'lecture.pdf',{type:'application/pdf'}))
    files.items.add(new File(['Test material'], 'algebra.txt', {type:'text/plain'}))
    files.items.add(new File(['Second file'], 'practice.md', {type:'text/markdown'}))
    upload.files=files.files
    upload.dispatchEvent(new Event('change',{bubbles:true}))
    await until('staged files',()=>button('Remove practice.md') && button('Remove algebra.txt'))
    field().value='Algebra'
    field().dispatchEvent(new Event('input',{bubbles:true}))
    await until('valid name',()=>!button('Create class').disabled)
    button('Create class').click()
    await until('new class saved',()=>button('New chat in Algebra'))
    await until('class materials',()=>document.querySelector('[aria-label="Class materials"]')?.textContent.includes('lecture.pdf'))
    const lectureRow=[...document.querySelectorAll('[aria-label="Class materials"] .entry')].find(el=>el.textContent.includes('lecture.pdf'))
    lectureRow.click()
    const displayed=n=>document.querySelector('dialog img[alt="lecture.pdf · Page '+n+'"]')
    await until('first PDF page',()=>displayed(1))
    // WebKit can defer starting the opening transition while the app is covered.
    await wait(260)
    await document.fonts.ready
    if (!document.hidden) {
      await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))
      await Promise.all(document.querySelector('dialog').getAnimations().map(a=>a.finished))
    }
    const frameBounds=()=>[document.querySelector('dialog'),button('Next page')].map(el=>{
      const r=el.getBoundingClientRect()
      return [r.x,r.y,r.width,r.height]
    }).flat().join()
    const before=frameBounds()
    for(let n=2;n<=11;n++){
      button('Next page').click()
      await until('PDF page '+n,()=>displayed(n))
      if(frameBounds()!==before)throw Error('PDF dialog moved '+before+' to '+frameBounds())
    }
    button('Close').click()
    await until('reader closed',()=>!document.querySelector('dialog'))
    button('Add topic').click()
    await until('topic editor',()=>document.querySelector('input[aria-label=Topic]'))
    const topic=document.querySelector('input[aria-label=Topic]')
    topic.value='Multiplication'
    topic.dispatchEvent(new Event('input',{bubbles:true}))
    await wait(50)
    button('Add').click()
    await until('topic saved',()=>button('Edit topic Multiplication'))
    button('Dashboard').click()
    button('New chat in Algebra').click()
    await until('demo setup', () => document.querySelector('dialog footer button:enabled'))
    await until('optional attachments',()=>button('Attach files'))
    const selector=document.querySelector('#course')
    selector.focus()
    selector.dispatchEvent(new KeyboardEvent('keydown',{bubbles:true,cancelable:true,key:'Enter'}))
    await until('class selector',()=>document.querySelector('.select-menu [aria-selected="true"]'))
    document.activeElement.dispatchEvent(new KeyboardEvent('keydown',{bubbles:true,cancelable:true,key:'Escape'}))
    if(document.querySelector('.select-menu'))throw Error('menu did not close')
    await until('attachments available',()=>button('Attach files')?.matches(':enabled'))
    button('Attach files').click()
    await wait(150)
    send('STEP attachment count '+ document.querySelectorAll('dialog input[type=checkbox]').length+' '+document.querySelector('#course')?.value+' open '+button('Attach files')?.getAttribute('aria-expanded'))
    await until('saved files',()=>document.querySelectorAll('dialog input[type=checkbox]').length===3)
    if(document.querySelector('dialog input:checked'))throw Error('implicit file selection')
    const lecture=()=>document.querySelector('input[aria-label="lecture.pdf"]')
    if(!lecture() || lecture().disabled)throw Error('PDF disabled')
    lecture().click()
    await until('all 144 pages selected',()=>lecture().checked && document.querySelector('dialog footer button:enabled') && document.querySelector('dialog [role=status]')?.textContent.includes('1 selected'))
    button('Page range for lecture.pdf').click()
    await until('page picker',()=>button('Use 144 pages'))
    const range=document.querySelector('input[aria-label=Pages]')
    range.value='34-62'
    range.dispatchEvent(new Event('input',{bubbles:true}))
    await until('29 pages',()=>button('Use 29 pages'))
    button('Use 29 pages').click()
    await until('excerpt selected',()=>button('34–62') && lecture().checked && document.querySelector('dialog footer button:enabled'))
    if (document.querySelector('.choice input') || button('Configure')) throw Error('unsafe defaults')
    document.querySelector('dialog footer button').click()
    const input = () => document.querySelector('textarea[aria-label="Question"]')
    await until('desk', () => input() && button('Share work') && !document.querySelector('[role=switch]'))
    input().value = 'A hint?'
    input().dispatchEvent(new Event('input', {bubbles:true}))
    await wait(50)
    document.querySelector('button[aria-label="Send"]').click()
    await until('drawing cue',()=>document.querySelector('[role=status]')?.textContent.includes('Drawing'))
    await until('reply and math', () => document.querySelector('.katex') && document.querySelector('[role=log]').textContent.includes('multiply'))
    if(window.measureHoot) {
      await window.measureHoot()
      send('STEP speech loaded')
      await wait(1200)
    }
    // Exercise the second native window without accessing the system picker or display.
    const originalShare=window.hootorialWindowShare
    const fake=document.createElement('canvas')
    fake.width=480
    fake.height=320
    const paint=()=>fake.getContext('2d').fillRect(0,0,400,300)
    const refresh=setInterval(paint,100)
    window.hootorialWindowShare=async()=>fake.captureStream(10)
    let opened=0
    const showExample=(id,title)=>window.hootReceive({type:'pages',active:id,pages:[{
      id,title,revisions:[[{id:'example',format:'latex',source:'x + 5 = 12'}]]
    }]})
    window.hootReceive({type:'pages',active:'',pages:[]})
    window.addEventListener('hoot-pad-ready',()=>opened++)
    button('Share work').click()
    await until('share for floating pad',()=>button('Share window'))
    button('Share window').click()
    await until('sharing before drawing',()=>button('Show floating scratchpad'))
    if(opened) throw Error('pad appeared before any work')
    showExample('one','First example')
    await until('floating pad opened',()=>opened===1)
    await wait(400)
    showExample('two','Second example')
    await until('floating pad dismissed',()=>button('Show floating scratchpad'))
    if (!button('Stop sharing')) throw Error('closing pad ended sharing')
    button('Show floating scratchpad').click()
    await until('floating pad reopened',()=>opened===2)
    await until('second dismissal',()=>button('Show floating scratchpad'))
    button('Stop sharing').click()
    clearInterval(refresh)
    window.hootorialWindowShare=originalShare
    await until('sharing ended',()=>button('Share work')&&!button('Show floating scratchpad'))
    // A tall interactive block grows after load and sends a wheel event to its host.
    const source = `<input type="range" value="40"><div id="plot" style="height:140px"></div>
      <script>
        addEventListener('message',e=>{
          if (e.data==='grow') document.querySelector('#plot').style.height='900px'
          if (e.data==='scroll') dispatchEvent(new WheelEvent('wheel',{deltaY:185,cancelable:true}))
        })
      </script>`
    window.hootReceive({type:'pages',active:'tall',pages:[{id:'tall',title:'Slope',
      revisions:[[{id:'slider',format:'html',source}]]}]})
    const view=document.querySelector('[aria-label="Scratchpad canvas"]')
    await until('first layout',()=>view.querySelector('iframe')?.clientHeight>=140)
    view.querySelector('iframe').contentWindow.postMessage('grow','*')
    await until('dynamic height',()=>view.querySelector('iframe')?.clientHeight>=900)
    view.querySelector('iframe').contentWindow.postMessage('scroll','*')
    await until('wheel inside frame',()=>view.scrollTop>280)
    const gesture=(type,scale)=>view.dispatchEvent(Object.assign(new Event(type,{cancelable:true,bubbles:true}),{scale,clientX:220,clientY:190}))
    gesture('gesturestart',1)
    gesture('gesturechange',1.25)
    gesture('gestureend',1.25)
    await until('pinch',()=>button('Reset view').textContent.trim()==='125%')
    gesture('gesturestart',1)
    gesture('gesturechange',.8)
    gesture('gestureend',.8)
    await until('pinch out',()=>button('Reset view').textContent.trim()==='100%')
    button('Reset view').click()
    const frame=view.querySelector('iframe')
    button('Pan scratchpad').click()
    await until('pan mode',()=>getComputedStyle(frame).pointerEvents==='none')
    button('Pan scratchpad').click()
    button('Reset view').click()
    await until('reset view',()=>Math.abs(view.scrollTop-160)<2 && view.querySelector('iframe')===frame)
    view.scrollTop=view.scrollHeight
    if(frame.getBoundingClientRect().bottom>view.getBoundingClientRect().bottom+1) throw Error('clipped graph')
    // Real WebKit File objects through the regular chat and Firebase paths.
    const drop = new DataTransfer()
    drop.items.add(new File(['Substitute and simplify.'],'Steps.txt',{type:'text/plain'}))
    const screen = document.createElement('canvas')
    screen.width=120
    screen.height=70
    screen.getContext('2d').fillRect(12,12,65,40)
    drop.items.add(new File([await new Promise(r=>screen.toBlob(r))],'Work.png',{type:'image/png'}))
    const chat = document.querySelector('aside[aria-label=Conversation]')
    function transfer(name,data) {
      const event = new Event(name,{bubbles:true,cancelable:true})
      Object.defineProperty(event,'dataTransfer',{value:data})
      chat.dispatchEvent(event)
      if(!event.defaultPrevented)throw Error('file drop was not handled')
    }
    transfer('dragover',drop)
    transfer('drop',drop)
    await until('chat attachments',()=>button('Preview Steps.txt') && button('Preview Work.png')?.querySelector('img')?.naturalWidth)
    if(!button('Materials').textContent.includes('3'))throw Error('files not attached')
    button('Preview Steps.txt').click()
    await until('chat text preview',()=>document.querySelector('dialog pre')?.textContent==='Substitute and simplify.')
    button('Close').click()
    await until('chat text closed',()=>!document.querySelector('dialog'))
    button('Materials').click()
    await until('materials', () => document.querySelector('dialog fieldset'))
    button('Cancel').click()
    await until('materials closed',()=>!document.querySelector('dialog'))
    button('Share work').click()
    await until('share choices', () => button('Start camera') && button('Share window') && button('Share image or PDF'))
    button('Share work').click()
    for (const key of ['b','n']) window.dispatchEvent(new KeyboardEvent('keydown',{key,metaKey:true}))
    await wait(100)
    if (button('Show classes') || document.querySelector('nav[aria-label="Classes and chats"],dialog')) throw Error('navigation during chat')
    button('Hide conversation').click()
    await until('hide', () => button('Show conversation'))
    button('Show conversation').click()
    await until('controls',()=>button('Pause'))
    button('Pause').click()
    await until('pause', () => input().disabled && button('Materials').disabled)
    button('Resume').click()
    await until('resume', () => !input().disabled)
    await until('end action',()=>button('End session'))
    button('End session').click()
    await until('end prompt', () => document.querySelector('dialog .primary'))
    document.querySelector('dialog .primary').click()
    await until('end', () => button('Start demo'))
    await until('saved chat',()=>button('Resume A hint?') && button('Hide classes'))
    async function rename(kind,name,next) {
      await until('menu trigger',()=>!document.querySelector('dialog') && button(kind+' actions for '+name))
      button(kind+' actions for '+name).click()
      await until('menu',()=>document.querySelector('[popover]:popover-open button'))
      document.querySelector('[popover]:popover-open button').click()
      await until('rename dialog',()=>document.querySelector('dialog input'))
      const input=document.querySelector('dialog input')
      input.value=next
      input.dispatchEvent(new Event('input',{bubbles:true}))
      await until('name entered',()=>document.querySelector('dialog .primary:enabled'))
      document.querySelector('dialog .primary').click()
      await until('name saved',()=>button(kind+' actions for '+next))
    }
    await rename('class','Algebra','Algebra I')
    await rename('chat','A hint?','Distribution')
    await until('rename complete',()=>!document.querySelector('dialog'))
    button('Resume Distribution').click()
    await until('resumed chat',()=>input() && document.querySelector('[role=log]').textContent.includes('multiply') && document.querySelector('article iframe') && !button('Hide classes'))
    await until('resumed attachments',()=>button('Preview Steps.txt') && button('Preview Work.png'))
    button('Preview Work.png').click()
    await until('saved image preview',()=>document.querySelector('dialog img')?.naturalWidth)
    button('Close').click()
    await until('saved image closed',()=>!document.querySelector('dialog'))
    const canvas=document.createElement('canvas')
    canvas.width=480
    canvas.height=320
    const ctx=canvas.getContext('2d')
    ctx.fillStyle='white'
    ctx.fillRect(0,0,480,320)
    ctx.fillStyle='black'
    ctx.font='36px Georgia'
    ctx.fillText('3x + 6 = 21',40,78)
    const shared=new DataTransfer()
    shared.items.add(new File([await new Promise(resolve=>canvas.toBlob(resolve))],'paper.png',{type:'image/png'}))
    const picker=document.querySelector('input[aria-label="Choose a paper photo"]')
    picker.files=shared.files
    picker.dispatchEvent(new Event('change',{bubbles:true}))
    await until('paper ready',()=>button('Stop sharing'))
    button('Collapse preview').click()
    await until('compact preview',()=>button('Expand preview') && document.querySelector('.floating').clientHeight===36)
    input().value='Look again'
    input().dispatchEvent(new Event('input',{bubbles:true}))
    await wait(50)
    button('Send').click()
    await until('on-demand capture',()=>document.querySelector('[role=log]').textContent.includes('I can see the shared paper.'))
    button('Expand preview').click()
    await until('restored preview',()=>button('Collapse preview') && document.querySelector('.floating').clientHeight>36)
    button('Stop sharing').click()
    button('End session').click()
    await until('save again',()=>document.querySelector('dialog .primary'))
    document.querySelector('dialog .primary').click()
    await until('renamed chat persisted',()=>!document.querySelector('dialog') && button('Resume Distribution') && button('class actions for Algebra I'))
    await until('dashboard restored',()=>!document.querySelector('dialog'))
    button('Algebra I').click()
    await until('artifact library',()=>button('New artifact'))
    button('New artifact').click()
    await until('new activity',()=>document.querySelector('dialog form input'))
    const subject=document.querySelector('dialog form input')
    subject.value='Area of a rectangle'
    subject.dispatchEvent(new Event('input',{bubbles:true}))
    await until('create enabled',()=>button('Create with Hoot')?.matches(':enabled'))
    // Only the fixture gets a checked radio. No access to the sandbox DOM.
    const originalReceive=window.hootReceive
    window.hootReceive=event=>{
      if(event.type==='artifact')event.item.html=event.item.html.replace('value="12"', 'value="12" checked')
      originalReceive(event)
    }
    button('Create with Hoot').click()
    await until('quiz loaded',()=>button('Submit') && document.querySelector('.activity iframe')?.clientHeight>200)
    if(document.querySelector('[role=log]').textContent.includes('Correct.'))throw Error('unsolicited feedback')
    button('Scratchpad').click()
    await wait(50)
    button('Quiz').click()
    await wait(150)
    button('Submit').click()
    await until('quiz feedback',()=>document.querySelector('[role=log]').textContent.includes('Correct. What happens'))
    window.hootReceive=originalReceive
    button('End session').click()
    await until('end exercise',()=>document.querySelector('dialog .primary'))
    document.querySelector('dialog .primary').click()
    await until('persistent quiz',()=>!document.querySelector('dialog') && button('Start session with Area of a rectangle'))
    button('Start session with Area of a rectangle').click()
    await until('fresh attempt',()=>button('Submit') && document.querySelector('.activity iframe')?.clientHeight>200)
    button('Submit').click()
    await until('blank form stays local',()=>document.body.textContent.includes('Enter an answer first.'))
    button('End session').click()
    await until('end blank exercise',()=>document.querySelector('dialog .primary'))
    document.querySelector('dialog .primary').click()
    await until('open quiz preview',()=>!document.querySelector('dialog') && document.querySelector('section[aria-label=Artifacts] .title'))
    document.querySelector('section[aria-label=Artifacts] .title').click()
    await until('preview quiz',()=>document.querySelector('dialog .danger') && button('Start session'))
    document.querySelector('dialog .danger').click()
    await until('delete quiz',()=>document.querySelector('dialog .primary.danger'))
    document.querySelector('dialog .primary.danger').click()
    await until('removed quiz',()=>!document.querySelector('dialog')&&!button('Start session with Area of a rectangle'))
    button('Dashboard').click()
    await until('home again',()=>button('Start demo'))
    button('class actions for Algebra I').click()
    await until('delete menu',()=>document.querySelector('[popover]:popover-open .trash'))
    document.querySelector('[popover]:popover-open .trash').click()
    await until('confirm class deletion',()=>document.querySelector('dialog .primary'))
    document.querySelector('dialog .primary').click()
    await until('class removed',()=>!button('Algebra I') && document.querySelector('.other')?.textContent.includes('Distribution'))
    send('DONE local demo')
  } catch (error) { send('FAIL ' + error.message) }
})
