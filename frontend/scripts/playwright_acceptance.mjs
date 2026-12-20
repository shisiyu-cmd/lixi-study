/**
 * 理析学情 · Phase 6 Playwright 视觉与回归验收脚本
 *
 * 覆盖教师端 / 家长端 / 学生端在 1440×900 桌面与 390×844 移动视口：
 *  - 逐页截图保存至 output/playwright/phase6/
 *  - 采集 console error、pageerror、失败请求(HTTP >=400)、.katex-error 数量
 *  - 检查横向溢出（documentElement.scrollWidth > innerWidth + 1）
 *  - 重点交互：知识库四级目录/经典例题/易混辨析/实验专题/先修图谱节点高亮与缩放；
 *    智能出卷画布；整班同题复核入口；学生端/家长端核心页签
 *
 * 运行（需先启动前后端开发服务）：
 *   node scripts/playwright_acceptance.mjs
 */
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { chromium } from 'playwright-core'

const __dirname = path.dirname(fileURLToPath(import.meta.url))
const ROOT = path.resolve(__dirname, '..', '..')
const OUT = path.join(ROOT, 'output', 'playwright', 'phase6')
fs.mkdirSync(OUT, { recursive: true })

const BASE = process.env.LIXI_APP_URL || 'http://127.0.0.1:5173'
const CHROME_CANDIDATES = [
  process.env.CHROME_PATH,
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  'C:/Program Files/Microsoft/Edge/Application/msedge.exe',
].filter(Boolean)
const executablePath = CHROME_CANDIDATES.find((p) => fs.existsSync(p))
if (!executablePath) {
  console.error('未找到 Chrome/Edge 可执行文件，可通过 CHROME_PATH 指定。')
  process.exit(1)
}

const VIEWPORTS = [
  { name: 'desktop', width: 1440, height: 900 },
  { name: 'mobile', width: 390, height: 844 },
]

const browser = await chromium.launch({ executablePath, headless: true, args: ['--no-sandbox', '--disable-dev-shm-usage'] })
const results = []
const stepErrors = []

function attachCollectors(page) {
  const bucket = { consoleErrors: [], pageErrors: [], failedRequests: [] }
  page.on('console', (msg) => {
    if (msg.type() === 'error') bucket.consoleErrors.push(msg.text())
  })
  page.on('pageerror', (err) => bucket.pageErrors.push(err.message || String(err)))
  page.on('response', (res) => {
    if (res.status() >= 400) bucket.failedRequests.push(`${res.status()} ${res.url()}`)
  })
  return bucket
}

async function settle(page, ms = 700) {
  await page.waitForLoadState('networkidle', { timeout: 12000 }).catch(() => {})
  await page.waitForTimeout(ms)
}

async function capture(page, bucket, role, viewport, name, opts = {}) {
  const metrics = await page.evaluate(() => {
    const doc = document.documentElement
    return {
      scrollWidth: doc.scrollWidth,
      innerWidth: window.innerWidth,
      bodyScrollWidth: document.body.scrollWidth,
      overflow: doc.scrollWidth > window.innerWidth + 1,
      katexErrors: document.querySelectorAll('.katex-error').length,
      title: document.title,
    }
  })
  const file = `${role}-${viewport.width}x${viewport.height}-${name}.png`
  await page.screenshot({ path: path.join(OUT, file), fullPage: false })
  const record = {
    role,
    viewport: `${viewport.width}x${viewport.height}`,
    name,
    file,
    interaction: opts.interaction || '',
    ...metrics,
    consoleErrors: bucket.consoleErrors.splice(0),
    pageErrors: bucket.pageErrors.splice(0),
    failedRequests: bucket.failedRequests.splice(0),
  }
  results.push(record)
  console.log(
    `[capture] ${record.role} ${record.viewport} ${name} overflow=${record.overflow} katex=${record.katexErrors} errors=${record.consoleErrors.length + record.pageErrors.length} failed=${record.failedRequests.length}`,
  )
}

