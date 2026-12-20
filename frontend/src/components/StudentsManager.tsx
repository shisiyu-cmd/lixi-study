import { Check, Copy, Plus, School, UserPlus, Users } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api } from '../lib/api'
import { STAGE_LABELS, type Classroom, type StageType, type Student, type SubjectType } from '../types'
import { Button, Card, DataTable, Hint, Input, Pressable, Select } from './ui'

interface Props {
  admin: boolean
  classrooms: Classroom[]
  students: Student[]
  onRefresh: () => void
  onOpenStudentReport: (studentId: number, subject: SubjectType) => void
}

const JUNIOR_GRADES = ['初一', '初二', '初三']
const SENIOR_GRADES = ['高一', '高二', '高三']

export function StudentsManager({ admin, classrooms, students, onRefresh, onOpenStudentReport }: Props) {
  const [clsName, setClsName] = useState('')
  const [clsStage, setClsStage] = useState<StageType>('senior')
  const [clsGrade, setClsGrade] = useState('高二')
  const [clsMode, setClsMode] = useState<'tutor_group' | 'school_class'>('school_class')

  const [stuName, setStuName] = useState('')
  const [stuNo, setStuNo] = useState('')
  const [stuClassroomId, setStuClassroomId] = useState<string>(classrooms[0] ? String(classrooms[0].id) : '')
  const [stuStage, setStuStage] = useState<StageType>('senior')
  const [stuGrade, setStuGrade] = useState('高二')
  const [stuNotes, setStuNotes] = useState('')

  const [copiedCode, setCopiedCode] = useState<string | null>(null)
  const [msg, setMsg] = useState<string | null>(null)
  const [joinCodes, setJoinCodes] = useState<Record<number, string>>({})
  const [joinReqs, setJoinReqs] = useState<
    {
      id: number
      classroom_id: number
      classroom_name: string
      student_name: string
      student_no?: string
      status: string
    }[]
  >([])

  useEffect(() => {
    api
      .listClassJoinRequests()
      .then(setJoinReqs)
      .catch(() => {})
    classrooms.forEach((c) => {
      api
        .getClassroomJoinCode(c.id)
        .then((res) => setJoinCodes((prev) => ({ ...prev, [c.id]: res.join_code })))
        .catch(() => {})
    })
  }, [classrooms])

  const decideJoin = async (reqId: number, approve: boolean) => {
    try {
      const res = await api.reviewClassJoinRequest(reqId, approve)
      setJoinReqs((prev) => prev.filter((r) => r.id !== reqId))
      setMsg(approve ? `已批准入班并分配 SID：${res.sid || ''}` : '已驳回入班申请')
      onRefresh()
    } catch (e) {
      setMsg(e instanceof Error ? e.message : '审批失败')
    }
  }

  const handleCreateClassroom = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!clsName.trim()) return
    await api.createClassroom({
      name: clsName.trim(),
      stage: clsStage,
      grade_label: clsGrade,
      mode: clsMode,
    })
    setClsName('')
    setMsg('班级/教学组已创建')
    onRefresh()
  }

  const handleCreateStudent = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!stuName.trim()) return
    const created = await api.createStudent({
      name: stuName.trim(),
      student_no: stuNo.trim() || undefined,
      classroom_id: stuClassroomId ? Number(stuClassroomId) : null,
      stage: stuStage,
      grade_label: stuGrade,
      notes: stuNotes.trim() || undefined,
    })
    setStuName('')
    setStuNo('')
    setStuNotes('')
    setMsg(`已建档：${created.name}，家长专属绑定码：${created.bind_code}`)
    onRefresh()
  }

  const copyCode = (code: string) => {
    navigator.clipboard?.writeText(code)
    setCopiedCode(code)
    setTimeout(() => setCopiedCode(null), 1800)
  }

  return (
    <div className="space-y-5">
      {msg && (
        <div className="text-xs text-emerald-800 bg-emerald-50 border border-emerald-200 rounded-lg px-3.5 py-2.5">
          {msg}
        </div>
      )}

      {admin && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {/* Create Classroom / Tutor Group */}
          <form
            onSubmit={(e) => handleCreateClassroom(e).catch((e) => setMsg(e.message))}
            className="bg-white border border-slate-200 rounded-xl p-5 space-y-3"
          >
            <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
              <School className="w-4 h-4 text-slate-600" />
              新建班级 / 1对1家教分组
            </div>
            <div className="grid grid-cols-2 gap-2.5">
              <Input
                type="text"
                value={clsName}
                onChange={(e) => setClsName(e.target.value)}
                placeholder="如：高一(2)班 / 初三数学冲刺组"
                className="col-span-2 text-sm"
              />
              <Select
                value={clsMode}
                onChange={(e) => setClsMode(e.target.value as 'tutor_group' | 'school_class')}
                className="text-sm"
              >
                <option value="school_class">学校整班</option>
                <option value="tutor_group">家教 1对1 / 小班组</option>
              </Select>
              <div className="grid grid-cols-2 gap-2">
                <Select
                  value={clsStage}
                  onChange={(e) => {
                    const st = e.target.value as StageType
                    setClsStage(st)
                    setClsGrade(st === 'junior' ? '初三' : '高二')
                  }}
                  className="text-sm"
                >
                  <option value="junior">初中</option>
                  <option value="senior">高中</option>
                </Select>
                <Select value={clsGrade} onChange={(e) => setClsGrade(e.target.value)} className="text-sm">
                  {(clsStage === 'junior' ? JUNIOR_GRADES : SENIOR_GRADES).map((g) => (
                    <option key={g} value={g}>
                      {g}
                    </option>
                  ))}
                </Select>
              </div>
            </div>
            <Button variant="primary" size="sm" type="submit">
              <Plus className="w-3.5 h-3.5" />
              创建分组/班级
            </Button>
          </form>

          {/* Create Student */}
          <form
            onSubmit={(e) => handleCreateStudent(e).catch((e) => setMsg(e.message))}
            className="bg-white border border-slate-200 rounded-xl p-5 space-y-3"
          >
            <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
              <UserPlus className="w-4 h-4 text-slate-600" />
              添加学生档案（自动生成家长绑定码）
            </div>
            <div className="grid grid-cols-2 gap-2.5">
              <Input
                type="text"
                value={stuName}
                onChange={(e) => setStuName(e.target.value)}
                placeholder="学生姓名"
                className="text-sm"
              />
              <Input
                type="text"
                value={stuNo}
                onChange={(e) => setStuNo(e.target.value)}
                placeholder="学号（选填，供后续扫卡识别）"
                className="text-sm"
              />
              <Select
                value={stuClassroomId}
                onChange={(e) => setStuClassroomId(e.target.value)}
                className="text-sm"
              >
                <option value="">暂不分组</option>
                {classrooms.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </Select>
              <div className="grid grid-cols-2 gap-2">
                <Select
                  value={stuStage}
                  onChange={(e) => {
                    const st = e.target.value as StageType
                    setStuStage(st)
                    setStuGrade(st === 'junior' ? '初三' : '高二')
                  }}
                  className="text-sm"
                >
                  <option value="junior">初中</option>
                  <option value="senior">高中</option>
                </Select>
                <Select value={stuGrade} onChange={(e) => setStuGrade(e.target.value)} className="text-sm">
                  {(stuStage === 'junior' ? JUNIOR_GRADES : SENIOR_GRADES).map((g) => (
                    <option key={g} value={g}>
                      {g}
                    </option>
                  ))}
                </Select>
              </div>
            </div>
            <Button variant="primary" size="sm" type="submit">
              <Plus className="w-3.5 h-3.5" />
              添加学生并生成绑定码
            </Button>
          </form>
        </div>
      )}

      {/* Class Join Codes & Pending Self-Join Approvals */}
      {classrooms.length > 0 && (
        <Card className="block p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="text-xs font-semibold text-slate-800 flex items-center gap-1.5">
              <School className="w-4 h-4 text-teal-700" />
              班级码自助入班（学生/家长凭班码申请，老师一键审批）
            </div>
            <div className="flex flex-wrap gap-2">
              {classrooms.map((c) => {
                const jc = joinCodes[c.id]
                return jc ? (
                  <Button variant="secondary" size="sm" key={c.id} type="button" onClick={() => copyCode(jc)}>
                    <span>{c.name}</span>
                    <code className="font-mono font-bold text-teal-800">{jc}</code>
                    {copiedCode === jc ? (
                      <Check className="w-3 h-3 text-emerald-600" />
                    ) : (
                      <Copy className="w-3 h-3 text-slate-400" />
                    )}
                  </Button>
                ) : null
              })}
            </div>
          </div>
          {joinReqs.length > 0 && (
            <div className="border-t border-slate-100 pt-2.5 space-y-2">
              <div className="text-xs font-medium text-sky-800">待审批入班申请（{joinReqs.length}）</div>
              {joinReqs.map((r) => (
                <div
                  key={r.id}
                  className="flex flex-wrap items-center justify-between gap-2 text-xs bg-sky-50/60 border border-sky-200 rounded-lg px-3 py-2"
                >
                  <span>
                    <strong>{r.student_name}</strong>
                    {r.student_no ? `（学号 ${r.student_no}）` : ''} 申请加入{' '}
                    <strong>{r.classroom_name}</strong>
                  </span>
                  <div className="flex items-center gap-2">
                    <Button variant="primary" type="button" onClick={() => decideJoin(r.id, true)}>
                      批准入班
                    </Button>
                    <Button variant="secondary" type="button" onClick={() => decideJoin(r.id, false)}>
                      驳回
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>
      )}

      {/* Students Table with Bind Codes */}
      <Card className="block overflow-hidden p-0">
        <div className="px-5 py-3.5 border-b border-slate-100 flex items-center justify-between">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
            <Users className="w-4 h-4 text-slate-600" />
            学生档案与家长绑定码
          </div>
          <span className="text-xs text-slate-500">家长在手机端输入绑定码即可关联孩子并上传试卷</span>
        </div>
        <div className="overflow-x-auto">
          <DataTable responsive className="w-full text-sm text-left">
            <thead className="bg-slate-50 text-xs text-slate-500">
              <tr>
                <th className="px-4 py-2.5 font-medium">学生</th>
                <th className="px-4 py-2.5 font-medium">学段 / 年级</th>
                <th className="px-4 py-2.5 font-medium">所属班级/分组</th>
                <th className="px-4 py-2.5 font-medium">家长绑定码</th>
                <th className="px-4 py-2.5 font-medium">已绑家长 / 卷数</th>
                <th className="px-4 py-2.5 font-medium text-right">诊断入口</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {students.map((st) => (
                <tr key={st.id} className="hover:bg-slate-50/70">
                  <td data-label="学生" className="px-4 py-3">
                    <div className="font-medium text-slate-900">{st.name}</div>
                    <Hint>SID {st.sid}</Hint>
                    {st.student_no && <div className="text-xs text-slate-400">学号：{st.student_no}</div>}
                  </td>
                  <td data-label="学段 / 年级" className="px-4 py-3 text-xs text-slate-600">
                    {STAGE_LABELS[st.stage]} · {st.grade_label}
                  </td>
                  <td data-label="所属班级/分组" className="px-4 py-3 text-xs text-slate-600">
                    {st.classroom_name || '—'}
                  </td>
                  <td data-label="家长绑定码" className="px-4 py-3">
                    <Pressable
                      onClick={() => copyCode(st.bind_code)}
                      className="inline-flex items-center gap-1.5 font-mono text-xs font-semibold px-2.5 py-1 rounded bg-slate-100 text-slate-800 hover:bg-slate-200"
                    >
                      {st.bind_code}
                      {copiedCode === st.bind_code ? (
                        <Check className="w-3.5 h-3.5 text-emerald-600" />
                      ) : (
                        <Copy className="w-3.5 h-3.5 text-slate-500" />
                      )}
                    </Pressable>
                  </td>
                  <td data-label="已绑家长 / 卷数" className="px-4 py-3 text-xs text-slate-600">
                    {st.parent_count} 位家长 · {st.submission_count} 份卷
                  </td>
                  <td data-label="诊断入口" className="px-4 py-3 text-right">
                    <Pressable
                      onClick={() =>
                        onOpenStudentReport(
                          st.id,
                          st.subjects.includes('physics') ? 'physics' : st.subjects[0],
                        )
                      }
                      className="text-xs font-medium text-blue-600 hover:text-blue-800"
                    >
                      查看学情报告 →
                    </Pressable>
                  </td>
                </tr>
              ))}
            </tbody>
          </DataTable>
        </div>
      </Card>
    </div>
  )
}
