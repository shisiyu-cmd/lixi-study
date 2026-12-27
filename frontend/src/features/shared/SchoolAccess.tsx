import { useState } from 'react'
import { Button, Card, Input } from '../../components/ui'
import { action } from '../../lib/api'
import { hasNativeWebView } from '../../desktop/bridge'

type Link = { origin: string; qr: string }

export function SchoolAccess() {
  const local = hasNativeWebView() || import.meta.env.MODE === 'desktop' || location.protocol !== 'https:'
  const [address, setAddress] = useState(local ? '' : location.origin)
  const [link, setLink] = useState<Link>()
  const [error, setError] = useState('')
  const [pending, setPending] = useState(false)

  async function connect() {
    setError('')
    setPending(true)
    setLink(undefined)
    try {
      const data = await action<Link>('/system/school-entry', { origin: address.trim() })
      if (new URL(data.origin).protocol !== 'https:') throw new Error('请输入学校的 HTTPS 地址')
      setLink(data)
    } catch (e) {
      setError(e instanceof Error ? e.message : '无法生成登录入口')
    } finally {
      setPending(false)
    }
  }

  return (
    <Card className="space-y-3">
      <h3 className="font-semibold text-slate-900">电脑与手机共用教学空间</h3>
      <p className="text-sm leading-6 text-slate-600">
        {local ? '本机数据只保存在这台电脑上。已部署学校服务时，请用电脑浏览器和手机登录同一学校地址。本机账号、学生资料和试卷不会自动上传。'
          : '在手机上扫码登录，选择同一教学空间。二维码只包含本校网址，其他人仍需使用自己的账号登录。'}
      </p>
      <div className="flex flex-wrap items-center gap-2">
        {local && <div className="w-full sm:max-w-sm"><Input type="url" aria-label="学校服务地址"
          value={address} disabled={pending} placeholder="https://school.example.edu"
          onChange={e => { setAddress(e.target.value); setLink(undefined); setError('') }} /></div>}
        <Button variant="secondary" loading={pending} disabled={!address.trim()} onClick={() => void connect()}>
          生成手机登录码
        </Button>
      </div>
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
      {link && (
        <div className="flex flex-wrap items-center gap-4">
          <img width="168" height="168" src={'data:image/png;base64,' + link.qr} alt="学校网页登录地址二维码" />
          <div className="space-y-2 text-sm">
            <p className="break-all text-slate-900">{link.origin}</p>
            <p className="text-slate-600">请核对学校提供的域名后再登录。</p>
            {local && <a className="font-semibold text-teal-800 underline underline-offset-4"
              rel="noopener noreferrer" target="_blank" href={link.origin}>在电脑浏览器打开学校服务</a>}
          </div>
        </div>
      )}
    </Card>
  )
}
