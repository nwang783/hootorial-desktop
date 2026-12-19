// Voice setup, Kokoro playback, the stop control and pause in the real webview.
// Needs a --pipecat build. Plays two short sentences on the speakers.
const hexs=t=>Array.from(new TextEncoder().encode(t),b=>b.toString(16).padStart(2,'0')).join('')
const log=t=>{const f=document.body.appendChild(document.createElement('iframe'));f.style.display='none';f.src='hootframe://localhost/log/'+hexs(String(t))}
window.addEventListener('load', () => setTimeout(async () => {
  const button = text => [...document.querySelectorAll('button')].find(b => (b.textContent + (b.getAttribute('aria-label')||'')).includes(text))
  const wait = ms => new Promise(r => setTimeout(r, ms))
  const real = window.hootReceive; const t0 = {}
  window.hootReceive = e => { if (e.type.startsWith('voice.') && e.type !== 'voice.progress' && e.type !== 'voice.audio') log('event ' + e.type + ' ' + (e.text||'') + (e.installed!==undefined?' installed='+e.installed:'')); if (e.type==='voice.audio' && !t0.a) {t0.a=1; log('first audio after ' + Math.round(performance.now()-t0.s) + ' ms')} real(e) }
  // Register an isolated test identity in the disposable profile.
  const login = [...document.querySelectorAll('button')].find(b=>b.textContent.includes('Continue with email'))
  if (login) {
    login.click(); await wait(200)
    document.querySelector('form .switch').click()
    await wait(50)
    for(const [type,value] of [['email','test-'+Date.now()+'@example.test'],['password','a-test-password-1']]){
      const field=document.querySelector('form input[type='+type+']')
      field.value=value
      field.dispatchEvent(new Event('input',{bubbles:true}))
    }
    document.querySelector('form .primary').click()
    for (let i=0;i<60 && !document.querySelector('main .start');i++) await wait(150)
  }
  document.querySelector('button[aria-label="Voice"]').click(); await wait(800)
  log('dialog: ' + [...document.querySelectorAll('select')].map(s => s.value).join(','))
  for (let i = 0; i < 60 && !button('Load saved models'); i++) await wait(150)
  button('Load saved models').click()
  const ready = () => document.querySelector('dialog [aria-live] p.ready')
  for (let i = 0; i < 120 && !ready(); i++) await wait(500)
  log('voice: ' + (ready() ? 'READY' : 'NOT READY') + ' / ' + document.querySelector('dialog [aria-live] p')?.textContent)
  button('Done').click(); await wait(300)
  button('Start a session').click(); await wait(600); const tutor=document.querySelector('#service');tutor.value='local';tutor.dispatchEvent(new Event('change',{bubbles:true}));await wait(200); button('Open desk').click(); await wait(1500)
  button('Speaker').click(); await wait(500)
  log('speaker pressed=' + button('Speaker').getAttribute('aria-pressed'))
  t0.s = performance.now()
  window.hootReceive({type:'reply', text:'Good. What happens to the slope as h gets smaller?'})
  const status = () => document.querySelector('aside [role=status]')?.textContent.trim()
  for (let i = 0; i < 40 && status() !== 'Speaking'; i++) await wait(50)
  log('speaking shown after ' + Math.round(performance.now()-t0.s) + ' ms: ' + (status() === 'Speaking'))
  for (let i = 0; i < 200 && status() === 'Speaking'; i++) await wait(50)
  log('playback ended after ' + Math.round(performance.now()-t0.s) + ' ms')
  // Interruption: stop a long phrase from the stop control.
  t0.a = 0; t0.s = performance.now()
  window.hootReceive({type:'reply', text:'This is a much longer sentence, which gives the test enough time to press the stop control before playback ends on its own.'})
  for (let i = 0; i < 60 && !button('Stop playback'); i++) await wait(50)
  await wait(700); const s = performance.now(); button('Stop playback')?.click(); await wait(60)
  log('stop control: speaking after stop=' + (status() === 'Speaking') + ' in ' + Math.round(performance.now()-s) + ' ms')
  button('Pause').click(); await wait(400)
  log('paused text: ' + document.body.textContent.includes('Session paused') + ' status=' + status())
  log('DONE')
}, 800))
