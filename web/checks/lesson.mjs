import assert from 'node:assert/strict'

export async function checkLesson({page, label, shot, status}) {
  // No system microphone or speakers. Verify the complete cold-start path.
  await page.evaluate(()=>{
    window.micStarts=0
    window.micStops=0
    Object.defineProperty(navigator,'mediaDevices',{configurable:true,value:{
      getUserMedia:async()=>{
        window.micStarts++
        const track={getSettings:()=>({echoCancellation:true}),stop:()=>window.micStops++}
        return {getAudioTracks:()=>[track],getTracks:()=>[track]}
      }
    }})
    window.AudioContext=class {
      constructor({sampleRate}={}){this.sampleRate=sampleRate}
      state='running'
      resume(){}
      close(){}
      createMediaStreamSource(){return {connect:node=>node}}
      createScriptProcessor(){return {connect(){},disconnect(){}}}
    }
  })
  const microphone=label('Microphone')
  await microphone.click()
  await page.getByText('Starting microphone',{exact:true}).waitFor()
  assert.equal(await page.locator('dialog').count(),0)
  assert.equal(await page.evaluate(()=>window.micStarts),0)
  await shot('mic-starting')
  await page.evaluate(()=>window.finishLoad())
  await page.locator('[aria-label="Microphone"][aria-pressed="true"]').waitFor()
  assert.equal(await label('Speaker').getAttribute('aria-pressed'),'false')
  await page.getByLabel('Question').fill('Keep my typed draft')
  await page.evaluate(()=>{
    window.hootReceive({type:'voice.speech',id:window.micId})
    window.hootReceive({type:'voice.partial',id:window.micId,text:'How do I find'})
  })
  const draft=page.locator('[aria-label="Live transcript"]')
  await draft.waitFor()
  const partial=text=>page.evaluate(text=>window.hootReceive({type:'voice.partial',id:window.micId,text}),text)
  await partial('How can I find the slope of the tangent line')
  assert.equal(await draft.innerText(),'How can I find the slope of the tangent line')
  assert.equal(await page.getByLabel('Question').inputValue(),'Keep my typed draft')
  assert.equal(await page.locator('[role=log] .you').count(),0)
  await shot('live-transcript')
  await label('Hide conversation').click()
  await page.locator('.compact [aria-label="Live transcript"]').waitFor()
  await partial('More words in a longer question. '.repeat(12)+'At the end')
  await page.waitForFunction(()=> {
    const el=document.querySelector('.compact .draft')
    return el && el.scrollTop>0 && el.scrollTop+el.clientHeight>=el.scrollHeight-1
  })
  await label('Show conversation').click()
  assert.equal(await page.evaluate(()=>!!window.lastQuestion),false)
  await microphone.click()
  await draft.waitFor({state:'detached'})
  await microphone.click()
  await page.locator('[aria-label="Microphone"][aria-pressed="true"]').waitFor()
  await microphone.click()
  assert.deepEqual(await page.evaluate(()=>[window.voiceLoads,window.micStarts,window.micStops]),[1,2,2])
  await page.evaluate(()=>delete navigator.mediaDevices)
  await page.getByLabel('Question').fill('How do I find the slope of the tangent at x = 1?')
  await page.keyboard.press('Enter')
  await page.waitForTimeout(250)
  assert.equal(await status(), 'Thinking')
  const lastMessage = await page.locator('[role=log] .you').last().boundingBox()
  const thinking = await page.locator('[role=log] [role=status]').boundingBox()
  const gap = thinking.y - lastMessage.y - lastMessage.height
  assert.ok(gap >= 0 && gap <= 20)
  await shot('6-desk-thinking')
  await page.getByText('I’ll sketch that on the scratchpad.').waitFor()
  await shot('6-drawing')
  await page.getByText('Good start.').waitFor()
  assert.equal(await status(), '')
  await page.getByLabel('Question').fill('It gets closer to 2?')
  await page.keyboard.press('Enter')
  await page.getByText('Yes. The limit').waitFor()
  await page.waitForTimeout(400)
  await shot('7-desk-reply')
  const canvas=page.getByRole('region',{name:'Scratchpad canvas'})
  const region=await canvas.boundingBox()
  const offset = () => canvas.evaluate(el=>[el.scrollLeft,el.scrollTop])
  assert.equal(await page.locator('[role=log] img').count(),0)
  const initial = await offset()
  const svg=page.locator('article img')
  const original=(await svg.boundingBox()).width
  await canvas.dispatchEvent('wheel',{ctrlKey:true,deltaY:-30,clientX:260,clientY:220})
  await page.waitForTimeout(100)
  assert.ok((await svg.boundingBox()).width>original*1.25)
  assert.equal(await label('Reset view').innerText(),'135%')
  await canvas.dispatchEvent('wheel',{ctrlKey:true,deltaY:30,clientX:260,clientY:220})
  await page.waitForTimeout(100)
  assert.equal(await label('Reset view').innerText(),'100%')
  await label('Reset view').click()
  await page.mouse.move(region.x+region.width/2,region.y+region.height/2)
  await page.mouse.down()
  await page.mouse.move(region.x+region.width/2-50,region.y+region.height/2-60,{steps:4})
  await page.mouse.up()
  const moved=await offset()
  assert.ok(moved[0]>initial[0]+40 && moved[1]>initial[1]+50)
  await label('Reset view').click()
  assert.deepEqual(await offset(),initial)
  const question = page.getByLabel('Question')
  await question.fill('Draft')
  await label('Hide conversation').click()
  assert.ok(await question.isHidden())
  await label('Show conversation').click()
  assert.equal(await question.inputValue(), 'Draft')
  await page.keyboard.press('Meta+b')
  await page.keyboard.press('Meta+n')
  assert.equal(await page.locator('nav[aria-label="Classes and chats"],dialog').count(),0)
  assert.equal(await label('Show classes').count(),0)
  assert.equal(await question.inputValue(),'Draft')
  for (const name of ['Conversation width']) {
    const grip = page.getByRole('slider', { name })
    const before = await grip.getAttribute('aria-valuenow')
    const box = await grip.boundingBox()
    const x = box.x + box.width/2, y = box.y + box.height/2
    await page.mouse.move(x, y)
    await page.mouse.down()
    await page.mouse.move(x-40, y-50, {steps:6})
    await page.mouse.up()
    assert.notEqual(await grip.getAttribute('aria-valuenow'),before)
    await grip.press('Enter')
    assert.equal(await grip.getAttribute('aria-valuenow'),before)
  }
}
