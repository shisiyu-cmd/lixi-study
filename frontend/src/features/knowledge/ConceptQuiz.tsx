import { useState } from 'react'
import { Button } from '../../components/ui'
import { MathText } from '../../components/MathText'
import type { ConceptCheck } from '../exam-studio/models'

export function ConceptQuiz({ check }: { check: ConceptCheck }) {
  const [answer, setAnswer] = useState('')
  const correct = answer === check.key
  return (
    <section aria-label="考点自测" className="space-y-3 border-t border-slate-100 pt-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h4 className="font-semibold text-teal-800">考点自测 · {check.topic}</h4>
        <span className="text-xs text-slate-500">仅供自测，不计入学情</span>
      </div>
      <div className="text-sm leading-6">
        <MathText text={check.stem} />
      </div>
      <div className="grid gap-2 sm:grid-cols-2">
        {check.choices.map((text, i) => {
          const letter = 'ABCD'[i]
          const tone =
            answer && letter === check.key
              ? 'border-teal-600 bg-teal-50 text-teal-900'
              : answer === letter
                ? 'border-rose-500 bg-rose-50 text-rose-900'
                : 'border-slate-200 hover:border-teal-600'
          return (
            <button
              key={letter}
              type="button"
              aria-pressed={answer === letter}
              className={
                'flex min-h-11 items-baseline gap-2 rounded-lg border px-3 py-2 text-left text-sm ' + tone
              }
              onClick={() => setAnswer(letter)}
            >
              <b>{letter}</b>
              <MathText text={text} />
            </button>
          )
        })}
      </div>
      <div aria-live="polite">
        {answer && (
          <div className="rounded-lg bg-slate-50 p-3 text-sm leading-6">
            <div className="mb-1 flex items-center justify-between gap-2">
              <strong>{correct ? '答对了' : '你选了 ' + answer + '，正确答案是 ' + check.key}</strong>
              <Button variant="ghost" size="sm" onClick={() => setAnswer('')}>
                重新作答
              </Button>
            </div>
            <MathText text={check.solution} />
          </div>
        )}
      </div>
    </section>
  )
}
