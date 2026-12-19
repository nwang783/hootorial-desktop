import assert from 'node:assert/strict'

export async function checkAttachments({page, label, shot}) {
  // File drop, screenshot paste and the same reader used on class pages.
  await page.reload()
  await label('New chat in Calculus I').click()
  await label('Start with ChatGPT').click()
  await page.locator('dialog').waitFor({state:'detached'})
  const input=page.getByLabel('Question')
  await input.fill('What does this diagram mean?')
  const drop=await page.evaluateHandle(()=>{
    const data=new DataTransfer()
    data.items.add(new File(['sample'],'Week 1.pdf',{type:'application/pdf'}))
    return data
  })
  const thread=page.getByRole('log')
  await thread.dispatchEvent('dragover',{dataTransfer:drop})
  await page.getByText('Drop files here').waitFor()
  await shot('drag-chat')
  await thread.dispatchEvent('drop',{dataTransfer:drop})
  await label('Preview Week 1.pdf').click()
  assert.equal(await page.evaluate(()=>window.lastUpload.course),'c1')
  await label('Next page').click()
  await page.locator('dialog img[alt="Week 1.pdf · Page 2"]').waitFor()
  await label('Close').click()
  await page.locator('dialog').waitFor({state:'detached'})
  await input.evaluate(async el=>{
    const canvas=document.createElement('canvas')
    canvas.width=450
    canvas.height=245
    const ctx=canvas.getContext('2d')
    ctx.fillStyle='#fffdf7'
    ctx.fillRect(0,0,450,245)
    ctx.strokeStyle='#a4b6a9'
    ctx.lineWidth=2
    ctx.beginPath()
    ctx.moveTo(30,195);ctx.lineTo(420,195);ctx.moveTo(70,220);ctx.lineTo(70,18);ctx.stroke()
    ctx.strokeStyle='#295e58';ctx.lineWidth=4;ctx.beginPath()
    ctx.moveTo(80,40);ctx.quadraticCurveTo(240,325,390,40);ctx.stroke()
    const data=new DataTransfer()
    data.items.add(new File([await new Promise(r=>canvas.toBlob(r))],'image.png',{type:'image/png'}))
    el.dispatchEvent(new ClipboardEvent('paste',{clipboardData:data,bubbles:true,cancelable:true}))
  })
  const picture=page.getByRole('button',{name:/^Preview Screenshot /})
  await picture.locator('img').evaluate(img=>img.decode())
  assert.equal(await input.inputValue(),'What does this diagram mean?')
  assert.equal(await page.evaluate(()=>window.attached.length),2)
  assert.equal(await page.evaluate(()=>!!window.lastQuestion),false)
  await page.mouse.move(0,0)
  await shot('chat-attachments')
  await picture.click()
  await page.locator('dialog img').evaluate(img=>img.decode())
  await label('Close').click()
  await page.locator('dialog').waitFor({state:'detached'})
  await input.press('Enter')
  await page.waitForFunction(()=>window.lastQuestion?.text==='What does this diagram mean?')
}
