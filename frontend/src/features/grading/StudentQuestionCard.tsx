import { RubricEditor, supportsStepMarks } from '../../components/Answers'
import { AlertTriangle, Check, Eraser, Loader2, RotateCw, ZoomIn, ZoomOut } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { MathText } from '../../components/MathText'
import { type QuestionRecord, type SubmissionDetail } from '../../types'
import { authorized } from '../../lib/api'
import { auditFlags, isHardAnomaly } from './reviewFlags'

function statusTone(status: string) {
  if (status === 'hit')
    return { color: '#10b981', bg: 'bg-emerald-50', text: 'text-emerald-700', label: '命中' }
  if (status === 'miss') return { color: '#ef4444', bg: 'bg-rose-50', text: 'text-rose-700', label: '未中' }
  if (status === 'pending')
    return { color: '#4f46e5', bg: 'bg-sky-50', text: 'text-sky-700', label: '待阅' }
  return { color: '#4f46e5', bg: 'bg-sky-50', text: 'text-sky-700', label: '部分' }
}

export function StudentQuestionCard({
  detail,
  q,
  isFocused,
  dirty,
  saving,
  locked,
  onFocus,
  change,
}: {
  detail: SubmissionDetail
  q: QuestionRecord
  isFocused: boolean
  dirty: boolean
  saving: boolean
  locked: boolean
  onFocus: () => void
  change: (patch: Partial<QuestionRecord>) => void
}) {
  const [clean, setClean] = useState(false)
  const [zoom, setZoom] = useState(1)
  const [rot, setRot] = useState(0)
  const [imgUrl, setImgUrl] = useState('')
  const [imgError, setImgError] = useState(false)
  const [imgLoading, setImgLoading] = useState(true)
  const wrapRef = useRef<HTMLDivElement>(null)
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const rawCount = detail.raw_images?.length || 0
  const hasRawImages = rawCount > 0
  const pageIndex = q.page && q.page > 0 ? Math.min(q.page - 1, Math.max(0, rawCount - 1)) : 0
  const hasQuestionBox = Boolean(q.box && q.box.length === 4)

  useEffect(() => {
    let active = true
    let oldUrl = ''
    if (!hasRawImages) {
      setImgUrl('')
      setImgLoading(false)
      setImgError(false)
      return
    }
    setImgLoading(true)
    setImgError(false)
    const endpoint = hasQuestionBox
      ? `/api/v1/submissions/${detail.id}/pages/${pageIndex}?question=${q.id}${clean ? '&clean=true' : ''}`
      : `/api/v1/submissions/${detail.id}/pages/${pageIndex}${clean ? '?clean=true' : ''}`
    authorized(endpoint)
      .then((r) => r.blob())
      .then((blob) => {
        if (!active) return
        oldUrl = URL.createObjectURL(blob)
        setImgUrl(oldUrl)
      })
      .catch(() => {
        if (active) {
          setImgUrl('')
          setImgError(true)
        }
      })
      .finally(() => {
        if (active) setImgLoading(false)
      })
    return () => {
      active = false
      if (oldUrl) URL.revokeObjectURL(oldUrl)
    }
  }, [detail.id, detail.raw_images, q.id, pageIndex, clean, hasQuestionBox, hasRawImages])

  // Canvas rubric anchor boxes: green (hit), amber (partial/pending), red (miss) with labels.
  useEffect(() => {
    const wrap = wrapRef.current
    const canvas = canvasRef.current
    if (!wrap || !canvas) return
    const draw = () => {
      const rect = wrap.getBoundingClientRect()
      if (!rect.width || !rect.height) return
      const dpr = window.devicePixelRatio || 1
      canvas.width = Math.max(1, Math.round(rect.width * dpr))
      canvas.height = Math.max(1, Math.round(rect.height * dpr))
      canvas.style.width = `${rect.width}px`
      canvas.style.height = `${rect.height}px`
      const ctx = canvas.getContext('2d')
      if (!ctx) return
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
      ctx.clearRect(0, 0, rect.width, rect.height)

      const rubric = q.rubric || []
      const boxes =
        rubric.length > 0
          ? rubric.map((r) => ({
              label: r.name,
              status: r.status === 'pending' ? 'partial' : r.status,
              detail: `${r.status === 'pending' ? r.points : r.score}/${r.points} 分`,
            }))
          : [
              {
                label: '整题判定',
                status:
                  q.obtained_score >= q.max_score * 0.99 ? 'hit' : q.obtained_score > 0 ? 'partial' : 'miss',
                detail: `${q.obtained_score}/${q.max_score} 分`,
              },
            ]
      const n = boxes.length
      const padX = 10
      const top = 8
      const gap = 6
      const usableH = Math.max(40, rect.height - top - 10 - gap * (n - 1))
      const boxH = Math.max(22, usableH / n)
      boxes.forEach((b, i) => {
        const tone = statusTone(b.status)
        const y = top + i * (boxH + gap)
        const w = rect.width - padX * 2
        ctx.save()
        ctx.globalAlpha = 0.16
        ctx.fillStyle = tone.color
        roundRect(ctx, padX, y, w, boxH, 7)
        ctx.fill()
        ctx.restore()
        ctx.strokeStyle = tone.color
        ctx.lineWidth = 1.8
        ctx.setLineDash(b.status === 'partial' || b.status === 'pending' ? [5, 4] : [])
        roundRect(ctx, padX, y, w, boxH, 7)
        ctx.stroke()
        ctx.setLineDash([])
        const label = `采分点 ${i + 1} · ${b.label} · ${b.detail}`
        ctx.font = '600 11px ui-sans-serif, system-ui, "Microsoft YaHei", sans-serif'
        const textW = Math.min(w - 14, ctx.measureText(label).width + 10)
        ctx.fillStyle = tone.color
        roundRect(ctx, padX + 2, Math.max(2, y - 5), textW, 16, 5)
        ctx.fill()
        ctx.fillStyle = '#ffffff'
        ctx.textBaseline = 'middle'
        ctx.fillText(label, padX + 7, Math.max(10, y + 3))
      })
    }
    draw()
    const ro = new ResizeObserver(draw)
    ro.observe(wrap)
    window.addEventListener('resize', draw)
    return () => {
      ro.disconnect()
      window.removeEventListener('resize', draw)
    }
  }, [q.rubric, q.obtained_score, q.max_score, q.id, hasRawImages])

  const flags = auditFlags(q)
  const hardAnomaly = isHardAnomaly(q)
  const verified = q.teacher_verified
  const scoreOk = q.obtained_score >= q.max_score * 0.99

  return (
    <div
      inert={locked}
      role="group"
      aria-label={`${detail.student_name} 第 ${q.question_no} 题`}
      data-focused={isFocused}
      tabIndex={0}
      onClick={onFocus}
      className={`shrink-0 w-[300px] sm:w-[320px] rounded-2xl border bg-white overflow-hidden transition-all cursor-pointer outline-none ${
        isFocused
          ? 'border-teal-500 ring-2 ring-teal-200 shadow-md'
          : hardAnomaly
            ? 'border-rose-300/80 hover:border-rose-400'
            : 'border-slate-200 hover:border-slate-300'
      }`}
    >
      <div className="px-3 py-2.5 border-b border-slate-100 flex items-center justify-between gap-2">
        <div className="min-w-0">
          <div className="flex items-center gap-1.5">
            <span className="text-xs font-bold text-slate-900 truncate">{detail.student_name}</span>
            {hardAnomaly && (
              <span className="inline-flex items-center gap-0.5 text-[10px] px-1.5 py-0.5 rounded-full bg-rose-100 text-rose-700 font-semibold">
                <AlertTriangle className="w-2.5 h-2.5" /> 异常
              </span>
            )}
            {dirty && (
              <span className="text-[10px] px-1.5 py-0.5 rounded-full bg-sky-100 text-sky-800 font-semibold">
                待确认
              </span>
            )}
            {verified && !dirty && (
              <span className="inline-flex items-center gap-0.5 text-[10px] px-1.5 py-0.5 rounded-full bg-emerald-100 text-emerald-700 font-semibold">
                <Check className="w-2.5 h-2.5" /> 已核
              </span>
            )}
          </div>
          <div className="text-[10.5px] text-slate-400 mt-0.5">
            置信度 {Math.round((q.confidence || 0) * 100)}% · {({choice:'选择题', calculation:'计算题', manual:'解答题', essay:'解答题', experiment:'实验题', fill:'填空题'} as Record<string,string>)[q.question_type] || '综合题'}
          </div>
        </div>
        <div
          className={`text-right px-2 py-1 rounded-lg border shrink-0 ${
            scoreOk ? 'bg-emerald-50 border-emerald-200' : 'bg-sky-50 border-sky-200'
          }`}
        >
          <div className="text-[9.5px] text-slate-500 leading-none">当前得分</div>
          <div
            className={`text-sm font-bold tabular-nums leading-tight ${scoreOk ? 'text-emerald-700' : 'text-sky-800'}`}
          >
            {Number(q.obtained_score).toFixed(q.obtained_score % 1 ? 1 : 0)}
            <span className="text-[10px] font-medium text-slate-400">/{q.max_score}</span>
          </div>
        </div>
      </div>

      {hasRawImages ? <>
      <div className="px-3 py-2 border-b border-slate-100 flex flex-wrap items-center gap-1.5 bg-slate-50/60">
        <button
          type="button"
          aria-label="缩小题目图片"
          onClick={(e) => {
            e.stopPropagation()
            setZoom((z) => Math.max(0.6, Number((z - 0.2).toFixed(1))))
          }}
          className="w-7 h-7 rounded-full border border-slate-200 bg-white text-slate-600 hover:bg-slate-50 inline-flex items-center justify-center"
        >
          <ZoomOut className="w-3.5 h-3.5" />
        </button>
        <span className="text-[10.5px] text-slate-500 tabular-nums w-10 text-center">
          {Math.round(zoom * 100)}%
        </span>
        <button
          type="button"
          aria-label="放大题目图片"
          onClick={(e) => {
            e.stopPropagation()
            setZoom((z) => Math.min(3, Number((z + 0.2).toFixed(1))))
          }}
          className="w-7 h-7 rounded-full border border-slate-200 bg-white text-slate-600 hover:bg-slate-50 inline-flex items-center justify-center"
        >
          <ZoomIn className="w-3.5 h-3.5" />
        </button>
        <button
          type="button"
          aria-label="旋转题目图片"
          onClick={(e) => {
            e.stopPropagation()
            setRot((r) => (r + 90) % 360)
          }}
          className="h-7 px-2 rounded-full border border-slate-200 bg-white text-[10.5px] font-medium text-slate-600 hover:bg-slate-50 inline-flex items-center gap-1"
        >
          <RotateCw className="w-3 h-3" /> {rot}°
        </button>
        <button
          type="button"
          onClick={(e) => {
            e.stopPropagation()
            setClean((c) => !c)
          }}
          className={`h-7 px-2 rounded-full border text-[10.5px] font-medium inline-flex items-center gap-1 ${
            clean
              ? 'bg-teal-700 text-white border-teal-700'
              : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50'
          }`}
        >
          <Eraser className="w-3 h-3" /> {clean ? '空白原图' : '去手写'}
        </button>
        <button
          type="button"
          onClick={(e) => {
            e.stopPropagation()
            setZoom(1)
            setRot(0)
          }}
          className="h-7 px-2 rounded-full text-[10.5px] text-slate-500 hover:text-slate-800 ml-auto"
        >
          复位
        </button>
      </div>

      <div
        ref={wrapRef}
        className="relative w-full h-[250px] bg-slate-100/80 overflow-hidden flex items-center justify-center"
      >
        {imgLoading && <Loader2 className="w-5 h-5 animate-spin text-slate-400" />}
        {imgError && !imgLoading && <span className="text-[11px] text-slate-400">本题原卷图暂不可用</span>}
        {!imgLoading && imgUrl && (
          <img
            src={imgUrl}
            alt={`${detail.student_name} 第 ${q.question_no} 题作答`}
            draggable={false}
            className="max-w-full max-h-full object-contain transition-transform duration-150"
            style={{ transform: `rotate(${rot}deg) scale(${zoom})` }}
          />
        )}
        <canvas ref={canvasRef} className="absolute inset-0 pointer-events-none" aria-hidden="true" />
        {saving && isFocused && (
          <div className="absolute inset-0 z-10 bg-white/55 flex items-center justify-center">
            <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-teal-800 bg-white border border-teal-200 rounded-full px-3 py-1 shadow-xs">
              <Loader2 className="w-3.5 h-3.5 animate-spin" /> 保存并确认…
            </span>
          </div>
        )}
      </div>

      </> : (
        <div className="border-b border-slate-100 p-3 text-xs leading-6 text-slate-800">
          <MathText text={q.stem_latex || '未提供题干'} />
        </div>
      )}
      {detail.status === 'review_needed' && !supportsStepMarks(q, detail) && (
        <div className="flex flex-wrap gap-1 border-b border-slate-100 px-3 py-2 sm:hidden">
          {Array.from({length: Math.min(10, Math.floor(q.max_score) + 1)}, (_, i) => i).map(n => (
            <button type="button" key={n}
              className="ui-press size-8 rounded-full bg-slate-100 text-xs aria-pressed:bg-teal-700 aria-pressed:text-white"
              aria-label={`评 ${n} 分`} aria-pressed={q.obtained_score === n} onClick={() => change({ obtained_score: n })}>{n}</button>
          ))}
          {q.max_score > 9 && (
            <input type="number" aria-label="本题打分" className="w-16 rounded-full border text-center text-xs"
              min={0} max={q.max_score} step={0.5} key={q.id + '-' + q.obtained_score} defaultValue={q.obtained_score}
              onBlur={e => {
                if (e.target.value && e.target.validity.valid && +e.target.value !== q.obtained_score)
                  change({ obtained_score: +e.target.value })
                else e.target.value = String(q.obtained_score)
              }} />
          )}
        </div>
      )}
      <div className="p-3 space-y-2 text-[11px]">
        {flags.length > 0 && (
          <div className="rounded-lg bg-rose-50 border border-rose-200 px-2 py-1.5 text-rose-800 space-y-0.5">
            {flags.slice(0, 2).map((f, i) => (
              <div key={i} className="flex items-start gap-1">
                <AlertTriangle className="w-3 h-3 mt-0.5 shrink-0" />
                <span className="leading-snug">{f.message}</span>
              </div>
            ))}
          </div>
        )}
        <div className="text-slate-700 leading-relaxed line-clamp-3">
          <span className="font-semibold text-slate-500 mr-1">作答：</span>
          <MathText text={q.student_answer_summary || '未识别到作答摘要'} />
        </div>
        {detail.status === 'review_needed' && supportsStepMarks(q, detail) ? (
          <RubricEditor
            q={q}
            label={detail.parser_provider === 'rubric' ? '按步骤评分' : '按空核对评分'}
            change={change}
          />
        ) : q.rubric && q.rubric.length > 0 && (
          <div className="flex flex-wrap gap-1">
            {q.rubric.map((r, i) => {
              const tone = statusTone(r.status)
              return (
                <span
                  key={i}
                  className={`text-[10px] px-1.5 py-0.5 rounded border border-current/20 ${tone.bg} ${tone.text} font-medium`}
                >
                  {r.name} {r.status === 'pending' ? r.points : r.score}/{r.points}
                </span>
              )
            })}
          </div>
        )}
        {q.ai_analysis && (
          <details className="text-[10.5px] text-slate-500">
            <summary className="cursor-pointer font-medium text-slate-600 select-none">错因/解析</summary>
            <div className="mt-1 leading-relaxed">
              <MathText text={q.ai_analysis} />
            </div>
          </details>
        )}
      </div>
    </div>
  )
}

function roundRect(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, r: number) {
  const rr = Math.min(r, w / 2, h / 2)
  ctx.beginPath()
  ctx.moveTo(x + rr, y)
  ctx.arcTo(x + w, y, x + w, y + h, rr)
  ctx.arcTo(x + w, y + h, x, y + h, rr)
  ctx.arcTo(x, y + h, x, y, rr)
  ctx.arcTo(x, y, x + w, y, rr)
  ctx.closePath()
}
