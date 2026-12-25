import { LibraryBig } from 'lucide-react'
import { useEffect, useState } from 'react'
import { MathText } from '../../components/MathText'
import { Button, EmptyState, Input, Modal, Select } from '../../components/ui'
import { request } from '../../lib/api'
import type { StageType, SubjectType } from '../../types'
import type { KP, Paper } from './models'

type Props = {
  subject: SubjectType
  stage: StageType
  catalog: KP[]
  paper?: Paper
  busy: boolean
  insert: (entry: Record<string, unknown>) => Promise<void>
}
const types = {
  single_choice: '单选',
  multi_choice: '多选',
  blank: '数值填空',
  essay_multi_part: '三问压轴题',
}
const subjects = { math: '数学', physics: '物理', chemistry: '化学', biology: '生物' }
type Row = {
  id: string
  source: string
  code: string
  year?: number
  case_title?: string
  variant?: number
  variant_count?: number
  paper?: string
  stem: string
  choices: string[]
  key: string
  question_kind: keyof typeof types
  png?: string
  points?: number
  solution?: string
  sub_questions?: {
    label: string
    prompt: string
    answer: string
    points: number
    rubric: { name: string; points: number }[]
  }[]
}
type Results = {
  size: number
  total: number
  items: Row[]
  counts: Record<string, number>
  sources: Record<string, [string, string, string]>
}

export function OpenBank(props: Props) {
  const [open, setOpen] = useState(false)
  return (
    <>
      <Button size="sm" onClick={() => setOpen(true)}>
        <LibraryBig size={15} />
        网络题库
      </Button>
      {open && (
        <Modal
          open
          onClose={() => setOpen(false)}
          title="网络题库"
          width="max-w-4xl"
          subtitle="本地题包 · 题目与答案待核对，核对后可加入当前试卷"
        >
          <Browse {...props} />
        </Modal>
      )}
    </>
  )
}

