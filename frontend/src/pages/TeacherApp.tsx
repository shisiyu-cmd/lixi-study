import { StudentOverviewTable } from '../features/classroom/StudentOverviewTable'
import {
  Activity,
  AlertTriangle,
  BookOpen,
  Menu,
  ClipboardList,
  Cpu,
  CupSoda,
  FilePenLine,
  FileScan,
  FolderClock,
  GitBranch,
  LayoutDashboard,
  ListChecks,
  LogOut,
  PanelLeftClose,
  PanelLeftOpen,
  Smartphone,
  Users,
} from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { AboutModal, type AboutModalTab, type BuildInfoData } from '../desktop/AboutModal'
import { DesktopUpdaterCard } from '../desktop/DesktopUpdaterCard'
import {
  clearExportHistory,
  closePresentationWindow,
  hasNativeWebView,
  initDesktopBridge,
  onDesktopCommand,
  onDownloadState,
  onPresentationState,
  requestServiceRestart,
  syncEditorState,
  useDesktopShell,
  useExportHistory,
} from '../desktop/bridge'
import { CommandPalette } from '../desktop/CommandPalette'
import { useDesktopKeybindings, type DesktopCommand } from '../desktop/commands'
import { DataMaintenancePanel } from '../desktop/DataMaintenancePanel'
import { ExportHistoryModal } from '../desktop/ExportHistoryModal'
import { DesktopCloseGuardModal, useLeaveGuardSummary } from '../desktop/leaveGuard'
import { PresentationModal } from '../desktop/PresentationModal'
import { RecentDocsModal, type CheckpointRow } from '../desktop/RecentDocsModal'
import { SettingsMenu } from '../desktop/SettingsMenu'
import { StatusBar, type SaveIndicatorState } from '../desktop/StatusBar'
import { TaskCenterModal, type DesktopTaskRecord } from '../desktop/TaskCenterModal'
import { WorkspaceTabs } from '../desktop/WorkspaceTabs'
import { buildTabKey, useWorkspaceStore, type WorkspaceTab } from '../desktop/workspaceStore'
import { AISettingsView } from '../components/AISettingsView'
import { GlobalAgentBar } from '../components/GlobalAgentBar'
import { ErrorDistributionChart } from '../components/Charts'
import { KnowledgeLibrary } from '../components/KnowledgeLibrary'
import { ClassWeakPointWall } from '../components/KnowledgePointWall'
import { SchoolAccess } from '../features/shared/SchoolAccess'
import { SponsorMilkTeaCard } from '../components/SponsorMilkTeaModal'
import { StudentDiagnosisView } from '../components/StudentDiagnosisView'
import { StudentPanoramaModal } from '../components/StudentPanoramaModal'
import { StudentsManager } from '../components/StudentsManager'
import {
  Button,
  Card,
  EmptyState,
  LoadIssue,
  MetricTile,
  Modal,
  Pressable,
  Select,
  Skeleton,
  useToast,
} from '../components/ui'
import { AccountCenter } from '../features/account/AccountCenter'
import { Matrix } from '../features/classroom/Matrix'
import { RosterTools } from '../features/classroom/RosterTools'
import { ExamStudioPage } from '../features/exam-studio/ExamStudioPage'
import type { Paper, PaperViewportState } from '../features/exam-studio/models'
import { UploadHub } from '../features/grading/UploadHub'
import { TeacherMobileShell } from '../features/mobile/TeacherMobileShell'
import { MistakeBook } from '../features/review/MistakeBook'
import { Subjects } from '../features/shared/Subjects'
import { Builder } from '../features/workbench/Builder'
import { Progress } from '../features/workbench/Progress'
import { api, download, getStoredTenantId, setStoredTenantId } from '../lib/api'
import {
  SUBJECT_META,
  type Classroom,
  type StageType,
  type Student,
  type SubjectType,
  type TeacherDashboard,
  type UserProfile,
} from '../types'

interface Props {
  user: UserProfile
  onLogout: () => void
  onSwitchToParentPreview: () => void
}

type NavTab = 'builder' | 'progress' | 'dashboard' | 'exams' | 'students' | 'kg' | 'ai' | 'papers'

