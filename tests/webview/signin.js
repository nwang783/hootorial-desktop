// Disposable profile. Requires the local class emulators.
const hexs=t=>Array.from(new TextEncoder().encode(t),b=>b.toString(16).padStart(2,'0')).join('')
const log=t=>{const f=document.body.appendChild(document.createElement('iframe'));f.style.display='none';f.src='hootframe://localhost/log/'+hexs(String(t))}
window.addEventListener('load', () => setTimeout(async () => {
  const buttons = () => [...document.querySelectorAll('button')].map(b => b.textContent.trim()).filter(Boolean)
  const button = text => [...document.querySelectorAll('button')].find(b => b.textContent.includes(text))
  const wait = ms => new Promise(r => setTimeout(r, ms))
  const type = (el, value) => { el.value = value; el.dispatchEvent(new Event('input', {bubbles:true})) }
  const real = window.hootReceive
  window.hootReceive = e => { if (e.type === 'providers') log('providers decisions=' + e.decisions + ' hosted=' + e.hosted + ' plan=' + e.plan + ' connected=' + e.connected); real(e) }
  log('signed out: account controls=' + !!document.querySelector('nav button') + ' buttons=' + buttons().join('|'))
  button('Continue with email').click(); await wait(500)
  button('Create account').click(); await wait(200)
  type(document.querySelector('input[type=email]'), 'webview-' + Date.now() + '@example.test')
  type(document.querySelector('input[type=password]'), 'a-test-password-1')
  button('Create account').click()
  for (let i = 0; i < 40 && !document.querySelector('nav button'); i++) await wait(250)
  await wait(500)
  log('signed in: account controls=' + !!document.querySelector('nav button') + ' heading=' + document.querySelector('h1')?.textContent + ' buttons=' + buttons().join('|'))
  button('Start a session').click(); await wait(800)
  log('setup: ' + [...document.querySelectorAll('select')].map(s => [...s.options].map(o => o.textContent.trim()).join('/')).join(' ; '))
  log('setup checkboxes outside files=' + document.querySelectorAll('dialog input[type=checkbox]:not(fieldset input)').length + ' start=' + [...document.querySelectorAll('dialog footer button')].map(b => b.textContent.trim()).join('|'))
  log('DONE')
}, 800))
