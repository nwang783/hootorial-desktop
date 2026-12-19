// Run from desktop/web with node src/paper/check.mjs. Use in-memory fixtures only.
import assert from 'node:assert/strict'
import { resolve } from 'node:path'
import { chromium } from '@playwright/test'
import { svelte } from '@sveltejs/vite-plugin-svelte'
import { build } from 'vite'

const entry = resolve('src/paper/fixture.js')
const bundle = await build({
  configFile: false,
  logLevel: 'error',
  plugins: [svelte(), {
    name: 'fixture',
    resolveId(id) { if (id === entry) return id },
    load(id) {
      if (id === entry) return `
        import '../theme.css'
        import Paper from './Paper.svelte'
        import { Preview } from './preview.svelte'
        const preview = new Preview()
        preview.areaWidth = 560
        preview.areaHeight = 610
        preview.width = 320
        import { createClassComponent } from 'svelte/legacy'
        window.framesSeen = []
        window.fixture = createClassComponent({
          target: document.querySelector('main'), component: Paper, props: {
            preview, watching: false, paused: false, overlay: '',
            onSource: (id,camera) => {window.source = id; window.isCamera = camera},
            onSample: (source, image) => framesSeen.push({source, image}),
            onClear: () => fixture.$set({ overlay: '' }),
            onError: message => { throw new Error(message) }
          }
        })`
    }
  }],
  build: { write: false, lib: { entry, name: 'paperTest', formats: ['iife'] } }
})

