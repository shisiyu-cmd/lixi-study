import { Component, lazy, Suspense, useEffect, useState, type ReactNode } from 'react'
import { Button, Card, Skeleton } from './components/ui'
import { api, ApiError, getStoredToken, setStoredTenantId, setStoredToken } from './lib/api'
import { AuthScreen } from './pages/AuthScreen'
import type { UserProfile } from './types'
const StudentApp = lazy(() => import('./pages/StudentApp').then((m) => ({ default: m.StudentApp })))
const ParentApp = lazy(() => import('./pages/ParentApp').then((m) => ({ default: m.ParentApp })))
const TeacherApp = lazy(() => import('./pages/TeacherApp').then((m) => ({ default: m.TeacherApp })))

class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }
  static getDerivedStateFromError() {
    return { failed: true }
  }
  render() {
    if (this.state.failed) {
      return (
        <div className="min-h-screen flex items-center justify-center p-6 bg-[var(--bg-canvas)]">
          <Card className="max-w-md w-full text-center">
            <h2>页面加载遇到意外问题</h2>
            <p className="text-xs text-slate-500">可能是网络波动或新版本资源更新导致，请刷新后重试。</p>
            <div>
              <Button variant="primary" onClick={() => window.location.reload()}>
                重新加载
              </Button>
            </div>
          </Card>
        </div>
      )
    }
    return this.props.children
  }
}

export function App() {
  return (
    <ErrorBoundary>
      <Suspense
        fallback={
          <div className="p-6 max-w-5xl mx-auto">
            <Skeleton rows={6} />
          </div>
        }
      >
        <Session />
      </Suspense>
    </ErrorBoundary>
  )
}

function Session() {
  const [user, setUser] = useState<UserProfile | null>(null)
  const [portal, change] = useState<UserProfile['default_portal']>('teacher')
  const setPortal = (p: UserProfile['default_portal']) => {
    sessionStorage.portal = p
    change(p)
  }
  const [booting, setBooting] = useState(true)
  const [unavailable, setUnavailable] = useState(false)
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const token = getStoredToken()
    if (!token) {
      setBooting(false)
      return
    }
    let alive = true
    api
      .me()
      .then((u) => {
        if (!alive) return
        setUser(u)
        const hasTeacher = u.tenants.some((t) => t.role === 'owner' || t.role === 'teacher')
        setPortal(
          u.default_portal === 'student'
            ? 'student'
            : hasTeacher && sessionStorage.portal !== 'parent'
              ? 'teacher'
              : 'parent',
        )
      })
      .catch((e: unknown) => {
        if (!alive) return
        if (e instanceof ApiError && e.status === 401) {
          setStoredToken(null)
          setStoredTenantId(null)
          sessionStorage.removeItem('portal')
        } else {
          setUnavailable(true)
        }
      })
      .finally(() => { if (alive) setBooting(false) })
    return () => { alive = false }
  }, [attempt])

  const handleLogout = () => {
    sessionStorage.removeItem('portal')
    setStoredToken(null)
    setStoredTenantId(null)
    setUser(null)
    setUnavailable(false)
  }

  if (booting) {
    return (
      <div className="min-h-screen flex items-center justify-center text-sm text-slate-500">
        <div className="w-64">
          <Skeleton />
        </div>
      </div>
    )
  }

  if (unavailable) {
    return (
      <main className="grid min-h-screen place-items-center bg-slate-50 p-5">
        <Card className="max-w-sm space-y-4">
          <h1 className="font-semibold text-slate-900">暂时无法连接学习空间</h1>
          <p className="text-sm text-slate-600">已保留登录信息。连接恢复后，请重试验证身份。</p>
          <div className="flex gap-3">
            <Button onClick={() => { setBooting(true); setUnavailable(false); setAttempt((n) => n + 1) }}>重试</Button>
            <Button variant="ghost" onClick={handleLogout}>退出登录</Button>
          </div>
        </Card>
      </main>
    )
  }

  if (!user) {
    return (
      <AuthScreen
        onAuthed={(u, targetPortal) => {
          setUser(u)
          setPortal(targetPortal)
        }}
      />
    )
  }

  if (user.default_portal === 'student') return <StudentApp onLogout={handleLogout} />
  const hasTeacherRole = user.tenants.some((t) => t.role === 'owner' || t.role === 'teacher')

  if (portal === 'parent' || !hasTeacherRole) {
    return (
      <ParentApp
        user={user}
        onLogout={handleLogout}
        canSwitchToTeacher={hasTeacherRole}
        onSwitchToTeacher={() => setPortal('teacher')}
      />
    )
  }

  return (
    <TeacherApp user={user} onLogout={handleLogout} onSwitchToParentPreview={() => setPortal('parent')} />
  )
}

export default App