async function freshLogin(context, role) {
  const page = await context.newPage()
  page.setDefaultTimeout(12000)
  const bucket = attachCollectors(page)
  await page.goto(BASE, { waitUntil: 'domcontentloaded' })
  await page.evaluate(() => {
    localStorage.clear()
    sessionStorage.clear()
  })
  await page.reload({ waitUntil: 'domcontentloaded' })
  const roleLabel = role === 'teacher' ? '老师端' : role === 'parent' ? '家长端' : '学生端'
  const btn = page.getByRole('button', { name: roleLabel }).first()
  await btn.waitFor({ state: 'visible', timeout: 10000 })
  await btn.click()
  await settle(page, 1400)
  return { page, bucket }
}

async function navigateTeacher(page, viewport, id, label, bucket) {
  if (viewport.width < 768) {
    await page.getByRole('button', { name: '工作台页面', exact: true }).click()
    await page.getByRole('dialog').getByRole('button', { name: label, exact: true }).click()
  } else {
    await page.getByRole('button', { name: new RegExp(label) }).first().click()
  }
  await settle(page, 600)
}

const summary = {
  base: BASE,
  startedAt: new Date().toISOString(),
  executablePath,
  results,
  stepErrors,
  gates: {},
}

try {
  // ---------------- Teacher portal ----------------
  for (const vp of VIEWPORTS) {
    const context = await browser.newContext({ viewport: { width: vp.width, height: vp.height }, deviceScaleFactor: 1 })
    try {
      const { page, bucket } = await freshLogin(context, 'teacher')
      await capture(page, bucket, 'teacher', vp, 'login')

      const teacherTabs = [
        ['dashboard', '学情总览'],
        ['papers', '智能出卷'],
        ['builder', '试卷工坊'],
        ['progress', '作业跟踪'],
        ['exams', '拍卷与复核'],
        ['kg', '教材知识库'],
        ['students', '学生与班级'],
        ['ai', '账号与设置'],
      ]
      for (const [id, label] of teacherTabs) {
        try {
          await navigateTeacher(page, vp, id, label, bucket)
          await capture(page, bucket, 'teacher', vp, `tab-${id}`)
        } catch (e) {
          stepErrors.push(`teacher/${vp.name}/${id}: ${e.message}`)
        }
      }

      // Knowledge library detailed tabs + interactive DAG
      try {
        await navigateTeacher(page, vp, 'kg', '教材知识库', bucket)
        await page.getByRole('button', { name: /经典例题/ }).first().click()
        await page.waitForTimeout(600)
        await capture(page, bucket, 'teacher', vp, 'kg-examples')
        await page.getByRole('button', { name: /易混辨析/ }).first().click()
        await page.waitForTimeout(500)
        await capture(page, bucket, 'teacher', vp, 'kg-confusion')
        await page.getByRole('button', { name: /实验专题/ }).first().click()
        await page.waitForTimeout(900)
        await capture(page, bucket, 'teacher', vp, 'kg-experiments')
        await page.getByRole('button', { name: /先修图谱/ }).first().click()
        await page.waitForTimeout(1200)
        await capture(page, bucket, 'teacher', vp, 'kg-graph')
        const svg = page.locator('svg[role="img"]').first()
        const node = svg.locator('g').filter({ has: page.locator('title') }).nth(4)
        await node.click({ force: true })
        await page.waitForTimeout(500)
        await page.getByRole('button', { name: '放大图谱' }).click()
        await page.waitForTimeout(400)
        await capture(page, bucket, 'teacher', vp, 'kg-graph-highlight', { interaction: 'click node 4 + zoom in' })
      } catch (e) {
        stepErrors.push(`teacher/${vp.name}/kg-interactions: ${e.message}`)
      }

      // Cross-student horizontal review desk: 0-9 score + Enter confirm & auto-jump to next anomaly card
      if (vp.name === 'desktop') {
        try {
          await navigateTeacher(page, vp, 'exams', '拍卷与复核', bucket)
          const row = page.locator('tr').filter({ hasText: 'V4整班并发测试-高二' }).first()
          if (await row.count()) {
            await row.getByRole('button', { name: /校对\/详情/ }).click()
            await settle(page, 1200)
            await page.getByRole('button', { name: /整班同题复核/ }).first().click()
            await page.waitForTimeout(1800)
            const dlg = page.getByRole('dialog', { name: /整班同题横向复核台/ })
            await dlg.waitFor({ state: 'visible', timeout: 8000 })
            await capture(page, bucket, 'teacher', vp, 'cross-review', { interaction: '3-student horizontal question review desk' })
            await page.keyboard.press('2')
            await page.waitForTimeout(250)
            await capture(page, bucket, 'teacher', vp, 'cross-review-edit', { interaction: 'press 0-9 to change score' })
            await page.keyboard.press('Enter')
            await page.waitForTimeout(1500)
            const afterText = await dlg.innerText()
            if (!/已确认|全部异常卡复核完成/.test(afterText)) {
              stepErrors.push(`teacher/desktop/cross-review-enter: 未出现确认/自动跳转提示`)
            }
            await capture(page, bucket, 'teacher', vp, 'cross-review-after', { interaction: 'Enter confirm + auto next anomaly card' })
            await page.keyboard.press('Escape')
            await page.waitForTimeout(400)
          } else {
            stepErrors.push('teacher/desktop/cross-review: 未找到整班同题示例记录 V4整班并发测试-高二')
          }
        } catch (e) {
          stepErrors.push(`teacher/desktop/cross-review: ${e.message}`)
        }
      }

      // Exam studio preview interactions (open first blueprint / generated preview if available)
      try {
        await navigateTeacher(page, vp, 'papers', '智能出卷', bucket)
        const previewBtn = page.getByRole('button', { name: /预览|打开试卷|查看试卷|进入画布|去组卷/ }).first()
        if (await previewBtn.count()) {
          await previewBtn.click()
          await page.waitForTimeout(1000)
          await capture(page, bucket, 'teacher', vp, 'papers-preview', { interaction: 'open preview' })
        }
      } catch (e) {
        stepErrors.push(`teacher/${vp.name}/papers-preview: ${e.message}`)
      }
    } finally {
      await context.close()
    }
  }

  // ---------------- Parent portal ----------------
  for (const vp of VIEWPORTS) {
    const context = await browser.newContext({ viewport: { width: vp.width, height: vp.height }, deviceScaleFactor: 1 })
    try {
      const { page, bucket } = await freshLogin(context, 'parent')
      await capture(page, bucket, 'parent', vp, 'report')
      const tabs = [
        ['拍卷上传', 'upload'],
        ['错题与巩固', 'practice'],
        ['孩子管理', 'children'],
      ]
      for (const [label, id] of tabs) {
        try {
          await page.getByRole('button', { name: new RegExp(label) }).first().click()
          await settle(page, 700)
          await capture(page, bucket, 'parent', vp, `tab-${id}`)
        } catch (e) {
          stepErrors.push(`parent/${vp.name}/${id}: ${e.message}`)
        }
      }
    } finally {
      await context.close()
    }
  }

  // ---------------- Student portal ----------------
  for (const vp of VIEWPORTS) {
    const context = await browser.newContext({ viewport: { width: vp.width, height: vp.height }, deviceScaleFactor: 1 })
    try {
      const { page, bucket } = await freshLogin(context, 'student')
      await capture(page, bucket, 'student', vp, 'tab-review')
      const tabs = [
        ['学情诊断', 'diagnosis'],
        ['举一反三', 'practice'],
        ['作业任务', 'tasks'],
        ['拍卷同步', 'upload'],
      ]
      for (const [label, id] of tabs) {
        try {
          await page.getByRole('button', { name: new RegExp(label) }).first().click()
          await settle(page, 700)
          await capture(page, bucket, 'student', vp, `tab-${id}`)
        } catch (e) {
          stepErrors.push(`student/${vp.name}/${id}: ${e.message}`)
        }
      }
    } finally {
      await context.close()
    }
  }
} finally {
  await browser.close()
}

