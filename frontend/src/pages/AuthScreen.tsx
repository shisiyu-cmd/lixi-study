import {
  ScanLine,
  ChartNoAxesCombined,
  NotebookPen,
  ArrowRight,
  BookOpen,
  CupSoda,
  Eye,
  EyeOff,
  GraduationCap,
  School,
  UsersRound,
} from 'lucide-react'
import { useState } from 'react'
import { SponsorMilkTeaModal } from '../components/SponsorMilkTeaModal'
import { Button, Input, Pressable, SegmentedControl, Select } from '../components/ui'

import { action, api, setStoredTenantId, setStoredToken } from '../lib/api'
import type { UserProfile } from '../types'
import './auth.css'

type Role = UserProfile['default_portal']
const roles = [
  ['teacher', '老师', School],
  ['student', '学生', GraduationCap],
  ['parent', '家长', UsersRound],
] as const
type Login = { access_token: string; user: UserProfile }

function Trajectory() {
  const [angle, setAngle] = useState(45)
  const rad = (angle * Math.PI) / 180,
    width = 480 * Math.sin(2 * rad),
    height = 240 * Math.sin(rad) ** 2
  const points = Array.from({ length: 11 }, (_, i) => ({
    x: 55 + (width * i) / 10,
    y: 302 - (4 * height * i * (10 - i)) / 100,
  }))
  return (
    <section className="trajectory">
      <div className="brand">
        <BookOpen size={29} /> 理析学情
      </div>
      <div className="trajectory-content">
        <h1>
          从一道错题，
          <br />
          看懂下一步怎么练。
        </h1>
        <p>复盘原卷，找到薄弱知识点，再做一组针对练习。</p>
        <svg viewBox="0 0 600 370" role="img" aria-label="可调节发射角的斜抛运动轨迹">
          <defs>
            <pattern id="paper" width="30" height="30" patternUnits="userSpaceOnUse" x="25" y="2">
              <path d="M30 0H0V30" fill="none" stroke="#99daca" opacity=".22" />
            </pattern>
            <linearGradient id="area" x2="0" y2="1">
              <stop stopColor="#68ead3" stopOpacity=".25" />
              <stop offset="1" stopColor="#68ead3" stopOpacity="0" />
            </linearGradient>
          </defs>
          <rect x="25" y="22" width="540" height="310" fill="url(#paper)" />
          <path d="M55 36V302H570 M50 43L55 35L60 43 M563 297L571 302L563 307" fill="none" stroke="#aadace" />
          <g fontSize="18" fill="#a9dbd4" fontFamily="Georgia" fontStyle="italic">
            <text x="34" y="43">
              y
            </text>
            <text x="570" y="325">
              x
            </text>
            <text x="34" y="325">
              O
            </text>
          </g>
          <path
            d={`M55 302q${width / 2} ${-2 * height} ${width} 0`}
            stroke="#70efd0"
            fill="url(#area)"
            strokeWidth="2.6"
          />
          <path d={`M${points[5].x} ${points[5].y}V302`} strokeDasharray="6 6" stroke="#bbf8e5" />
          {points.map(({ x, y }, i) => (
            <circle key={i} cx={x} cy={y} fill={i === 5 ? '#ffffff' : '#a6f6e2'} r={i === 5 ? 8 : 4} />
          ))}
          <text x={points[5].x + 16} y={points[5].y - 14} fontSize="18" fill="#bcfff5">
            最高点
          </text>
          <text x="380" y="52" fill="#b3ded3" fontSize="20" fontFamily="Georgia" fontStyle="italic">
            R = v₀² sin 2θ / g
          </text>
          <text x="112" y="288" fill="#e4fbef" fontSize="17">
            {angle}°
          </text>
        </svg>
        <div className="trajectory-data tabular-nums">
          <span>
            射程 R <strong>{(width / 12).toFixed(1)}</strong> m
          </span>
          <span>
            最大高度 H <strong>{(height / 12).toFixed(1)}</strong> m
          </span>
          <small>v₀ = 20 m/s　g = 10 m/s²</small>
        </div>
        <label>
          发射角{' '}
          <Input
            aria-label="抛射角度"
            type="range"
            min={15}
            max={75}
            value={angle}
            onChange={(e) => setAngle(+e.target.value)}
          />{' '}
          {angle}°
        </label>
      </div>
      <div className="auth-skills">
        <span>
          <ScanLine />
          拍卷复核
        </span>
        <span>
          <ChartNoAxesCombined />
          学情诊断
        </span>
        <span>
          <NotebookPen />
          变式练习
        </span>
      </div>
    </section>
  )
}

