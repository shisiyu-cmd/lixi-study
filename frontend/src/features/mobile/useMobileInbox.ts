import { useCallback, useEffect, useRef, useState } from 'react'
import { api, request } from '../../lib/api'
import type { SubmissionListItem } from '../../types'

type AgentJobLite = {
  id: number
  job_type: string
  target_agent_name: string
  status: string
  slot_index: number | null
  resource_kind: string
  resource_id: number | null
  payload: { paper_title?: string; node_code?: string }
  result: Record<string, unknown> | null
}

type Page = { items: AgentJobLite[]; total: number }
export function useMobileInbox(tab: string) {
  const [submissions, setSubmissions] = useState<SubmissionListItem[]>([])
  const [pendingSubmissions, setPending] = useState<SubmissionListItem[]>([])
  const [approvals, setApprovals] = useState<Page>({ items: [], total: 0 })
  const [loadingInbox, setLoading] = useState(true)
  const [inboxError, setError] = useState(false)
  const [offset, setOffset] = useState(0)
  const seq = useRef(0)
  const loadInboxAndSubs = useCallback(async (start = 0) => {
    const ticket = ++seq.current
    setLoading(true)
    try {
      const [recent, review, waiting, page] = await Promise.all([
        api.listSubmissions(),
        api.listSubmissions({ status_filter: 'review_needed' }),
        api.listSubmissions({ status_filter: 'pending_agent' }),
        request<Page>('/api/v1/agent-bridge/approvals?limit=30&offset=' + start),
      ])
      if (ticket !== seq.current) return
      setOffset(start)
      setSubmissions(recent)
      setPending([...new Map([...review, ...waiting].map((s) => [s.id, s])).values()])
      setApprovals(page)
      setError(false)
    } catch {
      if (ticket === seq.current) setError(true)
    } finally {
      if (ticket === seq.current) setLoading(false)
    }
  }, [])
  useEffect(() => {
    void loadInboxAndSubs()
    return () => { seq.current++ }
  }, [tab, loadInboxAndSubs])
  return {
    submissions, pendingSubmissions, pendingApprovalJobs: approvals.items, approvalTotal: approvals.total,
    offset, inboxCount: pendingSubmissions.length + approvals.total, loadingInbox, inboxError, loadInboxAndSubs,
  }
}