const failedRequests = results.flatMap((r) => r.failedRequests)
const consoleErrors = results.flatMap((r) => [...r.consoleErrors, ...r.pageErrors])
const overflowPages = results.filter((r) => r.overflow).map((r) => `${r.role}/${r.viewport}/${r.name}`)
const katexPages = results.filter((r) => r.katexErrors > 0).map((r) => `${r.role}/${r.viewport}/${r.name}`)

summary.finishedAt = new Date().toISOString()
summary.gates = {
  captures: results.length,
  consoleOrPageErrors: consoleErrors.length,
  failedRequests: failedRequests.length,
  katexErrors: katexPages.length,
  horizontalOverflow: overflowPages.length,
  stepErrors: stepErrors.length,
  passed: consoleErrors.length === 0 && failedRequests.length === 0 && katexPages.length === 0 && overflowPages.length === 0 && stepErrors.length === 0,
}

fs.writeFileSync(path.join(OUT, 'report.json'), JSON.stringify(summary, null, 2), 'utf-8')
const htmlRows = results
  .map(
    (r) => `<tr>
      <td>${r.role}</td><td>${r.viewport}</td><td>${r.name}</td>
      <td>${r.overflow ? '<b style="color:#b91c1c">FAIL</b>' : 'OK'}</td>
      <td>${r.katexErrors}</td>
      <td>${r.consoleErrors.length + r.pageErrors.length}</td>
      <td>${r.failedRequests.length}</td>
      <td><a href="${r.file}"><img src="${r.file}" loading="lazy" style="width:220px;border:1px solid #ddd;border-radius:6px"/></a></td>
    </tr>`,
  )
  .join('\n')
