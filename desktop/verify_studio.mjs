// Run against a fresh test profile started by check-studio.ps1, never the user's WebView.
import { verifyPractice } from './verify_practice.mjs'
import { chromium } from '../frontend/node_modules/playwright-core/index.mjs'
import assert from 'node:assert/strict'
import { setTimeout as pause } from 'node:timers/promises'
import { randomUUID } from 'node:crypto'

const port = Number(process.argv[2])
const host = 'http://127.0.0.1:' + port
const artifacts = 'output/playwright/desktop/'
const start = Date.now()
let browser
try {
  for (;;) {
    if (Date.now() - start > 180000) throw new Error('WebView2 did not load the desktop page')
    const tabs = await fetch(host + '/json/list').then(r => r.json()).catch(() => [])
    if (tabs.some(t => t.title.startsWith('理析学情') && t.url.startsWith('http://127.0.0.1:'))) break
    await pause(300)
  }
  browser = await chromium.connectOverCDP(host, { noDefaults: true })
  const page = browser.contexts()[0].pages()[0]
  page.setDefaultTimeout(12000)
  const issues = []
  page.on('pageerror', e => issues.push(e.message))
  page.on('response', r => { if (r.status() >= 400) issues.push([r.status(), new URL(r.url()).pathname]) })
  const button = name => page.getByRole('button', { name, exact: typeof name === 'string' }).first()
  const nav = name => page.locator('aside nav').getByRole('button', { name, exact: true }).click()
  const header = name => page.locator('header').getByRole('button', { name, exact: true }).click()
  const title = name => page.locator('header').getByRole('heading', { name, exact: true }).waitFor()
  const shot = async name => {
    await pause(380)
    await page.screenshot({ path: artifacts + name + '.png' })
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1))
  }
  const studio = async () => {
    await title('智能出卷')
    await page.getByRole('region', { name: '智能出卷工作台' }).waitFor()
    assert.equal(await page.locator('aside [aria-current=page]').innerText(), '智能出卷')
  }
  const generate = async draft => {
    const create = button(draft ? /^生成试卷（/ : /^生成并派发（/)
    const url = draft ? '/api/v1/paper-drafts' : '/api/v1/papers'
    const response = page.waitForResponse(r => new URL(r.url()).pathname === url && r.request().method() === 'POST')
    await create.click()
    const result = await response
    assert.equal(result.status(), 200, (await result.text()).slice(0,150))
    await button('配套答题卡').waitFor()
    await pause(550)
    const box = await button('配套答题卡').boundingBox()
    assert(box.y >= 40 && box.y < (await page.evaluate(() => innerHeight)), JSON.stringify(box))
  }
  await page.getByText('登录桌面版').waitFor()
  console.log('desktop ready', Date.now() - start, 'ms')
  await button('立即注册').click()
  await page.locator('[name=full_name]').fill('测试老师')
  await page.locator('[name=phone_or_email]').fill('studio@example.test')
  await page.locator('[name=password]').fill(randomUUID())
  await button('注册并登录').click()
  await title('学情总览')
  // Verify collapsible sidebar and unified Settings menu
  await page.getByRole('button', { name: '收起侧栏' }).click()
  await page.getByRole('button', { name: '展开侧栏' }).waitFor()
  await page.waitForFunction(() => document.querySelector('aside[aria-hidden="true"]')?.clientWidth === 0)
  await page.getByRole('button', { name: '展开侧栏' }).click()
  await page.getByRole('button', { name: '收起侧栏' }).waitFor()
  await page.waitForFunction(() => document.querySelector('aside:has(nav)')?.clientWidth >= 220)
  await page.getByRole('button', { name: '设置与工作台菜单' }).click()
  await page.getByRole('menuitem', { name: /新建空白试卷/ }).click()
  await studio()
  await button(/^生成试卷（/).waitFor()
  await shot('studio-empty')
  await button('收起设置').click()
  await header('出卷设置')
  await button('展开设置').waitFor({state:'hidden'})
  await generate(true)
  await shot('studio-preview')
  await button('A3 双栏').click()
  await page.waitForFunction(() => (document.querySelector('.stage-strip')?.clientWidth ?? 0) >= 140)
  const deskBefore = await page.evaluate(() => document.querySelector('.stage-desk')?.clientWidth ?? 0)
  await shot('studio-a3-expanded')
  await page.getByRole('button', { name: '收起页面预览栏' }).click()
  await page.getByRole('button', { name: '展开页栏' }).waitFor()
  await page.waitForFunction(() => document.querySelector('.stage-strip[aria-hidden="true"]')?.clientWidth === 0)
  const deskAfter = await page.evaluate(() => document.querySelector('.stage-desk')?.clientWidth ?? 0)
  assert(deskAfter >= deskBefore + 130, `expected desk width to expand: ${deskBefore} -> ${deskAfter}`)
  await shot('studio-a3-collapsed')
  await button('配套答题卡').click()
  const proof = page.locator('.stage-desk > .stage-sheet[data-active=true] img')
  await proof.waitFor({timeout:30000})
  await proof.evaluate(img=>img.decode())
  assert.equal(await page.evaluate(() => document.querySelector('.stage-strip')?.clientWidth ?? -1), 0)
  const sheet = await proof.boundingBox()
  assert(Math.abs(sheet.width/sheet.height - 420/297) < .01)
  await shot('native-sheet')
  await page.getByRole('button', { name: '展开页栏' }).click()
  await page.getByRole('button', { name: '收起页栏' }).waitFor()
  await page.waitForFunction(() => (document.querySelector('.stage-strip')?.clientWidth ?? 0) >= 140)
  await button('学生试卷').click()
  await button('印前真页').click()
  await proof.waitFor({timeout:30000})
  await proof.evaluate(img=>img.decode())
  await shot('native-proof')
  console.log('A3 proof and sheet verified in WebView2')
  await nav('学情总览')
  await title('学情总览')
  await nav('智能出卷')
  await studio()
  await button(/未派发.*专项练习/).waitFor()
  console.log('top and side navigation, empty roster, draft preview and reopen passed')
  await page.setViewportSize({width:1152,height:710})
  await page.getByLabel('出卷学段').selectOption('junior')
  await generate(true)
  await shot('studio-small')
  await header('出卷设置')
  await nav('学生与班级')
  await page.getByPlaceholder('学生姓名').fill('样例学生')
  await button('添加学生并生成绑定码').click()
  await page.getByText(/已建档/).first().waitFor()
  await nav('学情总览')
  await nav('智能出卷')
  await studio()
  await generate(false)
  await shot('studio-sent')
  await page.setViewportSize({width:390,height:844})
  await button('工作台页面').click()
  await page.getByRole('dialog').getByRole('button',{name:'学情总览',exact:true}).click()
  await button('工作台页面').click()
  await page.getByRole('dialog').getByRole('button',{name:'智能出卷',exact:true}).click()
  await page.getByRole('region',{name:'智能出卷工作台'}).waitFor()
  await page.getByLabel('出卷模式').selectOption('draft')
  await generate(true)
  await shot('studio-mobile')
  await verifyPractice({ page, button, title, studio, shot })
  assert.deepEqual(issues, [])
  console.log('junior draft, assigned paper, small window and mobile navigation passed')
} finally {
  if (browser) await browser.close()
}
