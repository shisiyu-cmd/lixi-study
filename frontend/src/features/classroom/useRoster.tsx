import { useEffect, useState } from 'react'
import { action, request } from '../../lib/api'
import { type Classroom, type Student } from '../../types'

export function useRoster({
  students,
  classes = [],
  reload,
  family = false,
}: {
  students: Student[]
  classes?: Classroom[]
  reload: () => void
  family?: boolean
}) {
  const [claims, setClaims] = useState<{ id: number; student: number; name: string; student_no: string }[]>(
    [],
  )
  const [archived, archive] = useState<Student[]>([]),
    [id, pick] = useState(0),
    [cid, setClass] = useState(0),
    [msg, notice] = useState('')
  const [pin, enter] = useState(''),
    [teacher, account] = useState(''),
    [scope, change] = useState('classroom')
  const [grants, grant] = useState<string[]>([]),
    [shares, sync] = useState<{ target_id: number; source_id: number; subject: string }[]>([])
  const [corrOpen, setCorrOpen] = useState(false)
  const [corrName, setCorrName] = useState('')
  const [corrNo, setCorrNo] = useState('')
  const [confirmState, setConfirmState] = useState<{
    title: string
    body: string
    onConfirm: () => void
  } | null>(null)
  const all = [...students, ...archived]
  const st = all.find((s) => s.id === id) || all[0],
    cls = classes.find((c) => c.id === cid) || classes[0]
  useEffect(() => {
    if (family)
      request<typeof shares>('/api/v1/family/shares')
        .then(sync)
        .catch((e) => notice(e.message))
    else {
      request<Student[]>('/api/v1/students?archived=true')
        .then(archive)
        .catch((e) => notice(e.message))
      request<typeof claims>('/api/v1/claims')
        .then(setClaims)
        .catch((e) => notice(e.message))
    }
  }, [students, family])
  async function run(path: string, data?: unknown, method = 'PUT') {
    try {
      await action(path, data, method)
      notice('操作成功')
      enter('')
      reload()
    } catch (e) {
      notice((e as Error).message)
    }
  }
  const base = '/students/' + st?.id

  return {
    students,
    classes,
    reload,
    family,
    claims,
    setClaims,
    archived,
    archive,
    id,
    pick,
    cid,
    setClass,
    msg,
    notice,
    pin,
    enter,
    teacher,
    account,
    scope,
    change,
    grants,
    grant,
    shares,
    sync,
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
    cls,
    run,
    base,
  }
}
