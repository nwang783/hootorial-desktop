import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'

export async function checkActivities({page, label, shot, url, out, width, height}) {
  // Chromium uses the same sandbox and template with a fixture transport in
  // place of the native hootframe: scheme. The Mac check covers that scheme.
  await page.route(url,route=>route.fulfill({contentType:'text/html',
    body:readFileSync('dist/index.html','utf8').replace("frame-src hootframe:", "frame-src 'self' hootframe:")}))
  await page.route(url+'fixture/**',route=>route.fulfill({contentType:'text/html',
    headers:{'Content-Security-Policy':"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; sandbox allow-scripts"},
    body:readFileSync('../src-tauri/src/artifact.html','utf8')+Buffer.from(route.request().url().split('/').pop(),'hex').toString()}))
  await page.reload()
  if(width===980)await page.emulateMedia({reducedMotion:'reduce'})
  await label('Calculus I').click()
  if(width===980){
    await label('New artifact').click()
    assert.equal(await page.getByRole('dialog').evaluate(el=>el.getAnimations().length),0)
    await label('Cancel').click()
    await page.locator('dialog').waitFor({state:'detached'})
  }
  await label('Start session with Reading a tangent line').click()
  await page.getByLabel('Question').waitFor()
  assert.equal(await page.evaluate(()=>window.selected.artifactId),'q')
  await page.evaluate(()=>{
    const attach=new MutationObserver(()=>{
      for(const el of document.querySelectorAll('.activity iframe[src^="hootframe:"]')){
        el.src='/fixture/'+el.getAttribute('src').split('/').pop()
      }
    })
    attach.observe(document.body,{childList:true,subtree:true})
    window.hootReceive({type:'artifact',item:{
      id:'q',title:'Reading a tangent line',kind:'quiz',listener:'submit',description:'Tangents',
      html:`<svg width="380" viewBox="0 0 360 182" fill="none" stroke-width="2">
      <path stroke="#8a9c96" d="M20 150H340M44 12V170"/><path d="M60 145Q210 150 310 13" stroke="#295e58" stroke-width="3"/>
      <path d="M90 171.26L320 49.82" stroke="#a67430" stroke-width="2"/><circle r="5" cx="197.5" cy="114.5" fill="#295e58"/></svg>
      <fieldset><legend>What is the sign of the slope at the marked point?</legend>
      <label><input type="radio" name="Slope" value="Positive">Positive</label>
      <label><input type="radio" name="Slope" value="Zero">Zero</label>
      <label><input type="radio" name="Slope" value="Negative">Negative</label></fieldset>
      <script>parent.postMessage({type:"question",text:"not a real submission"},"*")</script>`
    }})
  })
  const quiz=page.frameLocator('.activity iframe')
  await quiz.getByLabel('Positive').check()
  await label('Scratchpad').click()
  await label('Quiz').click()
  assert.ok(await quiz.getByLabel('Positive').isChecked())
  assert.ok(!await page.evaluate(()=>window.lastQuestion))
  await page.mouse.move(0,0)
  await page.waitForTimeout(250)
  const submit=await label('Submit').boundingBox()
  assert.ok(submit.y+submit.height<=height-12)
  await shot('quiz')
  await label('Submit').click()
  await page.waitForFunction(()=>window.lastQuestion?.submission)
  assert.deepEqual(await page.evaluate(()=>window.lastQuestion.submission),{id:'q',answers:[['Slope','Positive']]})
  await page.getByText("Secant to tangent",{exact:true}).waitFor()
  await label('End session').click()
  const endPrompt=page.getByRole('dialog',{name:'End this chat?'})
  await endPrompt.waitFor()
  await endPrompt.evaluate(el=>Promise.all(el.getAnimations().map(a=>a.finished)))
  const discard=await label('Don’t save').boundingBox()
  const cancel=await label('Cancel').boundingBox()
  const save=await label('Save and end').boundingBox()
  assert.ok(discard.x+discard.width<cancel.x && cancel.x+cancel.width<save.x)
  assert.equal(discard.y,save.y)
  await endPrompt.screenshot({path:out+'/'+width+'-end-chat.png'})
  await label('Cancel').click()
  await endPrompt.waitFor({state:'detached'})
  assert.ok(await quiz.getByLabel('Positive').isChecked())
  // Exercise stored dropdown quizzes and the current two-choice layout in the same sandbox.
  await page.evaluate(()=>{
    window.lastQuestion=undefined
    window.hootReceive({type:'artifact',item:{
      id:'mixed',title:'Practice with functions',kind:'quiz',listener:'submit',description:'Functions',
      html:`<fieldset><legend>1 · True or false</legend>
        <div class="binary" role="group" aria-labelledby="s1"><span id="s1">Every linear function has a constant slope.</span>
        <label><input type="radio" name="slope" value="true">True</label>
        <label><input type="radio" name="slope" value="false">False</label></div></fieldset>
        <fieldset><legend>2 · Check the graph</legend>
        <label>The curve rises.<select name="rise"><option value="">Choose</option><option>True</option><option>False</option></select></label>
        <label>The curve crosses the horizontal axis exactly once in the interval shown.<select name="cross"><option value="">Choose</option><option>True</option><option>False</option></select></label></fieldset>
        <fieldset><legend>3 · Explain</legend>
        <label>Explain your reasoning.<textarea name="reason" rows="3"></textarea></label>
        <label>Describe a second way to check your answer using a different point on the graph.<textarea name="other"></textarea></label></fieldset>`
    }})
  })
  await quiz.getByRole('radio',{name:'True'}).click()
  assert.ok(await quiz.getByRole('radio',{name:'True'}).isChecked())
  for(const size of [null,350]){
    if(size)await page.locator('.activity iframe').evaluate((el,n)=>el.style.width=n+'px',size)
    const alignment=await quiz.locator('main').evaluate(el=>{
      const selects=[...el.querySelectorAll('select')]
      const fields=[...el.querySelectorAll('textarea')]
      return {
        aligned:selects[0].offsetLeft===selects[1].offsetLeft,
        neutral:selects.every(s=>getComputedStyle(s.parentElement).backgroundColor==='rgba(0, 0, 0, 0)'),
        stacked:fields.every(f=>f.offsetWidth===f.parentElement.clientWidth &&
          f.getBoundingClientRect().top>f.parentElement.getBoundingClientRect().top+16),
        fits:el.scrollWidth<=el.clientWidth
      }
    })
    assert.deepEqual(alignment,{aligned:true,neutral:true,stacked:true,fits:true})
    if(!size)await shot('quiz-fields')
  }
  await quiz.locator('select').first().selectOption('True')
  await quiz.locator('textarea').first().fill('Constant rate')
  await label('Submit').click()
  await page.waitForFunction(()=>window.lastQuestion?.submission?.id==='mixed')
  assert.deepEqual(await page.evaluate(()=>window.lastQuestion.submission.answers),
    [['slope','true'],['rise','True'],['reason','Constant rate']])
}