export function TeacherApp({ user, onLogout, onSwitchToParentPreview }: Props) {
  const toast = useToast()
  const shell = useDesktopShell()
  const exportHistory = useExportHistory()
  const leaveSummary = useLeaveGuardSummary()
  const spaces = user.tenants.filter((t) => t.role === 'owner' || t.role === 'teacher')
  const space = spaces.find((t) => t.id === getStoredTenantId()) || spaces[0]
  const admin = space.role === 'owner'
  const options = space.subjects
  const [examId, chooseExam] = useState<number>(),
    [reviewId, chooseReview] = useState<number>()
  const [menuOpen, showMenu] = useState(false)
  const [keepMobile, setKeepMobile] = useState(false)
  const [isMobileViewport, setIsMobileViewport] = useState<boolean>(() =>
    typeof window !== 'undefined' ? window.matchMedia('(max-width: 767px)').matches : false,
  )
  const [forceDesktopOnMobile, setForceDesktopOnMobile] = useState<boolean>(() => {
    try {
      return sessionStorage.getItem('lixi_force_desktop_mobile') === '1'
    } catch {
      return false
    }
  })
  useEffect(() => {
    if (typeof window === 'undefined') return
    const mq = window.matchMedia('(max-width: 767px)')
    const onChange = (e: MediaQueryListEvent) => setIsMobileViewport(e.matches)
    setIsMobileViewport(mq.matches)
    mq.addEventListener('change', onChange)
    return () => mq.removeEventListener('change', onChange)
  }, [])
  const [sidebarCollapsed, setSidebarCollapsed] = useState<boolean>(() => {
    try {
      return localStorage.getItem('lixi_sidebar_collapsed') === '1'
    } catch {
      return false
    }
  })
  const toggleSidebar = useCallback(() => {
    setSidebarCollapsed((prev) => {
      const next = !prev
      try {
        localStorage.setItem('lixi_sidebar_collapsed', next ? '1' : '0')
      } catch {
        // ignore storage errors
      }
      return next
    })
  }, [])
  const [studioEntry, setStudioEntry] = useState(0)
  const modified = useRef(false)
  const [pendingNav, setPendingNav] = useState<NavTab | null>(null)
  const [panoramaStudentId, setPanoramaStudentId] = useState<number | null>(null)
  const [buildInfo, setBuildInfo] = useState<BuildInfoData | null>(null)
  const [paletteOpen, setPaletteOpen] = useState(false)
  const [recentOpen, setRecentOpen] = useState(false)
  const [exportsOpen, setExportsOpen] = useState(false)
  const [tasksOpen, setTasksOpen] = useState(false)
  const [activeTasksCount, setActiveTasksCount] = useState(0)
  const [pendingCheckpoint, setPendingCheckpoint] = useState<CheckpointRow | null>(null)
  const [pendingRetryTask, setPendingRetryTask] = useState<{ task: DesktopTaskRecord; retriedKeys: string[] } | null>(null)
  const [aboutState, setAboutState] = useState<{ open: boolean; tab: AboutModalTab }>({
    open: false,
    tab: 'about',
  })
  const [updateAvailableVersion, setUpdateAvailableVersion] = useState<string | null>(null)
  const [presentation, setPresentation] = useState<{
    open: boolean
    paperId: number | null
    isDraft: boolean
    index: number
    external: boolean
  }>({ open: false, paperId: null, isDraft: true, index: 0, external: false })
  const [extPresentationOpen, setExtPresentationOpen] = useState(false)
  const [uncleanBannerDismissed, setUncleanBannerDismissed] = useState(false)
  const [activePaperDoc, setActivePaperDoc] = useState<Paper | undefined>(undefined)
  const openRequest = useRef(0)
  const mainScrollRef = useRef<HTMLElement>(null)
  const studioActionsRef = useRef<{
    openPreflight?: () => void
    undo?: () => Promise<void>
    redo?: () => Promise<void>
    canUndo?: boolean
    canRedo?: boolean
    hasPaper?: boolean
    saveStatus?: { state: SaveIndicatorState; detail: string }
    retrySave?: () => void
  }>({})
  const [studioMetaTick, setStudioMetaTick] = useState(0)

  const workspace = useWorkspaceStore(space.id, user.id, options)

  useEffect(() => {
    initDesktopBridge()
    api
      .getBuildInfo()
      .then((info) => {
        setBuildInfo(info)
        if (info.runtime_mode === 'desktop') {
          api
            .checkSystemUpdate(false)
            .then((upd) => {
              if (upd.ok && upd.has_update) setUpdateAvailableVersion(upd.latest_version)
              else setUpdateAvailableVersion(null)
            })
            .catch(() => {})
        }
      })
      .catch(() => {})
    api
      .listTasks()
      .then((rows) =>
        setActiveTasksCount(
          rows.filter((t) => ['queued', 'running', 'partial', 'needs_check'].includes(t.status)).length,
        ),
      )
      .catch(() => {})
  }, [space.id])

  useEffect(() => {
    const offPres = onPresentationState((st) => setExtPresentationOpen(st.open))
    const offDl = onDownloadState((ev) => {
      if (ev.state === 'completed') toast(`已保存文件：${ev.fileName}`, 'success')
      else if (ev.state === 'cancelled') toast(`已取消保存「${ev.fileName}」`, 'info')
      else if (ev.state === 'interrupted') toast(`保存失败：${ev.fileName}${ev.reason ? ` (${ev.reason})` : ''}`, 'error')
      else if (ev.state === 'missing') toast(`文件已被移动或删除，可在导出记录中重新导出`, 'info')
    })
    return () => {
      offPres()
      offDl()
    }
  }, [toast])

  const handleLogoutSafe = useCallback(() => {
    clearExportHistory()
    closePresentationWindow()
    onLogout()
  }, [onLogout])

  function applyNavigate(next: NavTab) {
    ++openRequest.current
    if (next === 'papers') {
      setStudioEntry((v) => v + 1)
      if (tab !== 'papers') {
        setActivePaperDoc(undefined)
        workspace.setActiveKey('')
      }
    } else {
      setFocusNodeId(undefined)
      setFocusStage(undefined)
      setFocusStudent(undefined)
    }
    if (next !== 'builder') modified.current = false
    chooseExam(undefined)
    chooseReview(undefined)
    setSelectedStudentId(null)
    setTab(next)
    mainScrollRef.current?.scrollTo(0, 0)
    window.scrollTo(0, 0)
  }
  function navigate(next: NavTab) {
    if (tab === 'builder' && next !== 'builder' && modified.current) {
      setPendingNav(next)
      return
    }
    applyNavigate(next)
  }
  const [tab, setTab] = useState<NavTab>('dashboard')
  const [subject, setSubject] = useState<SubjectType>(options.includes('physics') ? 'physics' : options[0])
  const [stageFilter, setStageFilter] = useState<StageType | ''>('')
  const [classroomFilter, setClassroomFilter] = useState<number | ''>('')

  const [classrooms, setClassrooms] = useState<Classroom[]>([])
  const [students, setStudents] = useState<Student[]>([])
  const [dashboard, setDashboard] = useState<TeacherDashboard | null>(null)
  const [selectedStudentId, setSelectedStudentId] = useState<number | null>(null)
  const [loadingDash, setLoadingDash] = useState(false)

  const [focusNodeId, setFocusNodeId] = useState<number | undefined>()
  const [focusStudent, setFocusStudent] = useState<{ id: number; weak: boolean }>()
  const [focusStage, setFocusStage] = useState<StageType | undefined>()
  const pending = useRef(0)
  const reviewRef = useRef<HTMLDivElement>(null)
  const [baseError, setBaseError] = useState('')
  const [problem, alertUser] = useState('')
  const loadBaseData = useCallback(async () => {
    setBaseError('')
    const [classes, people] = await Promise.allSettled([api.listClassrooms(), api.listStudents()])
    setClassrooms(classes.status === 'fulfilled' ? classes.value : [])
    setStudents(people.status === 'fulfilled' ? people.value : [])
    const errors = [classes, people].flatMap((r) =>
      r.status === 'rejected' ? [r.reason?.message || '资料加载失败'] : [],
    )
    if (errors.length) setBaseError(errors.join(' · '))
  }, [])

  const loadDashboard = useCallback(async () => {
    const ticket = ++pending.current
    setLoadingDash(true)
    alertUser('')
    setDashboard(null)
    try {
      const data = await api.getTeacherDashboard({
        subject,
        stage: stageFilter || undefined,
        classroom_id: classroomFilter ? Number(classroomFilter) : undefined,
      })
      if (ticket === pending.current) setDashboard(data)
    } catch (e) {
      if (ticket === pending.current) alertUser((e as Error).message)
    } finally {
      if (ticket === pending.current) setLoadingDash(false)
    }
  }, [subject, stageFilter, classroomFilter])

  useEffect(() => {
    loadBaseData()
  }, [loadBaseData])

  useEffect(() => {
    loadDashboard()
  }, [loadDashboard])

  const openStudentReport = (studentId: number, subj: SubjectType) => {
    setSubject(subj)
    setSelectedStudentId(studentId)
    navigate('dashboard')
  }

  const handlePaperOpened = useCallback(
    (paper: Paper) => {
      ++openRequest.current
      const kind = paper.mode === 'draft' ? 'paper_draft' : 'paper'
      const subj = (paper.subject || subject) as SubjectType
      const key = buildTabKey(space.id, user.id, kind, subj, paper.id)
      setActivePaperDoc(paper)
      workspace.openOrActivateTab({
        key,
        kind,
        resourceId: paper.id,
        subject: subj,
        stage: paper.stage,
        title: paper.title,
        revision: paper.revision,
      })
    },
    [space.id, user.id, subject, workspace.openOrActivateTab],
  )

  const handleViewportChange = useCallback(
    (vp: PaperViewportState) => {
      if (!workspace.activeKey) return
      workspace.updateTabMeta(workspace.activeKey, {
        layout: vp.layout,
        spacing: vp.spacing,
        viewMode: vp.viewMode,
        previewMode: vp.previewMode,
        selectedIndex: vp.selectedIndex,
        pageIndex: vp.pageIndex,
        zoom: vp.zoom,
      })
    },
    [workspace.activeKey, workspace.updateTabMeta],
  )

  const activateWorkspaceTab = useCallback(
    async (target: WorkspaceTab) => {
      if (tab === 'builder' && target.kind !== 'template' && modified.current) {
        setPendingNav(target.kind === 'review' ? 'exams' : 'papers')
        return
      }
      const ticket = ++openRequest.current
      if (target.kind === 'paper_draft' || target.kind === 'paper') {
        try {
          const loadedPaper =
            target.kind === 'paper_draft'
              ? await api.getPaperDraft(Number(target.resourceId))
              : await api.getPaper(Number(target.resourceId))
          if (ticket !== openRequest.current) return
          if (target.subject && options.includes(target.subject)) setSubject(target.subject)
          workspace.openOrActivateTab({ ...target, revision: loadedPaper.revision, title: loadedPaper.title })
          setActivePaperDoc(loadedPaper)
          setSelectedStudentId(null)
          setTab('papers')
        } catch (e) {
          if (ticket !== openRequest.current) return
          toast(e instanceof Error ? e.message : '该文档已失效或无访问权限，已移除标签', 'error')
          workspace.removeResource(target.kind, target.resourceId)
        }
        return
      }
      if (target.subject && options.includes(target.subject)) setSubject(target.subject)
      workspace.openOrActivateTab(target)
      if (target.kind === 'review') {
        chooseReview(Number(target.resourceId) || undefined)
        setSelectedStudentId(null)
        setTab('exams')
        return
      }
      if (target.kind === 'template') {
        setSelectedStudentId(null)
        setTab('builder')
      }
    },
    [tab, options, workspace.openOrActivateTab, workspace.removeResource, toast],
  )

  const handleStudioActionRegister = useCallback(
    (actions: typeof studioActionsRef.current) => {
      studioActionsRef.current = actions
      setStudioMetaTick((n) => n + 1)
    },
    [],
  )

  const openPresentationForCurrent = useCallback(
    (paperArg?: Paper, startIndex = 0, external = false) => {
      const targetPaper = paperArg || activePaperDoc
      if (!targetPaper) {
        toast('请先打开一份试卷，再进入讲解模式', 'info')
        return
      }
      setPresentation({
        open: true,
        paperId: targetPaper.id,
        isDraft: targetPaper.mode === 'draft',
        index: startIndex,
        external,
      })
    },
    [activePaperDoc, toast],
  )

  const desktopCommands: DesktopCommand[] = useMemo(
    () => [
      {
        id: 'paper.new',
        label: '新建空白试卷（仅出卷草稿）',
        category: '文件',
        shortcut: 'Ctrl+N',
        keywords: ['出卷', '新建', '草稿', 'new'],
        run: () => {
          setActivePaperDoc(undefined)
          workspace.setActiveKey('')
          navigate('papers')
        },
      },
      {
        id: 'workspace.recent',
        label: '打开最近文档与自动暂存恢复点',
        category: '文件',
        shortcut: 'Ctrl+O',
        keywords: ['最近', '恢复', '草稿', 'recent'],
        run: () => setRecentOpen(true),
      },
      {
        id: 'doc.save',
        label: '保存当前文档 / 同步修改',
        category: '文件',
        shortcut: 'Ctrl+S',
        keywords: ['保存', 'save'],
        run: () => {
          if (tab === 'papers') {
            if (studioActionsRef.current.saveStatus?.state === 'error') {
              studioActionsRef.current.retrySave?.()
            } else {
              toast(studioActionsRef.current.saveStatus?.detail || '当前试卷已同步保存', 'success')
            }
          } else {
            toast('当前页面修改已自动同步', 'info')
          }
        },
      },
      {
        id: 'doc.print',
        label: '打开当前试卷印前检查与导出',
        category: '文件',
        shortcut: 'Ctrl+P',
        keywords: ['打印', '印前', 'PDF', '导出', 'print'],
        enabled: tab === 'papers' && Boolean(studioActionsRef.current.hasPaper),
        disabledReason: '请先在智能出卷中打开一份试卷',
        run: () => studioActionsRef.current.openPreflight?.(),
      },
      {
        id: 'edit.undo',
        label: '撤销草稿上一步修改',
        category: '编辑',
        shortcut: 'Ctrl+Z',
        enabled: tab === 'papers' && Boolean(studioActionsRef.current.canUndo),
        disabledReason: '当前没有可撤销的草稿修改',
        run: () => void studioActionsRef.current.undo?.(),
      },
      {
        id: 'edit.redo',
        label: '重做草稿修改',
        category: '编辑',
        shortcut: 'Ctrl+Y',
        enabled: tab === 'papers' && Boolean(studioActionsRef.current.canRedo),
        disabledReason: '当前没有可重做的修改',
        run: () => void studioActionsRef.current.redo?.(),
      },
      {
        id: 'command.palette',
        label: '打开全局命令面板',
        category: '编辑',
        shortcut: 'Ctrl+K',
        run: () => setPaletteOpen((v) => !v),
      },
      { id: 'nav.dashboard', label: '前往：学情总览', category: '视图', run: () => navigate('dashboard') },
      { id: 'nav.papers', label: '前往：智能出卷', category: '视图', run: () => navigate('papers') },
      { id: 'nav.builder', label: '前往：试卷工坊', category: '视图', run: () => navigate('builder') },
      { id: 'nav.exams', label: '前往：拍卷与复核', category: '视图', run: () => navigate('exams') },
      { id: 'nav.kg', label: '前往：教材知识库', category: '视图', run: () => navigate('kg') },
      { id: 'nav.ai', label: '前往：模型供应商与系统设置', category: '工具', run: () => navigate('ai') },
      {
        id: 'tab.next',
        label: '切换到下一个工作标签',
        category: '视图',
        shortcut: 'Ctrl+Tab',
        enabled: workspace.tabs.length > 1,
        disabledReason: '需要打开 2 个以上标签',
        run: () => {
          const next = workspace.cycleTab(1)
          if (next) void activateWorkspaceTab(next)
        },
      },
      {
        id: 'tab.prev',
        label: '切换到上一个工作标签',
        category: '视图',
        enabled: workspace.tabs.length > 1,
        run: () => {
          const prev = workspace.cycleTab(-1)
          if (prev) void activateWorkspaceTab(prev)
        },
      },
      {
        id: 'tab.close',
        label: '关闭当前工作标签',
        category: '视图',
        shortcut: 'Ctrl+W',
        enabled: Boolean(workspace.activeTab),
        disabledReason: '当前没有打开的文档标签',
        run: () => {
          if (!workspace.activeTab) return
          const next = workspace.closeTab(workspace.activeTab.key)
          if (next) void activateWorkspaceTab(next)
          else setActivePaperDoc(undefined)
        },
      },
      {
        id: 'present.inline',
        label: '进入课堂讲解模式（脱敏学生题面）',
        category: '教学',
        enabled: Boolean(activePaperDoc),
        disabledReason: '请先打开一份试卷',
        run: () => openPresentationForCurrent(activePaperDoc, workspace.activeTab?.selectedIndex ?? 0, false),
      },
      {
        id: 'present.window',
        label: '投屏到副屏 / 独立学生讲解窗',
        category: '教学',
        enabled: Boolean(activePaperDoc),
        disabledReason: '请先打开一份试卷',
        run: () => openPresentationForCurrent(activePaperDoc, workspace.activeTab?.selectedIndex ?? 0, true),
      },
      {
        id: 'present.close',
        label: '结束副屏投屏并清屏',
        category: '教学',
        enabled: extPresentationOpen,
        disabledReason: '当前未开启副屏投屏窗口',
        run: () => {
          closePresentationWindow()
          setExtPresentationOpen(false)
        },
      },
      {
        id: 'grading.batch',
        label: '打开拍卷与整班批量阅卷',
        category: '教学',
        run: () => navigate('exams'),
      },
      {
        id: 'tasks.open',
        label: '打开后台任务中心（查看进度与重试失败项）',
        category: '教学',
        run: () => setTasksOpen(true),
      },
      {
        id: 'exports.history',
        label: '查看本次会话导出记录',
        category: '工具',
        run: () => setExportsOpen(true),
      },
      {
        id: 'system.maintenance',
        label: '打开本机数据中心与完整备份',
        category: '文件',
        run: () => navigate('ai'),
      },
      {
        id: 'system.diagnostics',
        label: '打开系统诊断与运行状态',
        category: '工具',
        run: () => navigate('ai'),
      },
      {
        id: 'sidebar.toggle',
        label: sidebarCollapsed ? '展开左侧边栏' : '收起左侧边栏',
        category: '视图',
        shortcut: 'Ctrl+B',
        keywords: ['侧栏', '折叠', '收起', 'sidebar'],
        run: toggleSidebar,
      },
      {
        id: 'help.shortcuts',
        label: '查看键盘快捷键说明',
        category: '帮助',
        run: () => setAboutState({ open: true, tab: 'shortcuts' }),
      },
      {
        id: 'help.about',
        label: '关于理析学情（版本号与构建标识）',
        category: '帮助',
        run: () => setAboutState({ open: true, tab: 'about' }),
      },
      {
        id: 'help.sponsor',
        label: '请开发者喝奶茶（微信赞赏支持）',
        category: '帮助',
        keywords: ['奶茶', '赞赏', '打赏', '支持', 'sponsor', 'donate'],
        run: () => setAboutState({ open: true, tab: 'sponsor' }),
      },
    ],
    [
      tab,
      workspace.tabs.length,
      workspace.activeTab,
      workspace.cycleTab,
      workspace.closeTab,
      workspace.setActiveKey,
      activateWorkspaceTab,
      activePaperDoc,
      extPresentationOpen,
      openPresentationForCurrent,
      studioMetaTick,
      toast,
      sidebarCollapsed,
      toggleSidebar,
    ],
  )

  const dispatchCommand = useCallback(
    (commandId: string) => {
      const cmd = desktopCommands.find((c) => c.id === commandId)
      if (!cmd) return
      if (cmd.enabled === false) {
        if (cmd.disabledReason) toast(cmd.disabledReason, 'info')
        return
      }
      void cmd.run()
    },
    [desktopCommands, toast],
  )

  useEffect(() => onDesktopCommand(dispatchCommand), [dispatchCommand])

  useDesktopKeybindings(dispatchCommand, {
    enabled: true,
    onEscape: () => {
      if (paletteOpen) {
        setPaletteOpen(false)
        return true
      }
      if (presentation.open) {
        setPresentation((p) => ({ ...p, open: false }))
        return true
      }
      return false
    },
  })

  const navTitle = selectedStudentId ? '学生学情诊断' : (tab === 'dashboard' ? '学情总览' : tab === 'exams' ? '拍卷与复核' : tab === 'papers' ? '智能出卷' : tab === 'builder' ? '试卷工坊' : tab === 'progress' ? '作业跟踪' : tab === 'kg' ? '教材知识库' : tab === 'students' ? '学生与班级' : '账号与设置')
  const computedSaveState: SaveIndicatorState =
    leaveSummary.busyCount > 0 || studioActionsRef.current.saveStatus?.state === 'saving'
      ? 'saving'
      : studioActionsRef.current.saveStatus?.state === 'error'
        ? 'error'
        : leaveSummary.dirtyCount > 0
          ? 'dirty'
          : 'saved'
  const computedSaveDetail =
    computedSaveState === 'saving'
      ? '正在保存或写入…'
      : computedSaveState === 'error'
        ? studioActionsRef.current.saveStatus?.detail || '保存失败，请重试'
        : computedSaveState === 'dirty'
          ? `有 ${leaveSummary.dirtyCount} 项未保存更改（支持自动暂存与退出检查）`
          : tab === 'papers' && studioActionsRef.current.saveStatus?.detail
            ? studioActionsRef.current.saveStatus.detail
            : '当前工作已保存'

  useEffect(() => {
    syncEditorState({
      authenticated: true,
      isTeacher: true,
      canSave: computedSaveState === 'dirty' || computedSaveState === 'error' || tab === 'builder' || tab === 'papers',
      canPrint: tab === 'papers' && Boolean(studioActionsRef.current.hasPaper),
      canUndo: tab === 'papers' && Boolean(studioActionsRef.current.canUndo),
      canRedo: tab === 'papers' && Boolean(studioActionsRef.current.canRedo),
      canPresent: Boolean(activePaperDoc),
      title: `${navTitle} · ${computedSaveState === 'dirty' ? '未保存' : computedSaveState === 'saving' ? '保存中' : '已保存'}`,
    })
  }, [tab, navTitle, computedSaveState, activePaperDoc, studioMetaTick])

  useEffect(() => {
    mainScrollRef.current?.scrollTo(0, 0)
    window.scrollTo(0, 0)
  }, [tab, selectedStudentId])
  const navGroups: { label: string; items: { id: NavTab; label: string; icon: typeof LayoutDashboard }[] }[] =
    [
      {
        label: '学情与诊断',
        items: [
          { id: 'dashboard', label: '学情总览', icon: LayoutDashboard },
          { id: 'exams', label: '拍卷与复核', icon: FileScan },
        ],
      },
      {
        label: '命题与出卷',
        items: [
          { id: 'papers', label: '智能出卷', icon: ClipboardList },
          { id: 'builder', label: '试卷工坊', icon: FilePenLine },
          { id: 'progress', label: '作业跟踪', icon: ListChecks },
        ],
      },
      {
        label: '教研与空间',
        items: [
          { id: 'kg', label: '教材知识库', icon: GitBranch },
          { id: 'students', label: '学生与班级', icon: Users },
          { id: 'ai', label: '账号与设置', icon: Cpu },
        ],
      },
    ]
  const navItems = navGroups.flatMap((g) => g.items)

  const sm = SUBJECT_META[subject]

  if ((isMobileViewport || keepMobile) && !hasNativeWebView() && !forceDesktopOnMobile) {
    return (
      <TeacherMobileShell
        onKeepMobile={setKeepMobile}
        user={user}
        spaces={spaces}
        space={space}
        subject={subject}
        options={options}
        setSubject={setSubject}
        students={students}
        classrooms={classrooms}
        dashboard={dashboard}
        loadingDash={loadingDash}
        onRefreshAll={() => {
          void loadBaseData()
          void loadDashboard()
        }}
        onSwitchToParentPreview={onSwitchToParentPreview}
        onSwitchToFullDesktop={() => {
          try {
            sessionStorage.setItem('lixi_force_desktop_mobile', '1')
          } catch {
            // ignore
          }
          setForceDesktopOnMobile(true)
        }}
        onLogout={handleLogoutSafe}
      />
    )
  }

  const isFullWorkbenchTab =
    tab === 'papers' || tab === 'builder' || tab === 'exams' || tab === 'kg'

  return (
    <div className="min-h-screen md:h-dvh md:overflow-hidden flex bg-[var(--bg-canvas)]">
      {/* Collapsible Sidebar + edge-docked quick collapse handle */}
      <div className="no-print relative hidden md:flex shrink-0 h-dvh select-none">
        <aside
          aria-hidden={sidebarCollapsed || undefined}
          className={`shrink-0 h-dvh bg-[#f5f7fa] flex flex-col justify-between transition-[width,opacity] duration-200 ease-[cubic-bezier(0.22,1,0.36,1)] ${
            sidebarCollapsed
              ? 'w-0 opacity-0 border-r-0 overflow-hidden pointer-events-none'
              : 'w-56 opacity-100 border-r border-[#d8e1eb]'
          }`}
        >
          <div className="overflow-y-auto workbench-scroll w-56 flex-1 min-h-0">
            <div className="px-3.5 h-11 border-b border-[#d8e1eb] flex items-center justify-between gap-2 bg-[#f6f8fa]">
              <div className="flex items-center gap-2 text-slate-900 min-w-0">
                <div className="w-7 h-7 rounded-lg bg-teal-700 text-white flex items-center justify-center shrink-0">
                  <BookOpen className="w-4 h-4" strokeWidth={1.85} />
                </div>
                <div className="min-w-0">
                  <div className="text-[13.5px] font-bold tracking-tight leading-tight">理析学情</div>
                  <div className="text-[10.5px] text-slate-500 truncate leading-tight">
                    {dashboard?.tenant_name || user.tenants[0]?.name || '教学工作空间'}
                  </div>
                </div>
              </div>
              <button
                type="button"
                onClick={toggleSidebar}
                aria-label="收起侧栏"
                title="收起左侧边栏 (Ctrl+B)"
                className="w-7 h-7 rounded-md inline-flex items-center justify-center text-slate-500 hover:text-slate-900 hover:bg-slate-200/70 transition-colors shrink-0"
              >
                <PanelLeftClose className="w-4 h-4" strokeWidth={1.85} />
              </button>
            </div>

            <nav className="p-2.5 space-y-3.5">
              {navGroups.map((group) => (
                <div key={group.label} className="space-y-0.5">
                  <div className="px-2.5 pb-1 text-[11px] font-semibold tracking-wider text-slate-400">
                    {group.label}
                  </div>
                  {group.items.map((item) => {
                    const Icon = item.icon
                    const active = tab === item.id
                    return (
                      <Pressable
                        key={item.id}
                        aria-current={active ? 'page' : undefined}
                        onClick={() => {
                          setSelectedStudentId(null)
                          navigate(item.id)
                        }}
                        className={`w-full flex items-center gap-2.5 px-3 py-1.5 rounded-lg text-[13px] transition-colors border ${
                          active
                            ? 'teacher-active bg-white border-[#c7e6e1] text-teal-900 font-semibold'
                            : 'border-transparent text-slate-600 hover:bg-white/80 hover:text-slate-900 font-medium'
                        }`}
                      >
                        <Icon className={`w-4 h-4 shrink-0 ${active ? 'text-teal-700' : 'text-slate-500'}`} strokeWidth={1.8} />
                        <span className="truncate">{item.label}</span>
                        {item.id === 'exams' && (dashboard?.pending_review_submissions || 0) > 0 && (
                          <span className="ml-auto text-[11px] px-1.5 py-0.5 rounded bg-sky-100 text-sky-800 font-bold tabular-nums">
                            {dashboard?.pending_review_submissions}
                          </span>
                        )}
                      </Pressable>
                    )
                  })}
                </div>
              ))}
            </nav>
          </div>

          <div className="p-2.5 border-t border-[#d8e1eb] space-y-1.5 bg-[#f1f5f9] w-56 shrink-0">
            <Button
              variant="glass"
              size="sm"
              type="button"
              onClick={() => setAboutState({ open: true, tab: 'sponsor' })}
              className="w-full border-amber-200 bg-amber-50 text-amber-900 hover:bg-amber-100"
            >
              <CupSoda className="w-4 h-4 text-amber-600" strokeWidth={1.8} />
              请开发者喝奶茶
            </Button>
            <Button variant="glass" size="sm" onClick={onSwitchToParentPreview} className="w-full">
              <Smartphone className="w-4 h-4" strokeWidth={1.8} />
              切换至家长端视角
            </Button>
            <div className="flex items-center gap-2 px-1.5 pt-1">
              <span className="grid size-7 shrink-0 place-items-center rounded-lg bg-teal-100 text-xs text-teal-900 font-bold">
                {user.full_name?.trim()[0] || '师'}
              </span>
              <div className="min-w-0">
                <div className="text-xs font-semibold text-slate-800 truncate">{user.full_name}</div>
                <div className="text-[11px] text-slate-400 truncate">{user.phone_or_email}</div>
              </div>
              <Pressable
                onClick={handleLogoutSafe}
                title="退出登录"
                className="ml-auto p-1.5 rounded-md text-slate-500 hover:text-rose-600 hover:bg-rose-50"
              >
                <LogOut className="w-4 h-4" strokeWidth={1.8} />
              </Pressable>
            </div>
          </div>
        </aside>

        <button
          type="button"
          onClick={toggleSidebar}
          aria-label={sidebarCollapsed ? '展开导航边栏' : '收起导航边栏'}
          title={sidebarCollapsed ? '展开左侧导航栏 (Ctrl+B)' : '收起左侧导航栏 (Ctrl+B)'}
          className={`workbench-edge-handle absolute top-1/2 -translate-y-1/2 z-30 ${
            sidebarCollapsed ? 'left-0 rounded-l-none border-l-0' : '-right-[9px]'
          }`}
        >
          {sidebarCollapsed ? (
            <PanelLeftOpen className="w-3.5 h-3.5" strokeWidth={2} />
          ) : (
            <PanelLeftClose className="w-3.5 h-3.5" strokeWidth={2} />
          )}
        </button>
      </div>

      {/* Main Content */}
      <div className="flex-1 min-w-0 min-h-0 flex flex-col md:overflow-hidden">
        {/* Top Bar — native workbench toolbar matching Windows caption bar (#F6F8FA) */}
        <header className="no-print shrink-0 z-30 bg-[#f6f8fa] border-b border-[#d8e1eb] px-3.5 h-11 flex items-center justify-between gap-2 select-none">
          <div className="flex items-center gap-2 min-w-0">
            {sidebarCollapsed && (
              <Button
                variant="glass"
                size="sm"
                type="button"
                aria-label="展开侧栏"
                title="展开左侧边栏 (Ctrl+B)"
                className="hidden md:inline-flex shrink-0"
                onClick={toggleSidebar}
              >
                <PanelLeftOpen className="w-4 h-4 text-teal-700" strokeWidth={1.85} />
                <span>展开侧栏</span>
              </Button>
            )}
            {spaces.length > 1 && (
              <Select
                className="text-xs font-medium text-slate-700 shrink-0"
                aria-label="教学空间"
                value={space.id}
                onChange={(e) => {
                  clearExportHistory()
                  closePresentationWindow()
                  setStoredTenantId(+e.target.value)
                  location.reload()
                }}
              >
                {spaces.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.name}
                  </option>
                ))}
              </Select>
            )}
            <Button
              variant="glass"
              size="sm"
              aria-label="工作台页面"
              aria-haspopup="dialog"
              className="md:hidden"
              onClick={() => showMenu(true)}
            >
              <Menu size={17} />
              {selectedStudentId ? '学生诊断' : navItems.find((n) => n.id === tab)?.label}
            </Button>
            {isMobileViewport && forceDesktopOnMobile && (
              <Button
                variant="secondary"
                size="sm"
                type="button"
                className="md:hidden shrink-0"
                onClick={() => {
                  try {
                    sessionStorage.removeItem('lixi_force_desktop_mobile')
                  } catch {
                    // ignore
                  }
                  setForceDesktopOnMobile(false)
                }}
              >
                <Smartphone className="w-3.5 h-3.5" />
                返回移动伴侣
              </Button>
            )}
            <h1 className="hidden md:block text-[15px] font-semibold tracking-tight text-slate-900 truncate">
              {selectedStudentId ? '学生学情诊断' : navItems.find((n) => n.id === tab)?.label}
            </h1>
            <Modal open={menuOpen} title="教师工作台" onClose={() => showMenu(false)}>
              <nav aria-label="工作台页面" className="grid gap-1">
                {navItems.map(({ id, label, icon: Icon }) => (
                  <Button
                    type="button"
                    key={id}
                    className="justify-start min-h-11"
                    variant={id === tab ? 'primary' : 'ghost'}
                    onClick={() => {
                      showMenu(false)
                      navigate(id)
                    }}
                  >
                    <Icon size={18} />
                    {label}
                  </Button>
                ))}
                <Button
                  onClick={() => {
                    showMenu(false)
                    onSwitchToParentPreview()
                  }}
                >
                  <Smartphone size={16} />
                  切换至家长端视角
                </Button>
              </nav>
            </Modal>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            <GlobalAgentBar onOpenSettings={() => navigate('ai')} />
            {tab === 'papers' && (
              <Button variant="glass" size="sm" type="button" className="hidden md:inline-flex" onClick={() => navigate('papers')}>
                出卷设置
              </Button>
            )}
            <SettingsMenu
              sidebarCollapsed={sidebarCollapsed}
              isDesktop={buildInfo?.runtime_mode === 'desktop' || hasNativeWebView()}
              buildVersion={buildInfo?.product_version || '1.1.1'}
              activeTasksCount={activeTasksCount}
              exportCount={exportHistory.length}
              canPrint={tab === 'papers' && Boolean(studioActionsRef.current.hasPaper)}
              canPresent={Boolean(activePaperDoc)}
              presentationOpen={extPresentationOpen}
              onToggleSidebar={toggleSidebar}
              onCommand={dispatchCommand}
              onRestartService={() => requestServiceRestart()}
            />
            <Button variant="secondary" size="sm" onClick={handleLogoutSafe} title="退出登录" className="md:hidden">
              <LogOut className="w-3.5 h-3.5" />
              退出
            </Button>
          </div>
        </header>

        {workspace.tabs.length > 0 && (
          <WorkspaceTabs
            tabs={workspace.tabs}
            activeKey={workspace.activeKey}
            overflowCandidate={workspace.overflowCandidate}
            onActivate={(t) => void activateWorkspaceTab(t)}
            onClose={(t) => {
              const next = workspace.closeTab(t.key)
              if (next) void activateWorkspaceTab(next)
              else if (workspace.activeKey === t.key) setActivePaperDoc(undefined)
            }}
            onNewPaper={() => dispatchCommand('paper.new')}
            onOpenRecent={() => setRecentOpen(true)}
            onResolveOverflow={(closeKey) => {
              const openedTab = workspace.resolveOverflow(closeKey)
              if (openedTab) void activateWorkspaceTab(openedTab)
            }}
            onDismissOverflow={workspace.dismissOverflow}
          />
        )}

        <main
          ref={mainScrollRef}
          key={tab}
          className={`motion-enter flex-1 min-h-0 md:overflow-y-auto workbench-scroll w-full space-y-3.5 ${
            isFullWorkbenchTab
              ? 'pl-5 pr-4 py-3 max-w-none'
              : 'p-4 sm:p-5 max-w-[1460px] mx-auto'
          }`}
        >
          {baseError && (
            <LoadIssue
              message={baseError}
              partial={!!(students.length || classrooms.length)}
              retry={loadBaseData}
            />
          )}
          {problem && <LoadIssue message={problem} retry={loadDashboard} />}
          {tab === 'dashboard' && selectedStudentId !== null && (
            <StudentDiagnosisView
              options={students.find((s) => s.id === selectedStudentId)?.subjects}
              studentId={selectedStudentId}
              subject={subject}
              onSubjectChange={setSubject}
              onBack={() => setSelectedStudentId(null)}
              onReview={
                students.some((s) => s.id === selectedStudentId)
                  ? () => {
                      reviewRef.current?.focus()
                      reviewRef.current?.scrollIntoView({ block: 'start' })
                    }
                  : undefined
              }
              onUploadClick={() => {
                setSelectedStudentId(null)
                navigate('exams')
              }}
              onPracticeNode={(nodeId, subj, stg, weak = false) => {
                if (!students.some((s) => s.id === selectedStudentId && s.stage === stg && s.subjects.includes(subj))) {
                  toast('该学生的学段或授课权限已变化，请刷新名单后重试', 'error')
                  return
                }
                setFocusStudent({ id: selectedStudentId, weak })
                setSelectedStudentId(null)
                setSubject(subj)
                setFocusNodeId(nodeId)
                setFocusStage(stg)
                navigate('papers')
              }}
            />
          )}

          {tab === 'dashboard' && selectedStudentId && students.find((s) => s.id === selectedStudentId) && (
            <div className="scroll-mt-24" ref={reviewRef} tabIndex={-1}>
              <MistakeBook
                key={subject + selectedStudentId}
                role="teacher"
                st={students.find((s) => s.id === selectedStudentId)!}
                subject={subject}
              />
            </div>
          )}
          {tab === 'dashboard' && selectedStudentId === null && (
            <>
              {shell.uncleanShutdown && !uncleanBannerDismissed && (
                <div className="rounded-2xl border border-sky-200 bg-sky-50/80 px-4 py-3 flex flex-wrap items-center justify-between gap-2 text-xs text-sky-950">
                  <span>检测到上次应用未正常关闭，您可在「最近文档与自动暂存恢复点」核查并恢复未完成的工作。</span>
                  <div className="flex items-center gap-2">
                    <Button variant="primary" size="sm" onClick={() => setRecentOpen(true)}>
                      查看可恢复记录
                    </Button>
                    <Button variant="ghost" size="sm" onClick={() => setUncleanBannerDismissed(true)}>
                      知道了
                    </Button>
                  </div>
                </div>
              )}
              {workspace.recentDocs.length > 0 && (
                <div className="rounded-2xl border border-slate-200/80 bg-white px-4 py-3 flex flex-wrap items-center justify-between gap-3 shadow-2xs">
                  <div className="flex items-center gap-2.5 min-w-0">
                    <FolderClock className="w-4 h-4 text-teal-700 shrink-0" />
                    <div className="min-w-0">
                      <div className="text-xs font-semibold text-slate-900 truncate">
                        继续上次备课：{workspace.recentDocs[0].title}
                      </div>
                      <div className="text-[11px] text-slate-500">
                        保留上次题号、版式与缩放进度 · 最近共有 {workspace.recentDocs.length} 份文档
                      </div>
                    </div>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <Button
                      variant="primary"
                      size="sm"
                      onClick={() => void activateWorkspaceTab(workspace.recentDocs[0])}
                    >
                      继续上次
                    </Button>
                    <Button variant="glass" size="sm" onClick={() => setRecentOpen(true)}>
                      全部最近文档
                    </Button>
                  </div>
                </div>
              )}
              {/* KPI Strip */}

              <div className="flex items-center justify-between gap-3 flex-wrap">
                <Subjects value={subject} options={options} change={setSubject} />
                <div className="grid grid-cols-2 sm:flex gap-2 max-w-full">
                  <Select
                    aria-label="选择学段"
                    value={stageFilter}
                    onChange={(e) => setStageFilter(e.target.value as StageType | '')}
                    className="text-xs text-slate-700 shrink-0"
                  >
                    <option value="">初中 + 高中</option>
                    <option value="junior">仅初中</option>
                    <option value="senior">仅高中</option>
                  </Select>

                  <Select
                    aria-label="选择班级"
                    value={classroomFilter}
                    onChange={(e) => setClassroomFilter(e.target.value ? Number(e.target.value) : '')}
                    className="text-xs text-slate-700 max-w-44 shrink-0"
                  >
                    <option value="">全部班级 / 辅导组</option>
                    {classrooms.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name}
                      </option>
                    ))}
                  </Select>
                </div>
              </div>
              <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
                {loadingDash ? (
                  Array.from({ length: 4 }, (_, i) => (
                    <Card key={i}>
                      <Skeleton rows={2} />
                    </Card>
                  ))
                ) : (
                  <>
                    <MetricTile
                      icon={Users}
                      label="在读学生"
                      value={dashboard?.total_students ?? '—'}
                      unit="人"
                    />
                    <MetricTile
                      icon={ClipboardList}
                      label={sm.label + '试卷'}
                      value={dashboard?.total_submissions ?? '—'}
                      unit="份"
                    />
                    <MetricTile
                      icon={FileScan}
                      label="待老师复核"
                      value={dashboard?.pending_review_submissions ?? '—'}
                      unit="份"
                      warn={!!dashboard?.pending_review_submissions}
                    />
                    <MetricTile
                      icon={Activity}
                      label={sm.label + '平均掌握度'}
                      value={dashboard ? dashboard.avg_mastery.toFixed(1) : '—'}
                      unit="%"
                    />
                  </>
                )}
              </div>
              {/* Class/Cohort Common Weak Points + Error Distribution */}
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
                <Card className="block lg:col-span-7 p-5">
                  <div className="flex items-center justify-between mb-3">
                    <div className="flex flex-wrap items-center gap-2 text-sm font-semibold text-slate-900">
                      <AlertTriangle className="w-4 h-4 text-red-600" />
                      {sm.label}共性薄弱点
                      <span className="text-xs font-normal text-slate-400">
                        点击方框查看薄弱学生与备课要点
                      </span>
                    </div>
                  </div>

                  {loadingDash ? (
                    <Skeleton variant="table" rows={5} />
                  ) : !dashboard || dashboard.class_weak_points.length === 0 ? (
                    <EmptyState
                      title={'暂无' + sm.label + '薄弱点记录'}
                      description="上传试卷并复核后，这里会展示班级的共性问题。"
                      action={
                        <Button variant="primary" onClick={() => navigate('exams')}>
                          拍卷批改
                        </Button>
                      }
                    />
                  ) : (
                    <ClassWeakPointWall
                      dashboard={dashboard}
                      students={students}
                      subject={subject}
                      stageFilter={stageFilter}
                      onOpenStudent={(sid) => setSelectedStudentId(sid)}
                      onPracticeNode={(nodeId, stg) => {
                        setFocusNodeId(nodeId)
                        setFocusStage(stg)
                        navigate('papers')
                      }}
                    />
                  )}
                </Card>

                <Card className="block min-w-0 overflow-hidden lg:col-span-5 p-5">
                  <div className="text-sm font-semibold text-slate-900 mb-2">{sm.label}高频错因分布</div>
                  <ErrorDistributionChart distribution={dashboard?.error_type_distribution || {}} />

                  {dashboard && (
                    <section className="mt-3 pt-4 border-t border-slate-100">
                      <h3 className="text-sm mb-2">重点关注学生</h3>
                      {dashboard.student_rows
                        .filter(
                          (r) =>
                            r.pending_review_count > 0 ||
                            (r.overall_mastery != null && r.overall_mastery < 75),
                        )
                        .sort(
                          (a, b) =>
                            b.pending_review_count - a.pending_review_count ||
                            (a.overall_mastery ?? 100) - (b.overall_mastery ?? 100),
                        )
                        .slice(0, 3)
                        .map((r) => (
                          <Pressable
                            key={r.student_id}
                            className="flex items-center gap-3 justify-between text-left w-full px-3 py-2.5 hover:bg-slate-50/90 rounded-full transition-colors"
                            onClick={() => setSelectedStudentId(r.student_id)}
                          >
                            <span className="font-medium">{r.student_name}</span>
                            <span className="text-xs ml-auto text-right text-slate-600">
                              {r.pending_review_count
                                ? r.pending_review_count + ' 份待校对'
                                : r.top_weak_point || '巩固薄弱点'}
                            </span>
                            <span className="text-teal-800">→</span>
                          </Pressable>
                        ))}
                      {!dashboard.student_rows.some(
                        (r) =>
                          r.pending_review_count > 0 || (r.overall_mastery != null && r.overall_mastery < 75),
                      ) && <p className="text-xs text-slate-600">暂无待校对或掌握度低于 75% 的学生。</p>}
                    </section>
                  )}
                </Card>
              </div>

              {dashboard && <Matrix dashboard={dashboard} open={setSelectedStudentId} />}
              {/* Aggregated Student Table */}
              <StudentOverviewTable dashboard={dashboard} subjectLabel={sm.label}
                setSelectedStudentId={setSelectedStudentId} setPanoramaStudentId={setPanoramaStudentId} />
            </>
          )}

          {tab === 'builder' && (
            <Builder
              subject={subject}
              change={setSubject}
              options={options}
              students={students}
              classes={classrooms}
              dirty={(v) => (modified.current = v)}
              pendingCheckpoint={pendingCheckpoint}
              onCheckpointConsumed={() => setPendingCheckpoint(null)}
              published={(id) => {
                chooseExam(id)
                setTab('progress')
                window.scrollTo(0, 0)
              }}
            />
          )}
          {tab === 'progress' && (
            <>
              <Subjects value={subject} change={setSubject} options={options} />
              <Progress
                onCreate={() => navigate('papers')}
                key={subject}
                subject={subject}
                initialId={examId}
                changed={() => {
                  loadDashboard()
                  loadBaseData()
                }}
                review={(id) => {
                  chooseReview(id)
                  setTab('exams')
                }}
              />
            </>
          )}
          {tab === 'papers' && (
            <>
              <Subjects value={subject} change={(next) => {
                if (next === subject) return
                ++openRequest.current
                setFocusNodeId(undefined)
                setFocusStage(undefined)
                setFocusStudent(undefined)
                setSubject(next)
              }} options={options} />
              <ExamStudioPage
                key={subject + students.length + '-' + (focusNodeId || 0) + '-' + (focusStage || '')}
                entry={studioEntry}
                onAddStudent={admin ? () => navigate('students') : undefined}
                subject={subject}
                students={students.filter((s) => s.subjects.includes(subject))}
                classes={classrooms}
                focus={focusNodeId}
                focusStage={focusStage}
                focusStudent={focusStudent}
                initialPaper={
                  activePaperDoc && (!activePaperDoc.subject || activePaperDoc.subject === subject)
                    ? activePaperDoc
                    : undefined
                }
                activeTabKey={workspace.activeKey}
                initialViewport={
                  workspace.activeTab &&
                  (workspace.activeTab.kind === 'paper_draft' || workspace.activeTab.kind === 'paper')
                    ? {
                        layout: workspace.activeTab.layout,
                        spacing: workspace.activeTab.spacing,
                        viewMode: workspace.activeTab.viewMode,
                        previewMode: workspace.activeTab.previewMode,
                        selectedIndex: workspace.activeTab.selectedIndex,
                        pageIndex: workspace.activeTab.pageIndex,
                        zoom: workspace.activeTab.zoom,
                      }
                    : undefined
                }
                onViewportChange={handleViewportChange}
                onPaperOpened={handlePaperOpened}
                onClearPreview={() => {
                  ++openRequest.current
                  setActivePaperDoc(undefined)
                  workspace.setActiveKey('')
                }}
                onDraftDeleted={(draftId) => {
                  workspace.removeResource('paper_draft', draftId)
                  setActivePaperDoc((cur) => (cur?.mode === 'draft' && cur.id === draftId ? undefined : cur))
                }}
                onStartPresentation={(p, idx) => openPresentationForCurrent(p, idx ?? 0, false)}
                onStudioActionRegister={handleStudioActionRegister}
                role="teacher"
              />
            </>
          )}
          {tab === 'exams' && (
            <UploadHub
              key={reviewId}
              initialId={reviewId}
              students={students}
              defaultSubject={subject}
              pendingCheckpoint={pendingCheckpoint}
              onCheckpointConsumed={() => setPendingCheckpoint(null)}
              pendingRetryTask={pendingRetryTask}
              onRetryTaskConsumed={() => setPendingRetryTask(null)}
              onDataChanged={() => {
                loadDashboard()
                loadBaseData()
              }}
              onOpenStudentReport={openStudentReport}
            />
          )}

          {tab === 'students' && admin && (
            <RosterTools
              students={students}
              classes={classrooms}
              reload={() => {
                loadBaseData()
                loadDashboard()
              }}
            />
          )}
          {tab === 'students' && (
            <StudentsManager
              admin={admin}
              classrooms={classrooms}
              students={students}
              onRefresh={() => {
                loadBaseData()
                loadDashboard()
              }}
              onOpenStudentReport={openStudentReport}
            />
          )}

          {tab === 'kg' && (
            <KnowledgeLibrary
              admin={admin}
              onPracticeNode={(nodeId, subj, stg) => {
                setSubject(subj)
                setFocusNodeId(nodeId)
                setFocusStage(stg)
                navigate('papers')
              }}
            />
          )}
          {tab === 'ai' && (
            <>
              <AccountCenter admin={admin} logout={handleLogoutSafe} />
              <SchoolAccess />
              <SponsorMilkTeaCard onOpen={() => setAboutState({ open: true, tab: 'sponsor' })} />
              <Button variant="secondary" onClick={onSwitchToParentPreview}>
                切换至家长端
              </Button>
              <DesktopUpdaterCard
                canInstall={admin}
                onUpdateFound={(upd) => setUpdateAvailableVersion(upd.ok && upd.has_update ? upd.latest_version : null)}
              />
              {admin && <AISettingsView />}
              <DataMaintenancePanel admin={admin} />
            </>
          )}
        </main>

        <StatusBar
          runtimeMode={buildInfo?.runtime_mode || (shell.connected ? 'desktop' : 'web')}
          buildVersion={buildInfo?.product_version || '1.2.4'}
          updateAvailableVersion={updateAvailableVersion}
          saveState={computedSaveState}
          saveDetail={computedSaveDetail}
          activeTasksCount={activeTasksCount}
          exportCount={exportHistory.length}
          presentationOpen={extPresentationOpen}
          onOpenCommandPalette={() => setPaletteOpen(true)}
          onOpenTasks={() => setTasksOpen(true)}
          onOpenExports={() => setExportsOpen(true)}
          onOpenAbout={() => setAboutState({ open: true, tab: 'about' })}
          onRetrySave={() => studioActionsRef.current.retrySave?.()}
        />
      </div>

      <CommandPalette open={paletteOpen} onClose={() => setPaletteOpen(false)} commands={desktopCommands} />

      <RecentDocsModal
        open={recentOpen}
        onClose={() => setRecentOpen(false)}
        recentDocs={workspace.recentDocs}
        onOpenRecent={(doc) => void activateWorkspaceTab(doc)}
        onDeleteDraft={async (doc) => {
          const draftId = Number(doc.resourceId)
          try {
            await api.deletePaperDraft(draftId)
            workspace.removeResource('paper_draft', draftId)
            setActivePaperDoc((cur) => (cur?.mode === 'draft' && cur.id === draftId ? undefined : cur))
            setStudioEntry((v) => v + 1)
            toast(`已删除草稿「${doc.title}」`, 'success')
          } catch (e) {
            toast(e instanceof Error ? e.message : '删除草稿失败', 'error')
          }
        }}
        onResumeCheckpoint={(cp) => {
          if (cp.subject && !options.includes(cp.subject as SubjectType)) {
            toast('当前账号未获授权访问该学科的暂存记录，已取消恢复。', 'error')
            return
          }
          if (cp.subject && options.includes(cp.subject as SubjectType)) {
            setSubject(cp.subject as SubjectType)
          }
          setPendingCheckpoint({ ...cp })
          if (cp.doc_type === 'template_draft') navigate('builder')
          else if (cp.doc_type === 'review_draft') navigate('exams')
          else navigate('papers')
        }}
        onNewPaper={() => dispatchCommand('paper.new')}
      />

      <ExportHistoryModal
        open={exportsOpen}
        onClose={() => setExportsOpen(false)}
        onReExport={(item) => {
          if (!item.paperId) return
          const base = item.paperMode === 'draft' ? `/paper-drafts/${item.paperId}` : `/papers/${item.paperId}`
          const kind = item.kind || 'student'
          const qs = new URLSearchParams()
          if (item.layout) qs.set('layout', item.layout)
          if (item.spacing) qs.set('spacing', item.spacing)
          const suffix = qs.toString() ? '?' + qs.toString() : ''
          const path = kind === 'spec' ? `${base}/spec.xlsx` : `${base}/pdf/${kind}${suffix}`
          void download(path, item.fileName, {
            kind,
            layout: item.layout,
            spacing: item.spacing,
            paperId: item.paperId,
            paperMode: item.paperMode,
            paperTitle: item.paperTitle,
          }).catch((e) => toast((e as Error).message, 'error'))
        }}
      />

      <TaskCenterModal
        open={tasksOpen}
        onClose={() => setTasksOpen(false)}
        onCountChange={setActiveTasksCount}
        onRetryTask={(task, retriedKeys) => {
          if (task.subject && options.includes(task.subject as SubjectType)) {
            setSubject(task.subject as SubjectType)
          }
          setPendingRetryTask({ task, retriedKeys })
          navigate('exams')
        }}
      />

      <PresentationModal
        open={presentation.open}
        paperId={presentation.paperId}
        isDraft={presentation.isDraft}
        initialIndex={presentation.index}
        autoProjectExternal={presentation.external}
        onClose={() => setPresentation((p) => ({ ...p, open: false }))}
      />

      <AboutModal
        open={aboutState.open}
        initialTab={aboutState.tab}
        onClose={() => setAboutState((s) => ({ ...s, open: false }))}
        buildInfo={buildInfo}
        canUpdate={admin}
        onUpdateFound={(upd) => setUpdateAvailableVersion(upd.ok && upd.has_update ? upd.latest_version : null)}
      />

      <DesktopCloseGuardModal />

      <StudentPanoramaModal
        studentId={panoramaStudentId}
        onClose={() => setPanoramaStudentId(null)}
        onSelectSubject={(sid, subj) => openStudentReport(sid, subj)}
      />

      <Modal
        open={!!pendingNav}
        onClose={() => setPendingNav(null)}
        title="放弃未保存的试卷修改？"
        width="max-w-md"
      >
        <p className="text-sm text-slate-600 mb-4">
          当前试卷工坊有尚未保存的内容，切换页面后将丢失这些修改。
        </p>
        <div className="flex justify-end gap-2">
          <Button variant="secondary" type="button" onClick={() => setPendingNav(null)}>
            留在此页
          </Button>
          <Button
            variant="danger"
            type="button"
            onClick={() => {
              const target = pendingNav
              setPendingNav(null)
              if (target) applyNavigate(target)
            }}
          >
            放弃并切换
          </Button>
        </div>
      </Modal>
    </div>
  )
}
