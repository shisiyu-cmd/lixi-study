import { useState } from 'react'
import { Button, Input, Modal } from '../../components/ui'
import { action, download } from '../../lib/api'

import { useData } from '../shared/useData'
export function AccountCenter({ admin = false, logout }: { admin?: boolean; logout?: () => void }) {
  const [v, refresh] = useState(0),
    { data } = useData<string | null>('/account/closure', v)
  const [error, fail] = useState('')
  const [confirmClosure, setConfirmClosure] = useState(false)
  const [pendingHandoff, setPendingHandoff] = useState<Record<string, FormDataEntryValue> | null>(null)
  async function toggleClosure() {
    try {
      await action('/account/closure?cancel=' + Boolean(data), undefined, 'PUT')
      refresh(v + 1)
      setConfirmClosure(false)
    } catch (e) {
      fail((e as Error).message)
    }
  }
  async function executeHandoff() {
    if (!pendingHandoff) return
    try {
      await action('/account/handoff', pendingHandoff)
      setPendingHandoff(null)
      logout?.()
    } catch (e) {
      fail((e as Error).message)
      setPendingHandoff(null)
    }
  }
  return (
    <details className="rounded-xl bg-white border border-slate-200 p-5 text-sm space-y-4 no-print">
      <summary>账号与数据</summary>
      <div className="flex flex-wrap items-center gap-2.5 mt-3">
        <Button
          variant="secondary"
          onClick={() =>
            download('/account/export?archive=true', '理析个人数据.zip').catch((e) => fail(e.message))
          }
        >
          导出个人数据
        </Button>
        <Button
          variant="secondary"
          onClick={() => {
            if (data) toggleClosure()
            else setConfirmClosure(true)
          }}
        >
          {data ? '撤销注销申请' : '申请注销'}
        </Button>
      </div>
      {admin && (
        <details className="mt-4">
          <summary>教学空间交接</summary>
          <form
            className="space-y-3 mt-4"
            onSubmit={(e) => {
              e.preventDefault()
              setPendingHandoff(Object.fromEntries(new FormData(e.currentTarget)))
            }}
          >
            <label>
              接任老师账号
              <Input required name="account" />
            </label>
            <label>
              当前账号密码
              <Input required name="password" type="password" autoComplete="current-password" />
            </label>
            <Button variant="secondary">交接并退出</Button>
          </form>
        </details>
      )}
      {data && <p>预计于 {data.slice(0, 10)} 注销</p>}
      {error && <p role="alert">{error}</p>}
      <Modal
        open={confirmClosure}
        title="确认申请注销账号"
        description="提交后有 15 天冷静期，期满将解绑并注销账号，冷静期内可随时撤销。"
        onClose={() => setConfirmClosure(false)}
      >
        <div className="flex justify-end gap-2">
          <Button variant="secondary" type="button" onClick={() => setConfirmClosure(false)}>
            取消
          </Button>
          <Button variant="danger" type="button" onClick={toggleClosure}>
            确认提交注销申请
          </Button>
        </div>
      </Modal>
      <Modal
        open={Boolean(pendingHandoff)}
        title="确认交接教学空间"
        description="交接后，接任老师将获得本空间全部管理权限，你将退出当前管理身份。"
        onClose={() => setPendingHandoff(null)}
      >
        <div className="flex justify-end gap-2">
          <Button variant="secondary" type="button" onClick={() => setPendingHandoff(null)}>
            取消
          </Button>
          <Button variant="danger" type="button" onClick={executeHandoff}>
            确认交接并退出
          </Button>
        </div>
      </Modal>
    </details>
  )
}
