// Run from hootorial-desktop/web after npm run build: node src/preview.check.mjs
// Serves dist with a fake native bridge and saves screenshots in ../build/desk-review.
import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { mkdirSync } from 'node:fs'
import { resolve } from 'node:path'
import { chromium } from '@playwright/test'

import {bridge} from '../checks/bridge.mjs'
import {checkHome} from '../checks/home.mjs'
import {checkSetup} from '../checks/setup.mjs'
import {checkLesson} from '../checks/lesson.mjs'
import {checkSharing} from '../checks/sharing.mjs'
import {checkAttachments} from '../checks/attachments.mjs'
import {checkActivities} from '../checks/activities.mjs'

const port = 4179
const url = `http://127.0.0.1:${port}/`
const out = resolve('../build/desk-review')
mkdirSync(out, { recursive: true })

const server = spawn('npx', ['vite', 'preview', '--host', '127.0.0.1', '--port', String(port), '--strictPort'], { stdio: 'ignore' })
const browser = await chromium.launch()
try {
  for (let i = 0; i < 50; i++) {
    if (await fetch(url).then(r => r.ok, () => false)) break
    await new Promise(r => setTimeout(r, 200))
  }
  for (const [width, height] of [[1250, 805], [980, 620]]) {
    const page = await browser.newPage({ viewport: { width, height } })
    const errors = []
    page.on('pageerror', error => errors.push(error.stack||error.message))
    await page.addInitScript(bridge)
    page.setDefaultTimeout(5000)
    const shot = name => page.screenshot({ path: `${out}/${width}-${name}.png` })
    const label = name => page.getByRole('button', { name, exact: true })
    const status = () => page.locator('aside [role=status]').innerText()

    // These checks share one browser session and run in lesson order.
    const context = {page, label, shot, status, url, out, width, height}
    await checkHome(context)
    await checkSetup(context)
    await checkLesson(context)
    await checkSharing(context)
    await checkAttachments(context)
    await checkActivities(context)
    assert.deepEqual(errors, [])
    await page.close()
  }
  console.log('Preview checks passed. Screenshots in ' + out)
} finally {
  await browser.close()
  server.kill()
}
