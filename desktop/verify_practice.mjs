import assert from 'node:assert/strict'

export async function verifyPractice({ page, button, title, studio, shot }) {
  await page.setViewportSize({ width: 1440, height: 900 })
  const api = async (path, body, method, token) =>
    page.evaluate(
      async ({ path, body, method, token }) => {
        const h = {
          'Content-Type': 'application/json',
          Authorization: 'Bearer ' + (token || localStorage.getItem('lixi_access_token')),
        }
        if (!token && localStorage.getItem('lixi_tenant_id'))
          h['X-Tenant-Id'] = localStorage.getItem('lixi_tenant_id')
        const r = await fetch('/api/v1' + path, {
          method: method || (body ? 'POST' : 'GET'),
          headers: h,
          body: body ? JSON.stringify(body) : undefined,
        })
        if (!r.ok) throw new Error(path + ' ' + r.status + ' ' + (await r.text()).slice(0, 160))
        return r.json()
      },
      { path, body, method, token },
    )
  // check-studio.ps1 always uses a fresh, isolated profile and a synthetic roster.
  assert.deepEqual((await api('/students')).map((student) => student.name), ['样例学生'])
  const cls = (await api('/classrooms'))[0]
  await api('/students', { name: '专项样例', classroom_id: cls.id })
  const [first, st] = await api('/students')
  assert(first && st && first.id !== st.id)
  const nodes = (await api('/catalog?stage=' + st.stage + '&subject=physics')).slice(0, 3)
  await api('/students/' + st.id + '/pin', { pin: '054321' }, 'PUT')
  const u = (await api('/auth/study', { sid: st.sid, pin: '054321' })).access_token
  const subject = 'physics'
  const body = {
    subject,
    student_id: st.id,
    count: 2,
    paper_format: 'all_choice',
    node_ids: nodes.slice(0, 2).map((n) => n.id),
  }
  const [paper] = await api('/papers', body)
  await api('/papers/' + paper.id + '/submit', { answers: ['X', 'X'] }, 'POST', u)
  const report = await api('/analytics/students/' + st.id + '?subject=physics')
  assert.equal(report.weak_points.length, 2)
  await page.reload()
  await title('学情总览')
  await page
    .getByRole('row')
    .filter({ hasText: st.name })
    .getByText(/深度诊断/)
    .click()
  await button(/专项提分练/).click()
  await studio()
  const student = page.getByLabel('学生', { exact: true }).first()
  await page.getByLabel('第 1 题锁定知识点', { exact: true }).waitFor()

  assert.equal(Number(await student.inputValue()), st.id)
  const panel = page.getByRole('region', { name: '薄弱点专项' })
  // The training-purpose selector also uses aria-pressed. Count only physics node buttons.
  const selectedPoints = panel.getByRole('button', { pressed: true, name: /\b[JS]P-\d+\b/ })
  const go = () => button(/生成并派发专项练习/)
  const pick = (code) => panel.getByRole('button', { name: new RegExp(code) })
  const submitWeak = async (ids, n) => {
    const event = page.waitForResponse(
      (r) => r.url().endsWith('/api/v1/papers') && r.request().method() === 'POST',
    )
    await go().click()
    const res = await event
    assert.equal(res.status(), 200, (await res.text()).slice(0, 120))
    const sent = res.request().postDataJSON()
    assert.equal(sent.weak_practice, true)
    assert.equal(sent.student_id, st.id)
    const papers = await res.json()
    assert.equal(papers.length, 1)
    const sentPaper = papers[0]
    assert.equal(sentPaper.student_id, st.id)
    assert.equal(sentPaper.items.length, n)
    assert.deepEqual(new Set(sentPaper.items.map((i) => i.node)), new Set(ids))
    assert(sentPaper.items.every((i) => i.solution && i.key != null))
    const own = await api('/papers/' + sentPaper.id, null, 'GET', u)
    assert(own.items.every((i) => !('key' in i) && !('solution' in i)))
    assert.equal(
      (await api('/papers?student_id=' + first.id + '&subject=physics')).some((p) => p.id === sentPaper.id),
      false,
    )
    await button('配套答题卡').waitFor()
    return sentPaper
  }
  const one = await selectedPoints.innerText()
  const chosen = nodes.find((n) => one.includes(n.code))
  assert(chosen)
  await panel.scrollIntoViewIfNeeded()
  await shot('student-selected')
  const firstSent = await submitWeak([chosen.id], 3)
  await shot('assigned')
  await student.selectOption(String(first.id))
  await panel.getByText(/暂无掌握度/).waitFor()
  assert(await go().isDisabled())
  assert.equal(await selectedPoints.count(), 0)
  await student.selectOption(String(st.id))
  await panel.getByRole('button', { name: /选最弱/ }).click()
  assert.equal(await selectedPoints.count(), 2)
  await page.getByLabel('题量', { exact: true }).selectOption('5')
  await page.getByLabel('第 5 题锁定知识点', { exact: true }).waitFor()
  assert.equal(await page.getByLabel('第 5 题锁定知识点', { exact: true }).locator('option').count(), 2)
  await pick(nodes[0].code).click()
  await pick(nodes[1].code).click()
  assert(await go().isDisabled())
  await pick(nodes[0].code).click()
  await pick(nodes[1].code).click()
  await page.getByLabel('第 5 题锁定知识点', { exact: true }).waitFor()
  await panel.evaluate((el) => el.scrollIntoView({ block: 'center' }))
  await shot('weak-points')
  const cta = await go().boundingBox()
  assert(cta && cta.y + cta.height <= 868, 'desktop status bar overlaps assignment button')
  await page.setViewportSize({ width: 390, height: 844 })
  await panel.evaluate((el) => el.scrollIntoView({ block: 'center' }))
  await shot('weak-mobile')
  await submitWeak(
    nodes.slice(0, 2).map((n) => n.id),
    5,
  )
  await shot('weak-sent-mobile')
  const answer = await api(
    '/papers/' + firstSent.id + '/submit',
    { answers: firstSent.items.map((i) => String(i.key)) },
    'POST',
    u,
  )
  assert.equal(answer.total_obtained, answer.total_max)
  await panel.getByRole('button', { name: '刷新学情' }).click()
  await panel.getByText('已选薄弱点发生变化，请重新选择').waitFor()
  assert(await go().isDisabled())
  assert.equal(await pick(chosen.code).count(), 0)
  console.log('Targeted practice, recipient, coverage, protected answers and refresh passed')
}
