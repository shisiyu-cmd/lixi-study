import { Button, Hint, Input, Select } from '../../components/ui'
import { download } from '../../lib/api'
import { SUBJECT_META } from '../../types'

import { subjects } from '../shared/Subjects'
import type { useRoster } from './useRoster'
export function StudentAccess(model: ReturnType<typeof useRoster>) {
  const {
    family,
    pick,
    notice,
    pin,
    enter,
    shares,
    setCorrOpen,
    setCorrName,
    setCorrNo,
    setConfirmState,
    all,
    st,
    run,
    base,
  } = model

  return (
    <>
      {st && (
        <>
          <div className="flex flex-wrap items-center gap-2.5">
            <Select
              aria-label="选择档案"
              value={st.id}
              onChange={(e) => {
                pick(+e.target.value)
                notice('')
                enter('')
              }}
            >
              {all.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.status === 'active' ? '' : '[归档] '}
                  {s.name} · {s.classroom_name || s.grade_label}
                </option>
              ))}
            </Select>
            <strong>SID　{st.sid}</strong>
            <Button variant="ghost" size="sm" onClick={() => download(base + '/qr', st.sid + '.png')}>
              下载二维码
            </Button>
            {family && <Hint>{st.primary ? '主监护人 · 邀请码 ' + st.bind_code : '协同监护人'}</Hint>}
          </div>
          {st.status === 'active' && (!family || st.primary) && (
            <div className="flex flex-wrap items-center gap-2.5">
              <Input
                type="password"
                inputMode="numeric"
                placeholder="新的 6 位数字学习码"
                maxLength={6}
                value={pin}
                onChange={(e) => enter(e.target.value)}
              />
              <Button
                variant="primary"
                disabled={!/^[0-9]{6}$/.test(pin)}
                onClick={() => run(base + '/pin', { pin })}
              >
                {st.login_enabled ? '重置学习码' : '开通学生登录'}
              </Button>
              {!family && (
                <Button variant="secondary" onClick={() => run(base + '/enrollment', { status: 'paused' })}>
                  暂停并归档
                </Button>
              )}
            </div>
          )}
          {st.status !== 'active' && !family && (
            <Button variant="secondary" onClick={() => run(base + '/enrollment', { status: 'active' })}>
              恢复在读
            </Button>
          )}
          {family && st.primary && (
            <Button
              variant="ghost"
              size="sm"
              type="button"
              className="justify-self-start"
              onClick={() => {
                setCorrName(st.name)
                setCorrNo(st.student_no || '')
                setCorrOpen(true)
              }}
            >
              向老师申请更正姓名或学号
            </Button>
          )}
          {family &&
            st.primary &&
            all
              .filter(
                (s) => s.id !== st.id && s.name === st.name && s.grade_label === st.grade_label && s.primary,
              )
              .map((s) => (
                <div key={s.id} className="border-t border-slate-100 pt-4 space-y-2">
                  <p>
                    {s.classroom_name} · {s.sid}
                  </p>
                  {s.sid !== st.sid ? (
                    <Button
                      variant="ghost"
                      size="sm"
                      type="button"
                      onClick={() =>
                        setConfirmState({
                          title: '合并同名档案',
                          body: `确认是同一个孩子并保留主学习号 ${st.sid}？`,
                          onConfirm: () => run('/family/merge/' + st.id + '/' + s.id, undefined, 'POST'),
                        })
                      }
                    >
                      合并同名档案
                    </Button>
                  ) : (
                    <>
                      <Hint>允许该空间的任课老师查看当前档案的试卷</Hint>
                      <div className="flex flex-wrap items-center gap-2.5">
                        {subjects.map((sub) => {
                          const on = shares.some(
                            (x) => x.source_id === st.id && x.target_id === s.id && x.subject === sub,
                          )
                          return (
                            <label key={sub}>
                              <Input
                                type="checkbox"
                                checked={on}
                                onChange={() =>
                                  run('/family/shares/' + st.id + '/' + s.id + '/' + sub + '?enabled=' + !on)
                                }
                              />{' '}
                              {SUBJECT_META[sub].label}
                            </label>
                          )
                        })}
                      </div>
                    </>
                  )}
                </div>
              ))}
        </>
      )}
    </>
  )
}
