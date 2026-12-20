import { Button, Card, ConfirmDialog, Input, Modal, Notice } from '../../components/ui'

import { ClassAccess } from './ClassAccess'
import { StudentAccess } from './StudentAccess'
import { useRoster } from './useRoster'
export function RosterTools(props: Parameters<typeof useRoster>[0]) {
  const model = useRoster(props)
  const {
    family,
    claims,
    msg,
    corrOpen,
    setCorrOpen,
    corrName,
    setCorrName,
    corrNo,
    setCorrNo,
    confirmState,
    setConfirmState,
    all,
    st,
    run,
  } = model
  return (
    <Card>
      <h2>{family ? '学习码与跨空间授权' : '学生身份与在读管理'}</h2>
      {claims.map((c) => (
        <div
          key={c.id}
          className="flex flex-wrap items-center gap-2.5 rounded-lg bg-slate-50 text-sm text-slate-700 p-3.5"
        >
          {all.find((s) => s.id === c.student)?.name} 家长申请更正为 {c.name} · {c.student_no}
          <Button variant="secondary" onClick={() => run('/claims/' + c.id + '?approve=true')}>
            通过
          </Button>
          <Button variant="secondary" onClick={() => run('/claims/' + c.id + '?approve=false')}>
            驳回
          </Button>
        </div>
      ))}
      <StudentAccess {...model} />
      <ClassAccess {...model} />
      <Notice message={msg} />
      <Modal
        open={corrOpen}
        title="申请更正学生姓名或学号"
        description="提交后由任课老师在档案页一键审核生效。"
        onClose={() => setCorrOpen(false)}
      >
        <form
          className="space-y-3"
          onSubmit={(e) => {
            e.preventDefault()
            if (!st || !corrName.trim() || !corrNo.trim()) return
            run('/family/corrections/' + st.id, { name: corrName.trim(), student_no: corrNo.trim() }, 'POST')
            setCorrOpen(false)
          }}
        >
          <label className="block text-xs font-medium text-slate-600">
            正确姓名
            <Input
              required
              value={corrName}
              onChange={(e) => setCorrName(e.target.value)}
              className="mt-1 w-full text-sm"
            />
          </label>
          <label className="block text-xs font-medium text-slate-600">
            校内学号
            <Input
              required
              value={corrNo}
              onChange={(e) => setCorrNo(e.target.value)}
              className="mt-1 w-full text-sm"
            />
          </label>
          <div className="flex justify-end gap-2">
            <Button variant="secondary" type="button" onClick={() => setCorrOpen(false)}>
              取消
            </Button>
            <Button variant="primary" type="submit" disabled={!corrName.trim() || !corrNo.trim()}>
              提交更正申请
            </Button>
          </div>
        </form>
      </Modal>
      <ConfirmDialog
        state={confirmState && { ...confirmState, message: confirmState.body }}
        onClose={() => setConfirmState(null)}
      />
    </Card>
  )
}
