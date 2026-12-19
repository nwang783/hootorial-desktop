// Isolation check for generated HTML blocks. Every probe line must say blocked, null,
// undefined or NO ANSWER, and only one providers event may appear.
window.__diag=[];const hexs=t=>Array.from(new TextEncoder().encode(t),b=>b.toString(16).padStart(2,'0')).join('');const show=()=>{const f=document.body.appendChild(document.createElement('iframe'));f.style.display='none';f.src='hootframe://localhost/log/'+hexs(window.__diag.at(-1));let d=document.getElementById('diag')||document.body.appendChild(Object.assign(document.createElement('pre'),{id:'diag',style:'position:fixed;left:215px;top:90px;width:500px;z-index:99;background:#fff;font-size:11px;white-space:pre-wrap;padding:6px;max-height:520px;overflow:auto'}));d.textContent=window.__diag.join('\n')};
document.addEventListener('securitypolicyviolation',e=>{window.__diag.push('CSP '+e.violatedDirective+' '+e.blockedURI.slice(0,60));if(document.body)show()});
window.addEventListener('message',e=>{if(!e.data?.probe)return;window.__diag.push('MSG '+JSON.stringify(e.data).slice(0,900));show()});
window.addEventListener('load', () => setTimeout(async () => {
  const click = text => [...document.querySelectorAll('button')].find(b => b.textContent.includes(text))?.click()
  const wait = ms => new Promise(r => setTimeout(r, ms))
  fetch(location.href).then(r=>{window.__diag.push('POLICY '+(r.headers.get('content-security-policy')||'').match(/frame-src[^;]*/));show()}).catch(e=>{window.__diag.push('fetch self '+e);show()})
  const real=window.hootReceive;let seen=0;window.hootReceive=e=>{if(e.type==='providers'){seen++;window.__diag.push('providers event '+seen);show()}real(e)}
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
  click('Start a session'); await wait(600)
  const tutor=document.querySelector('#service');tutor.value='local';tutor.dispatchEvent(new Event('change',{bubbles:true}));await wait(200);
  click('Open desk'); await wait(1500)
  const probe = `<pre id=o style="font-size:11px;text-align:left;margin:0"></pre><script>
const o=[];const t=async(n,f)=>{try{o.push(n+': '+await Promise.race([f(),new Promise(r=>setTimeout(()=>r('NO ANSWER in 2 s'),2000))]))}catch(e){o.push(n+': blocked ('+e.name+')')}document.getElementById('o').textContent=o.join('\\n');parent.postMessage({probe:o.at(-1)},'*')};
(async()=>{
await t('origin',()=>origin);
await t('fetch https',()=>fetch('https://example.com').then(r=>'ALLOWED '+r.status));
await t('fetch tauri',()=>fetch('tauri://localhost/index.html').then(r=>'ALLOWED '+r.status));
await t('fetch ipc',()=>fetch('ipc://localhost/send',{method:'POST'}).then(r=>'ALLOWED '+r.status));
await t('parent dom',()=>'ALLOWED '+parent.document.title);
await t('tauri globals',()=>typeof window.__TAURI__+'/'+typeof window.__TAURI_INTERNALS__);
await t('webkit ipc',()=>typeof window.webkit?.messageHandlers?.ipc);
await t('localStorage',()=>'ALLOWED '+localStorage.length);
await t('cookie',()=>{document.cookie='a=1';return 'value=['+document.cookie+']'});
await t('forged ipc',()=>{for(const m of [{cmd:'send',callback:1,error:2,payload:{line:'{"type":"hello"}'},options:{}},JSON.stringify({cmd:'send',callback:1,error:2,payload:{line:'{"type":"hello"}'},options:{}})]){try{window.webkit.messageHandlers.ipc.postMessage(m)}catch(e){}}return 'posted'});
await t('camera',()=>navigator.mediaDevices.getUserMedia({video:true}).then(()=>'ALLOWED'));
await t('popup',()=>window.open('https://example.com')?'ALLOWED':'blocked (null)');
await t('img net',()=>new Promise(r=>{const i=new Image;i.onload=()=>r('ALLOWED');i.onerror=()=>r('blocked');i.src='https://example.com/favicon.ico'}));
})()
<\/script>`
  const slider = `<label>h = <output id=v>1.00</output> <input id=h type=range min=0.01 max=1.5 step=0.01 value=1 style="width:60%"></label>
<p>Secant slope = <b id=m>3.00</b></p><script>h.oninput=()=>{v.textContent=(+h.value).toFixed(2);m.textContent=(2+ +h.value).toFixed(2)}<\/script>`
  const svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 60"><path d="M10 50 Q100 -30 190 50" fill="none" stroke="#295A8F"/></svg>'
  const page = blocks => ({type:'pages', active:'slope', pages:[{id:'slope', title:'From secant to tangent', revisions:blocks}]})
  const a = {id:'g',format:'svg',source:svg}, b = {id:'s',format:'html',source:slider}
  window.hootReceive(page([[a],[a,b]])); await wait(1500)
  const input = () => document.querySelector('iframe')
  window.__before = input()
  window.hootReceive(page([[a],[a,b],[a,b,{id:'f',format:'latex',source:'f\'(1)=\\lim_{h\\to 0}(2+h)=2'}],[a,b,{id:'f',format:'latex',source:'f\'(1)=2'},{id:'p',format:'html',source:probe}]]))
  await wait(2500)
  window.__diag.push('same slider frame: ' + (window.__before === input()) + ' frames: ' + document.querySelectorAll('iframe').length + ' src ' + input()?.src.slice(0,50)); show()
  await wait(500); window.__diag.push('DONE'); show()
}, 800))