const browser = await chromium.launch()
try {
  const page = await browser.newPage()
  const errors = []
  page.on('pageerror', error => errors.push(error.message))
  await page.setContent('<main style="display:flex;flex-direction:column;width:560px;height:610px"></main>')
  for (const file of bundle[0].output) {
    if (file.type === 'chunk') await page.addScriptTag({content: file.code})
    else if (file.fileName.endsWith('.css')) await page.addStyleTag({content: file.source})
  }
  await page.evaluate(() => {
    const canvas = document.createElement('canvas')
    canvas.width = 1800
    canvas.height = 900
    const ctx = canvas.getContext('2d')
    ctx.fillStyle = 'white'
    ctx.fillRect(0, 0, canvas.width, canvas.height)
    ctx.fillStyle = 'blue'
    ctx.fillRect(0, 0, 500, 400)
    window.png = canvas.toDataURL('image/png')
    window.streams = []
    window.fakeStream = () => {
      const stream = canvas.captureStream(12)
      streams.push(stream)
      ctx.fillRect(0, 0, 500, 400)
      return stream
    }
    window.requests = []
    window.cameras = ['Mac camera', 'iPhone Desk View']
    Object.defineProperty(navigator, 'mediaDevices', { value: {
      getUserMedia: async ({video}) => {
        const id = video.deviceId?.exact || 'a'
        requests.push(id)
        if (window.unavailable === id) throw new DOMException('Camera offline','NotReadableError')
        const stream = fakeStream()
        stream.getVideoTracks()[0].getSettings = () => ({deviceId:id})
        return stream
      },
      enumerateDevices: async () => cameras.map((label,i) => ({kind:'videoinput',
        label:window.hideLabels && !requests.length ? '' : label, deviceId:['a','b'][i]}))
    } })
    window.hootorialWindowShare = () => Promise.resolve(fakeStream())
  })
  page.setDefaultTimeout(5000)
  const click = name => page.getByRole('button', {name, exact: true}).click()
  const set = values => page.evaluate(values => fixture.$set(values), values)
  const count = () => page.evaluate(() => framesSeen.length)
  const photo = Buffer.from((await page.evaluate(() => png)).split(',')[1], 'base64')
  const startPhoto = () => page.locator('input[type=file]').setInputFiles({
    name: 'paper.png', mimeType: 'image/png', buffer: photo
  })

  await startPhoto()
  await page.waitForFunction(() => !!window.source)
  assert.equal(await count(), 0)
  assert.equal(await page.evaluate(()=>window.isCamera),false)
  const first = await page.evaluate(() => fixture.capture())
  assert.match(first.image, /^data:image\/jpeg;base64,/)
  const dimensions = image => page.evaluate(async url => {
    const img = new Image()
    img.src = url
    await img.decode()
    return [img.naturalWidth, img.naturalHeight]
  }, image)
  assert.deepEqual(await dimensions(first.image), [1536, 768])
  await set({overlay:'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 2 1"><path fill="red" d="M0 0h2v1H0Z"/></svg>'})
  assert.deepEqual(await page.evaluate(() => fixture.capture()), first)
  assert.deepEqual(await page.locator('.marks').boundingBox(), await page.locator('.media').boundingBox())
  await click('Clear marks')
  await click('Rotate clockwise')
  await click('Mirror image')
  const turned = await page.evaluate(() => fixture.capture())
  assert.notEqual(first.source, turned.source)
  assert.deepEqual(await dimensions(turned.image), [768, 1536])
  await set({watching:true})
  await page.waitForFunction(() => framesSeen.length === 1)
  await page.waitForTimeout(3150)
  assert.equal(await count(), 1)
  await startPhoto()
  await page.waitForFunction(() => framesSeen.length === 2)
  await click('Stop sharing')
  assert.deepEqual(await page.evaluate(() => fixture.capture()), {source:''})
  await click('Share work')
  await click('Start camera')
  await page.waitForFunction(() => framesSeen.length === 3)
  assert.equal(await page.evaluate(()=>window.isCamera),true)
  const camera = page.getByLabel('Camera', {exact:true})
  assert.deepEqual(await page.evaluate(()=>requests),['b'])
  assert.equal(await camera.inputValue(),'b')
  await camera.selectOption('a')
  await page.waitForFunction(() => framesSeen.length === 4)
  assert.equal(await camera.inputValue(),'a')
  await click('Collapse preview')
  await page.waitForFunction(() => framesSeen.length === 5)
  assert.ok(await page.evaluate(() => streams.at(-1).active && framesSeen.at(-1).source === source))
  await click('Expand preview')
  await set({watching:false})
  await page.waitForTimeout(3150)
  assert.equal(await count(), 5)
  assert.ok(await page.evaluate(async () => (await fixture.capture()).image))
  await set({paused:true})
  assert.ok(await page.evaluate(() => streams.every(stream => !stream.active)))
  await set({paused:false})
  await click('Share work')
  await click('Share window')
  await page.waitForFunction(() => !!window.source)
  assert.equal(await page.evaluate(()=>window.isCamera),false)
  const shared = await page.evaluate(()=>window.source)
  await click('Collapse preview')
  const capture = await page.evaluate(()=>fixture.capture())
  assert.equal(capture.source,shared)
  assert.deepEqual(await dimensions(capture.image), [1536,768])
  assert.equal(await page.getByLabel('Rotate clockwise').count(),0)
  await click('Stop sharing')
  assert.ok(await page.evaluate(() => streams.every(stream => !stream.active)))
  for (const [labels,hide,failed,expected] of [
    [['Webcam','DeskView Camera'],true,'',['a','b']],
    [['Webcam','Desk View'],false,'b',['b','a']],
    [['Webcam','Camera'],false,'',['a']]
  ]) {
    await page.evaluate(([names,hide,failed])=>{
      window.cameras=names
      window.hideLabels=hide
      window.unavailable=failed
      window.requests=[]
    },[labels,hide,failed])
    await click('Share work')
    await click('Start camera')
    await page.waitForFunction(() => !!window.source)
    assert.deepEqual(await page.evaluate(()=>requests),expected)
    assert.equal(await camera.inputValue(),expected.at(-1))
    assert.equal(await page.evaluate(()=>streams.filter(s=>s.active).length),1)
    await click('Stop sharing')
    assert.ok(await page.evaluate(()=>streams.every(s=>!s.active)))
  }
  await page.evaluate(() => {
    navigator.mediaDevices.getUserMedia = () => new Promise(resolve => window.resumeCamera = resolve)
  })
  await click('Share work')
  await click('Start camera')
  await click('Cancel')
  await page.evaluate(() => resumeCamera(fakeStream()))
  assert.ok(await page.evaluate(() => streams.every(stream => !stream.active)))
  await set({watching:true})
  await startPhoto()
  await page.waitForFunction(() => framesSeen.length === 6)
  await page.getByLabel('Collapse preview').waitFor()
  await set({paused:true})
  assert.deepEqual(await page.evaluate(() => fixture.capture()), {source:''})
  await page.waitForTimeout(3150)
  assert.equal(await count(), 6)
  assert.deepEqual(errors, [])
  console.log('Paper checks passed. Synthetic camera, window and photo only.')
} finally {
  await browser.close()
}
