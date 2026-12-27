// Small contract test for the native client. No account, network or WeChat SDK required.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { runInNewContext } from 'node:vm'

const read = file => readFileSync(new URL('../../miniprogram/' + file, import.meta.url), 'utf8')
function launch(envVersion) {
  let app
  runInNewContext(read('app.js'), {
    App: value => { app = value },
    wx: { getAccountInfoSync: () => ({ miniProgram: { envVersion } }) },
  })
  return app
}
const release = launch('release')
assert.equal(release.globalData.baseURL, '')
assert.equal(launch('trial').globalData.baseURL, '')
assert.equal(launch('develop').globalData.baseURL, 'http://127.0.0.1:8000/api/v1')

let home
runInNewContext(read('pages/home/index.js'), {
  Page: value => { home = value },
  getApp: () => release,
})
await assert.rejects(home.call('/me'), /HTTPS/)
home.setData = patch => Object.assign(home.data, patch)
const paper = {
  id: 5, revision: 7, manifest_version: 2,
  items: [{ kind: 'multi_blank', slot_id: 'a', sub_questions: [{}, {}] }, { slot_id: 'b' }],
}
home.setData({ paper })
const send = value => home.submit({ detail: { value } })
let payload
home.call = async (path, data) => {
  assert.equal(path, '/papers/5/submit')
  payload = data
  throw Object.assign(new Error('revision'), { status: 409 })
}
const answers = { q0__0: 'x', q0__1: 'y', q1: '3' }
await send({ ...answers, q0__1: '   ' })
assert.match(home.data.msg, /还有空/)
assert.equal(payload, undefined)
await send(answers)
assert.deepEqual(JSON.parse(JSON.stringify(payload)), {
  answers: ['x || y', '3'], slot_ids: ['a', 'b'], expected_revision: 7, manifest_version: 2,
})
assert.equal(home.data.conflict, true)
assert.equal(home.data.paper, paper)
assert.deepEqual([...home.data.priorAnswers], ['x || y', '3'])
home.call = async path => {
  assert.equal(path, '/papers/5')
  return { ...paper, revision: 8, items: [...paper.items].reverse() }
}
await home.latestPaper()
assert.equal(home.data.paper.revision, 8)
assert.equal(home.data.conflict, false)
assert.deepEqual([...home.data.priorAnswers], ['x || y', '3'])
home.refresh = async () => {}
home.call = async () => ({ id: 11 })
await send({ q0: '3', q1__0: 'x', q1__1: 'y' })
assert.equal(home.data.score.id, 11)
assert.equal(home.data.priorAnswers.length, 0)
console.log('Mini program: origin, blank checks, version conflict and resubmission passed')
