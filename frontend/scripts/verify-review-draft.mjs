// Offline regression checks for the teacher's same-question review workspace.
import assert from 'node:assert/strict'
import { applyStaged, readStaged } from '../src/features/grading/reviewDraft.ts'

const formal = Object.fromEntries([1, 2].map(id => [id, {
  id, exam_id: 7, review_version: 'r1', status: 'review_needed',
  questions: [{ id: id * 10, question_no: '3', max_score: 4, obtained_score: 4, teacher_verified: false }],
}]))
const score = n => ({ score: n, question_no: '3', max_score: 4, review_version: 'r1' })
const server = { '1:10': score(3) }
const data = { exists: true, is_deleted: false, payload: { exam_id: 7, staged: server } }
const initial = readStaged(data, 7)
const local = applyStaged(formal, 7, { ...initial, '2:20': score(2) })
assert.equal(local.next[2].questions[0].obtained_score, 2)
assert.deepEqual([...local.keys], ['1:10', '2:20'])
assert.equal(formal[2].questions[0].obtained_score, 4)

// Server keeps only the first student's draft, or deletes the entire draft.
// Both cases must restore the second student's unverified formal result.
for (const deleted of [true, false]) {
  const main = readStaged({ ...data, is_deleted: deleted }, 7)
  const { next, keys } = applyStaged(formal, 7, main)
  assert.equal(next[1].questions[0].obtained_score, deleted ? 4 : 3)
  assert.equal(next[2].questions[0].obtained_score, 4)
  assert.equal(next[2].questions[0].teacher_verified, false)
  assert.equal(keys.size, deleted ? 0 : 1)
}
assert.throws(() => readStaged(data, 8))
assert.throws(() => applyStaged({}, 7, initial))
for (const bad of [{ review_version: 'r0' }, { question_no: '4' }, { max_score: 2 }, { rubric: [{}] }]) {
  assert.throws(() => applyStaged(formal, 7, { '1:10': { ...score(3), ...bad } }))
}
formal[1].questions[0].teacher_verified = true
assert.equal(applyStaged(formal, 7, initial).keys.size, 0)
console.log('Review draft restoration checks passed')
