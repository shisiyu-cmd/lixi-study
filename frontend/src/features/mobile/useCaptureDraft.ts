import { useEffect, useState } from 'react'
import type { SubjectType } from '../../types'

type Draft = { title: string; total: string; files: File[]; warning: string }
const empty: Draft = { title: '', total: '100', files: [], warning: '' }

// Keep unsubmitted files in this teacher session only. Never move a draft between owners.
export function useCaptureDraft(space: number, student: number, subject: SubjectType) {
  const [drafts, setDrafts] = useState<Record<string, Draft>>({})
  const key = [space, student, subject].join('/')
  const current = drafts[key] ?? empty
  const count = Object.values(drafts).filter((d) => d.files.length || d.title || d.total !== '100').length
  const patch = (update: Partial<Draft>) =>
    setDrafts((all) => ({ ...all, [key]: { ...(all[key] ?? empty), ...update } }))

  const clear = () => setDrafts((all) => {
    const next = { ...all }
    delete next[key]
    return next
  })

  function addFiles(files: File[]) {
    if (!student || !files.length) return
    const combined = current.files.concat(files)
    if (combined.length > 20 || combined.reduce((n, file) => n + file.size, 0) > 50 * 1024 ** 2) {
      patch({ warning: '本次选择超出 20 个文件或 50 MB 的限制，以下文件均未加入，请分批选择。' +
        files.map((file) => file.name).join('、') })
      return
    }
    patch({ files: combined, warning: '' })
  }

  useEffect(() => {
    if (!count) return
    const warn = (event: BeforeUnloadEvent) => {
      event.preventDefault()
      event.returnValue = true
    }
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [count])
  return { key, current, count, patch, clear, addFiles }
}
