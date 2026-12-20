import { Component, lazy, Suspense, useEffect, useState, type ReactNode } from 'react'
import { Button, Card, Skeleton } from './components/ui'
import { api, getStoredToken, setStoredTenantId, setStoredToken } from './lib/api'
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

  useEffect(() => {
    const token = getStoredToken()
    if (!token) {
      setBooting(false)
      return
    }
    api
      .me()
      .then((u) => {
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
      .catch(() => {
        setStoredToken(null)
        setStoredTenantId(null)
      })
      .finally(() => setBooting(false))
  }, [])

  const handleLogout = () => {
    sessionStorage.removeItem('portal')
    setStoredToken(null)
    setStoredTenantId(null)
    setUser(null)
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