function Browse(props: Props) {
  const { paper } = props
  const [subject, setSubject] = useState(paper?.subject || props.subject)
  const [stage, setStage] = useState(paper?.stage || props.stage)
  const [code, setCode] = useState('')
  const [q, setQ] = useState('')
  const [source, setSource] = useState('')
  const [kind, setKind] = useState('')
  const [year, setYear] = useState('')
  const [series, setSeries] = useState('')
  const juniorEssay = stage === 'junior' && subject !== 'math' && kind === 'essay_multi_part'
  const [solved, setSolved] = useState(false)
  const [offset, setOffset] = useState(0)
  const [result, setResult] = useState<{ path: string; data: Results }>()
  const [error, setError] = useState('')
  const [scopeCatalog, setScopeCatalog] = useState<KP[]>(props.catalog)
  const [nodeStats, setNodeStats] = useState<{
    mapped_nodes: number
    total: number
    solved: number
    clean_solved: number
    by_code: Record<string, { total: number; solved: number; clean_solved: number }>
  } | null>(null)
  const limit = 6
  const params = new URLSearchParams({
    subject,
    stage,
    source,
    kind,
    q,
    solved: String(solved),
    offset: String(offset),
    limit: String(limit),
  })
  if (code) params.set('code', code)
  if (year) params.set('year', year)
  if (juniorEssay && series) params.set('series', series)
  const path = '/api/v1/open-bank?' + params.toString()

  const data = result?.path === path ? result.data : undefined

  useEffect(() => {
    let alive = true
    request<{
      mapped_nodes: number
      total: number
      solved: number
      clean_solved: number
      by_code: Record<string, { total: number; solved: number; clean_solved: number }>
    }>(`/api/v1/open-bank/stats?stage=${stage}&subject=${subject}`)
      .then((res) => {
        if (alive) setNodeStats(res)
      })
      .catch(() => {
        if (alive) setNodeStats(null)
      })
    if (stage === props.stage && subject === props.subject && props.catalog.length > 0) {
      setScopeCatalog(props.catalog)
    } else {
      request<KP[]>(`/api/v1/catalog?stage=${stage}&subject=${subject}&book=6`)
        .then((rows) => {
          if (alive) setScopeCatalog(rows)
        })
        .catch(() => {})
    }
    return () => {
      alive = false
    }
  }, [stage, subject, props.stage, props.subject, props.catalog])

  useEffect(() => {
    const controller = new AbortController()
    setResult(undefined)
    setError('')
    const timer = window.setTimeout(() => {
      request<Results>(path, { signal: controller.signal }).then(
        (res) => {
          if (!controller.signal.aborted) setResult({ path, data: res })
        },
        (e) => {
          if (!controller.signal.aborted) setError(e.message)
        },
      )
    }, 220)
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [path])

  function reset() {
    setCode('')
    setSource('')
    setOffset(0)
    setQ('')
    setKind('')
    setSeries('')
    setYear('')
    setSolved(false)
  }
  const compatible =
    paper &&
    !paper.submission &&
    subject === (paper.subject || props.subject) &&
    stage === (paper.stage || props.stage) &&
    props.subject === subject &&
    props.stage === stage
  return (
    <div className="space-y-3">
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4" onChange={() => setOffset(0)}>
        <Select
          aria-label="题库学段"
          value={stage}
          onChange={(e) => {
            setStage(e.target.value as StageType)
            reset()
          }}
        >
          <option value="junior">初中</option>
          <option value="senior">高中</option>
        </Select>
        <Select
          aria-label="题库学科"
          value={subject}
          onChange={(e) => {
            setSubject(e.target.value as SubjectType)
            reset()
          }}
        >
          {Object.entries(subjects).map(([v, label]) => (
            <option key={v} value={v}>
              {label}
            </option>
          ))}
        </Select>
        <Select
          aria-label="题型筛选"
          value={kind}
          onChange={(e) => {
            setKind(e.target.value)
            setSeries('')
            if (e.target.value === 'essay_multi_part') setYear('')
            setSource('')
          }}
        >
          <option value="">全部题型</option>
          {Object.entries(types).map(([v, label]) => (
            <option key={v} value={v}>
              {label}
            </option>
          ))}
        </Select>
        {juniorEssay ? (
          <Select aria-label="三问专题" value={series} onChange={(e) => setSeries(e.target.value)}>
            <option value="">全部三问</option>
            <option value="inquiry">综合探究</option>
            <option value="variants">专项变式</option>
            <option value="classic">经典综合</option>
          </Select>
        ) : (
          <Select
            aria-label="高考年份"
            value={year}
            onChange={(e) => {
              setYear(e.target.value)
              setSource('')
            }}
            disabled={stage === 'junior' || kind === 'essay_multi_part'}
          >
            <option value="">不限年份</option>
            {Array.from({ length: 14 }, (_, i) => (
              <option key={i} value={2023 - i}>
                {2023 - i} 年
              </option>
            ))}
          </Select>
        )}
        <Select
          className="col-span-2 sm:col-span-4"
          aria-label="考点筛选"
          value={code}
          onChange={(e) => {
            setCode(e.target.value)
            setOffset(0)
          }}
        >
          <option value="">
            全部考点
            {nodeStats
              ? `（已映射 ${nodeStats.mapped_nodes} 个考点 · 共 ${nodeStats.total.toLocaleString()} 题 · 精选有解析 ${nodeStats.clean_solved.toLocaleString()} 题）`
              : ''}
          </option>
          {scopeCatalog.map((kp) => {
            const st = nodeStats?.by_code?.[kp.code]
            return (
              <option key={kp.code} value={kp.code}>
                {kp.code} · {kp.name}
                {st ? `（${st.total} 题 · ${st.solved} 有解析）` : '（0 题 · 可关键词检索）'}
              </option>
            )
          })}
        </Select>
        <Input
          className="col-span-2"
          aria-label="搜索网络题"
          value={q}
          maxLength={80}
          placeholder="题名、题干、选项、考点编码或题号"
          onChange={(e) => setQ(e.target.value)}
        />
        <Select
          className="col-span-2"
          aria-label="题目来源"
          value={source}
          onChange={(e) => setSource(e.target.value)}
        >
          <option value="">全部来源</option>
          {['理析原创', 'K12', 'ARC-ZH', 'GAOKAO-Bench', 'GAOKAO-MM', 'C-MHChem', 'CMID'].map((v) => (
            <option key={v} value={v}>
              {v}
              {v === 'GAOKAO-MM' ? ' · 带图' : v === 'ARC-ZH' ? ' · 科学译题' : ''}
              {data ? ' · ' + (data.counts[v] || 0) + ' 题' : ''}
            </option>
          ))}
        </Select>
        <label className="col-span-2 flex items-center gap-2 text-sm text-slate-700 cursor-pointer">
          <Input type="checkbox" checked={solved} onChange={(e) => setSolved(e.target.checked)} />
          只看有解析
        </label>
        {subject !== 'math' && (
          <Button
            className="col-span-2"
            size="sm"
            variant={kind === 'essay_multi_part' ? 'primary' : 'secondary'}
            onClick={() => {
              const show = kind !== 'essay_multi_part'
              reset()
              if (show) setKind('essay_multi_part')
            }}
          >
            {kind === 'essay_multi_part' ? '返回全部题型' : '三问压轴题 · 含评分细则'}
          </Button>
        )}
      </div>
      <p className="text-xs leading-5 text-slate-600">
        {code && data && data.total === 0 && (
          <span className="mb-1.5 flex flex-wrap items-center gap-2 rounded-lg border border-amber-200 bg-amber-50/80 px-2.5 py-1.5 text-amber-900">
            <span>当前精确考点 {code} 在本地外部题包中暂无直接标注题。</span>
            <Button
              size="sm"
              variant="glass"
              type="button"
              onClick={() => {
                const kp = scopeCatalog.find((k) => k.code === code)
                setCode('')
                setOffset(0)
                if (kp) setQ(kp.name.split(/[、，,与及]/)[0].slice(0, 12))
              }}
            >
              按考点名称关键词模糊查找
            </Button>
          </span>
        )}
        {juniorEssay && (
          <span className="block text-teal-800">每道母题只计一次。标有“专项变式”的题可换数据，也可按组号复用。</span>
        )}
        {compatible
          ? (paper.mode === 'draft' ? '加入我的草稿 · ' : '加入后学生可见 · ') +
            paper.name +
            ' · ' +
            paper.items.length +
            ' / 60 题 · ' +
            paper.total +
            ' 分'
          : '当前可浏览核题。请打开同学段、同科目且尚未提交的试卷后再加入。'}
      </p>
      {error ? (
        <p role="alert">{error}</p>
      ) : !data ? (
        <p role="status">正在查找题目…</p>
      ) : (
        <>
          <div className="flex flex-wrap items-center justify-between gap-2 border-y border-slate-200 py-2 text-xs">
            <span role="status">
              匹配 <b>{data.total}</b> 题 · 全库 {data.size} 题
            </span>
            <div className="flex items-center gap-2">
              <Button size="sm" disabled={!offset} onClick={() => setOffset(offset - limit)}>
                上一页
              </Button>
              <form
                className="flex items-center gap-1"
                onSubmit={(e) => {
                  e.preventDefault()
                  const page = Number(new FormData(e.currentTarget).get('page'))
                  if (page >= 1 && page <= Math.ceil(data.total / limit) && Number.isInteger(page))
                    setOffset((page - 1) * limit)
                }}
              >
                <input
                  key={offset}
                  aria-label="跳转页码"
                  className="w-14 h-8 rounded-full border border-slate-300 bg-white/85 px-2 text-center tabular-nums"
                  name="page"
                  inputMode="numeric"
                  required
                  pattern="[0-9]+"
                  defaultValue={offset / limit + 1}
                />
                / {Math.max(1, Math.ceil(data.total / limit))}
                <Button size="sm" variant="ghost" type="submit">
                  跳转
                </Button>
              </form>
              <Button
                size="sm"
                disabled={offset + limit >= data.total}
                onClick={() => setOffset(offset + limit)}
              >
                下一页
              </Button>
            </div>
          </div>
          {!data.total && (
            <EmptyState
              title="没有匹配题目"
              description="请调整关键词、题源、学段或年份。三问压轴题请选理化生并清除年份筛选。"
            />
          )}
          {data.items.map((row) => (
            <Review key={row.id} {...props} row={row} info={data.sources[row.source]} canAdd={!!compatible} />
          ))}
        </>
      )}
    </div>
  )
}

function Review({
  row: initial,
  info,
  paper,
  catalog,
  insert,
  canAdd,
  busy,
}: Props & {
  row: Row
  info: Results['sources'][string]
  canAdd: boolean
}) {
  const [row, setRow] = useState(initial)
  const [loading, setLoading] = useState(false)
  const [group, setGroup] = useState(String(initial.variant || 1))
  const [node, choose] = useState<number>()
  const [answer, setAnswer] = useState(row.key)
  const [points, setPoints] = useState(String(row.points || 5))
  const parts = row.sub_questions
  const minimum = parts?.length || 1
  const [error, setError] = useState('')
  const nodeId = node ?? catalog.find((n) => n.code === row.code)?.id
  const added = paper?.items.some((it) => it.external_id === row.id || (parts && it.stem === row.stem))
  async function switchGroup(n: number) {
    if (loading || busy || !row.variant_count || !Number.isInteger(n) || n < 1 || n > row.variant_count) return
    setError('')
    setLoading(true)
    try {
      const next = await request<Row>(`/api/v1/open-bank/junior/${row.code}?variant=${n}`)
      setRow(next)
      setGroup(String(next.variant))
    } catch (e) {
      setError((e as Error).message)
      setGroup(String(row.variant))
    } finally {
      setLoading(false)
    }
  }
  async function add() {
    setError('')
    try {
      await insert({
        node_id: nodeId,
        external_id: row.id,
        reviewed_key: answer,
        confirmed: true,
        points: Number(points),
      })
    } catch (e) {
      setError((e as Error).message)
    }
  }
  return (
    <article className="min-w-0 space-y-2 rounded-xl border border-slate-200 p-3 text-sm leading-6 sm:p-4">
      <div className="flex flex-wrap items-center gap-x-3 text-xs leading-5 text-slate-500">
        <b className="text-teal-800">{types[row.question_kind]}</b>
        {row.year && (
          <span>
            {row.year} {row.paper}
          </span>
        )}
        {row.code && <span>{row.code}</span>}
        {info[1] ? (
          <a
            className="break-all underline underline-offset-2"
            href={info[1]}
            target="_blank"
            rel="noreferrer"
          >
            {row.id}
          </a>
        ) : null}
        {row.solution && !parts && <b className="text-teal-700">有解析</b>}
        {info[0]} · {info[2]}
      </div>
      {row.case_title && !row.variant_count && (
        <h4 className="font-semibold text-slate-900">{row.case_title}</h4>
      )}
      {row.variant_count && row.variant && (
        <div className="flex flex-wrap items-center gap-2 rounded-lg bg-slate-50 px-3 py-2">
          <div className="mr-auto">
            <strong className="block text-slate-900">{row.case_title}</strong>
            <span className="text-xs text-slate-600" aria-live="polite">
              专项变式 · 第 {row.variant} / {row.variant_count} 组
            </span>
          </div>
          <form className="flex items-center gap-1" onSubmit={(e) => {
            e.preventDefault()
            void switchGroup(Number(group))
          }}>
            <Input aria-label="数据组号" className="w-20" type="number" min={1} max={row.variant_count}
              value={group} onChange={(e) => setGroup(e.target.value)} required />
            <Button size="sm" type="submit" disabled={busy || loading || Number(group) === row.variant}>定位</Button>
          </form>
          <Button size="sm" disabled={busy || loading} onClick={() => switchGroup(row.variant! % row.variant_count! + 1)}>
            {loading ? '切换中…' : '换组数据'}
          </Button>
        </div>
      )}
      <MathText text={row.stem} />
      {parts?.map((s) => (
        <div className="break-words" key={s.label}>
          {s.label} <MathText text={s.prompt} />{' '}
          <span className="text-xs text-slate-500">（{s.points} 分）</span>
        </div>
      ))}
      {row.png && (
        <img
          alt="题目原图"
          className="mx-auto max-h-64 max-w-full object-contain"
          src={'data:image/png;base64,' + row.png}
        />
      )}
      <div className="grid gap-x-4 sm:grid-cols-2">
        {row.choices.map((opt, i) => (
          <div key={i} className="min-w-0 overflow-x-auto">
            {'ABCD'[i]}. <MathText text={opt} />
          </div>
        ))}
      </div>
      {added ? (
        <b role="status" className="text-teal-700">
          已加入当前试卷
        </b>
      ) : (
        <details className="rounded-lg bg-slate-50 px-3 py-2">
          <summary className="cursor-pointer font-medium text-teal-800">查看并核对答案</summary>
          {parts ? (
            <>
              <p className="mt-2 text-xs text-slate-500">
                教师阅卷 · 以下为原始配分，调分后按比例分配至各小问
              </p>
              {parts.map((s, i) => (
                <div key={s.label} className="mt-3 space-y-1 break-words">
                  <b>
                    {s.label} {s.answer}
                  </b>
                  <div>
                    <MathText text={row.solution?.split('\n')[i]?.replace(/^\(\d+\) /, '') || ''} />
                  </div>
                  <p className="text-xs text-teal-800">
                    {s.rubric.map((r) => r.name + ' ' + r.points + ' 分').join(' · ')}
                  </p>
                </div>
              ))}
            </>
          ) : (
            <>
              <p className="mt-2 text-xs leading-5">
                {row.source === 'CMID' ? '模型参考答案' : '题源参考答案'} {row.key} ·{' '}
                {row.source === 'ARC-ZH'
                  ? '科学基础拓展题，机器翻译。请核对译文、答案和所选考点。'
                  : row.source === '理析原创'
                    ? '请核对题意、答案和所选考点。'
                    : '学段和考点由规则匹配，请确认题意完整、答案正确及使用权限。'}
              </p>
              {row.solution && (
                <p className="mt-2 break-words">
                  {answer.trim().toUpperCase() === row.key ? (
                    <MathText text={row.solution} />
                  ) : (
                    '已修改答案，入卷时将移除原解析。'
                  )}
                </p>
              )}
            </>
          )}
          {canAdd && (
            <div className="mt-3 grid grid-cols-2 items-end gap-2 sm:grid-cols-6">
              <label className="col-span-2 sm:col-span-4">
                知识点
                <Select className="w-full" value={nodeId || ''} onChange={(e) => choose(+e.target.value)}>
                  <option value="">选择对应知识点</option>
                  {catalog.map((n) => (
                    <option value={n.id} key={n.id}>
                      {n.code} · {n.name}
                    </option>
                  ))}
                </Select>
              </label>
              {!parts && (
                <label>
                  核定答案
                  <Input
                    value={answer}
                    maxLength={22}
                    onChange={(e) => setAnswer(e.target.value.toUpperCase())}
                  />
                </label>
              )}
              <label className={parts ? 'col-span-2' : ''}>
                分值
                <Input
                  type="number"
                  min={minimum}
                  max={100}
                  value={points}
                  onChange={(e) => setPoints(e.target.value)}
                />
              </label>
              <Button
                className="col-span-2 sm:col-span-6"
                size="sm"
                variant="primary"
                disabled={
                  busy ||
                  loading ||
                  !nodeId ||
                  (!parts && !answer) ||
                  !Number.isInteger(+points) ||
                  +points < minimum ||
                  +points > 100 ||
                  (paper?.items.length || 0) >= 60
                }
                onClick={add}
              >
                已核对，加入当前试卷
              </Button>
            </div>
          )}

        </details>
      )}
      {error && <p role="alert" className="text-red-700">{error}</p>}
    </article>
  )
}
