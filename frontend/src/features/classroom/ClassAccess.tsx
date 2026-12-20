import { Button, Hint, Input, Select } from '../../components/ui'
import { SUBJECT_META } from '../../types'

import { subjects } from '../shared/Subjects'
import type { useRoster } from './useRoster'
export function ClassAccess(model: ReturnType<typeof useRoster>) {
  const {
    classes,
    family,
    setClass,
    teacher,
    account,
    scope,
    change,
    grants,
    grant,
    setConfirmState,
    st,
    cls,
    run,
    base,
  } = model

  return (
    <>
      {!family && cls && (
        <>
          <div className="flex flex-wrap items-center gap-2.5 border-t border-slate-100 pt-4">
            <Select aria-label="目标班级" value={cls.id} onChange={(e) => setClass(+e.target.value)}>
              {classes.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name} · {c.grade_label}
                </option>
              ))}
            </Select>
            {st && cls.id !== st.classroom_id && (
              <Button
                variant="secondary"
                type="button"
                onClick={() =>
                  setConfirmState({
                    title: '确认学生转班',
                    body: `确认将「${st.name}」转入「${cls.name}」？历史试卷与诊断数据将保留。`,
                    onConfirm: () => run(base + '/enrollment', { status: 'active', classroom_id: cls.id }),
                  })
                }
              >
                转入该班
              </Button>
            )}
            <Button
              variant="secondary"
              type="button"
              onClick={() =>
                setConfirmState({
                  title: '确认全班升年级',
                  body: `确认将「${cls.name}」所有在读学生整体升一级？`,
                  onConfirm: () => run('/classrooms/' + cls.id + '/promote', undefined, 'POST'),
                })
              }
            >
              全班升年级
            </Button>
            <label className="text-teal-700 font-medium cursor-pointer">
              导入 Excel
              <Input
                className="hidden"
                type="file"
                accept=".xlsx"
                onChange={(e) => {
                  const f = e.target.files?.[0]
                  if (!f) return
                  const d = new FormData()
                  d.append('file', f)
                  run('/classrooms/' + cls.id + '/import', d, 'POST')
                  e.target.value = ''
                }}
              />
            </label>
            <Hint>首行依次为「姓名」「学号」</Hint>
          </div>
          <details>
            <summary>设置任课老师与科目</summary>
            <div className="flex flex-wrap items-center gap-2.5 mt-3">
              <Input
                value={teacher}
                onChange={(e) => account(e.target.value)}
                placeholder="已注册的老师账号"
              />
              <Select aria-label="授权范围" value={scope} onChange={(e) => change(e.target.value)}>
                <option value="classroom">{cls.name}</option>
                {st && <option value="student">{st.name}</option>}
              </Select>
              {subjects.map((s) => (
                <label key={s}>
                  <Input
                    type="checkbox"
                    checked={grants.includes(s)}
                    onChange={(e) => grant(e.target.checked ? [...grants, s] : grants.filter((g) => g !== s))}
                  />{' '}
                  {SUBJECT_META[s].label}
                </label>
              ))}
              <Button
                variant="secondary"
                type="button"
                disabled={!teacher}
                onClick={() =>
                  setConfirmState({
                    title: '确认更新任课授权',
                    body: `将覆盖账号「${teacher}」在该范围的原授权，未勾选的科目会被取消。是否继续？`,
                    onConfirm: () =>
                      run('/assignments', {
                        account: teacher,
                        scope,
                        target_id: scope === 'student' ? st.id : cls.id,
                        subjects: grants,
                      }),
                  })
                }
              >
                更新授权
              </Button>
            </div>
          </details>
        </>
      )}
    </>
  )
}