export function AuthScreen({ onAuthed }: { onAuthed: (user: UserProfile, role: Role) => void }) {
  const [role, setRole] = useState<Role>('teacher'),
    [signup, register] = useState(false),
    [show, see] = useState(false)
  const [busy, wait] = useState(false),
    [error, fail] = useState(''),
    [sidMode, toggle] = useState(true),
    [sponsorOpen, setSponsorOpen] = useState(false)
  const student = role === 'student',
    sid = student && (sidMode || signup)
  async function login(r: Role, f?: FormData) {
    if (busy) return
    wait(true)
    fail('')
    const data = Object.fromEntries(f || []) as Record<string, string>
    try {
      const result: Login = !f
        ? r === 'student'
          ? await action<Login>('/auth/study', { sid: 'SY826439', pin: '123456' })
          : await api.login(r + '@demo.com', '123456')
        : r === 'student' && sid
          ? await action<Login>(signup ? '/auth/independent' : '/auth/study', data)
          : signup && r !== 'student'
            ? await api.register({
                portal: r,
                phone_or_email: data.phone_or_email,
                full_name: data.full_name,
                password: data.password,
                tenant_type: data.tenant_type as 'school' | 'tutor',
              })
            : await api.login(data.phone_or_email, data.password)
      const teacher = result.user.tenants.find((t) => t.role === 'owner' || t.role === 'teacher')
      if ((r === 'teacher' && !teacher) || (r === 'student') !== (result.user.default_portal === 'student'))
        throw Error('请切换至该账号对应的身份')
      setStoredToken(result.access_token)
      setStoredTenantId(teacher?.id || null)
      onAuthed(result.user, r)
    } catch (e) {
      fail((e as Error).message)
    } finally {
      wait(false)
    }
  }
  return (
    <main className="auth">
      <Trajectory />
      <div className="entry">
        <div className="brand lg:hidden">
          <BookOpen />
          理析学情
        </div>
        <form
          onSubmit={(e) => {
            e.preventDefault()
            login(role, new FormData(e.currentTarget))
          }}
        >
          <h2>{signup ? (student ? '绑定独立账号' : '创建账号') : import.meta.env.MODE === 'desktop' ? '登录桌面版' : '欢迎回来'}</h2>
          <p>
            {signup
              ? student
                ? '使用老师或家长提供的学习码验证身份。'
                : '填写资料，开始使用理析学情。'
              : import.meta.env.MODE === 'desktop'
                ? student
                  ? '使用本机老师或家长提供的学生编号和学习码。'
                  : '首次使用请注册本机账号。学情数据保存在这台电脑上。'
                : '选择身份，登录理析学情。'}
          </p>
          <SegmentedControl
            label="登录身份"
            className="w-full my-5 role-picker"
            options={roles.map(([r, n, I]) => ({
              value: r,
              label: (
                <>
                  <I size={17} />
                  {n}
                </>
              ),
            }))}
            value={role}
            change={(r) => {
              setRole(r)
              register(false)
              fail('')
              toggle(true)
            }}
          />
          <div key={role + signup + sidMode} className="motion-enter">
            {signup && !student && (
              <label>
                姓名
                <Input name="full_name" required placeholder="输入姓名" />
              </label>
            )}
            {signup && role === 'teacher' && (
              <label>
                教学空间
                <Select name="tenant_type">
                  <option value="tutor">个人家教 / 小班</option>
                  <option value="school">学校班级</option>
                </Select>
              </label>
            )}
            {sid && (
              <>
                <label>
                  学生 SID
                  <Input name="sid" minLength={8} maxLength={8} placeholder="8 位学生编号" required />
                </label>
                <label>
                  学习码
                  <Input
                    name="pin"
                    type="password"
                    inputMode="numeric"
                    pattern="[0-9]{6}"
                    placeholder="6 位数字"
                    required
                  />
                </label>
              </>
            )}
            {(!sid || signup) && (
              <>
                <label>
                  手机号或邮箱
                  <Input
                    name="phone_or_email"
                    autoComplete="username"
                    required
                    placeholder="输入手机号或邮箱"
                  />
                </label>
                <label>
                  密码
                  <Input
                    type={show ? 'text' : 'password'}
                    name="password"
                    minLength={signup && student ? 8 : 6}
                    required
                    placeholder={signup && student ? '至少 8 位' : '输入密码'}
                    autoComplete={signup ? 'new-password' : 'current-password'}
                  />
                  <Pressable
                    type="button"
                    className="eye"
                    aria-label="切换密码显示"
                    onClick={() => see(!show)}
                  >
                    {show ? <EyeOff size={18} /> : <Eye size={18} />}
                  </Pressable>
                </label>
              </>
            )}
          </div>
          {student && !signup && (
            <Button variant="ghost" size="sm" type="button" onClick={() => toggle(!sidMode)}>
              {sidMode ? '用独立账号登录' : '用 SID 和学习码登录'}
            </Button>
          )}
          {error && <p role="alert">{error}</p>}
          <Button variant="primary" loading={busy} size="lg" className="w-full">
            {busy ? '正在验证…' : signup ? (student ? '验证并绑定' : '注册并登录') : '登录'}{' '}
            <ArrowRight size={18} />
          </Button>
          <div className="text-center text-sm text-slate-500 mt-5">
            {signup ? '已有账号？' : student ? '想用手机号或邮箱登录？' : '还没有账号？'}{' '}
            <Button
              variant="ghost"
              size="sm"
              type="button"
              onClick={() => {
                register(!signup)
                fail('')
              }}
            >
              {signup ? '返回登录' : student ? '绑定账号' : '立即注册'}
            </Button>
          </div>
          <div className="text-center mt-4 pt-3 border-t border-slate-200/70">
            <button
              type="button"
              onClick={() => setSponsorOpen(true)}
              className="inline-flex items-center gap-1.5 text-xs font-medium text-amber-700 hover:text-amber-900 px-3 py-1.5 rounded-full hover:bg-amber-50/90 transition-colors"
            >
              <CupSoda className="w-3.5 h-3.5 text-amber-600" />
              <span>开源免费 · 请开发者喝杯奶茶</span>
            </button>
          </div>
          {import.meta.env.DEV && (
            <div className="try">
              <span>体验演示空间</span>
              <div>
                {roles.map(([r, n, I]) => (
                  <Button key={r} type="button" disabled={busy} onClick={() => login(r)}>
                    <I size={16} /> {n}端
                  </Button>
                ))}
              </div>
            </div>
          )}
        </form>
      </div>
      <SponsorMilkTeaModal open={sponsorOpen} onClose={() => setSponsorOpen(false)} />
    </main>
  )
}