const html = `<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>理析学情 Phase 6 视觉验收报告</title>
<style>body{font-family:system-ui,"Microsoft YaHei",sans-serif;padding:24px;background:#f8fafc;color:#0f172a}table{border-collapse:collapse;width:100%;background:#fff}td,th{border:1px solid #e2e8f0;padding:8px;font-size:12px;vertical-align:top}th{background:#f1f5f9}.badge{display:inline-block;padding:4px 10px;border-radius:999px;font-weight:700}.ok{background:#dcfce7;color:#166534}.bad{background:#fee2e2;color:#991b1b}ul{font-size:13px}</style></head>
<body><h1>理析学情 · Phase 6 三端双分辨率视觉验收</h1>
<p><span class="badge ${summary.gates.passed ? 'ok' : 'bad'}">${summary.gates.passed ? '全部门禁通过' : '存在门禁失败'}</span>
${summary.gates.captures} 张截图 · console/page errors ${summary.gates.consoleOrPageErrors} · 失败请求 ${summary.gates.failedRequests} · .katex-error ${summary.gates.katexErrors} · 横向溢出 ${summary.gates.horizontalOverflow} · 步骤失败 ${summary.gates.stepErrors}</p>
${stepErrors.length ? `<h2>步骤错误</h2><ul>${stepErrors.map((e) => `<li>${e}</li>`).join('')}</ul>` : ''}
${consoleErrors.length ? `<h2>Console/Page Errors</h2><ul>${consoleErrors.map((e) => `<li>${e.replace(/</g, '&lt;')}</li>`).join('')}</ul>` : ''}
${failedRequests.length ? `<h2>失败请求</h2><ul>${failedRequests.map((e) => `<li>${e}</li>`).join('')}</ul>` : ''}
${overflowPages.length ? `<h2>横向溢出</h2><ul>${overflowPages.map((e) => `<li>${e}</li>`).join('')}</ul>` : ''}
<table><thead><tr><th>端</th><th>视口</th><th>页面</th><th>溢出</th><th>KaTeX</th><th>报错</th><th>失败请求</th><th>截图</th></tr></thead><tbody>${htmlRows}</tbody></table>
</body></html>`
fs.writeFileSync(path.join(OUT, 'report.html'), html, 'utf-8')

console.log('\n===== SUMMARY =====')
console.log(JSON.stringify(summary.gates, null, 2))
if (stepErrors.length) console.log('STEP ERRORS:\n' + stepErrors.join('\n'))
if (overflowPages.length) console.log('OVERFLOW:\n' + overflowPages.join('\n'))
if (failedRequests.length) console.log('FAILED REQUESTS:\n' + failedRequests.slice(0, 20).join('\n'))
if (consoleErrors.length) console.log('CONSOLE ERRORS:\n' + consoleErrors.slice(0, 20).join('\n'))
process.exit(summary.gates.passed ? 0 : 2)