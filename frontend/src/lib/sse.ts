import { authorized } from './api'

export interface StreamSSEOptions {
  method?: 'GET' | 'POST'
  body?: unknown
  signal?: AbortSignal
  onOpen?: () => void
  onEvent: (eventName: string, data: unknown) => void
}

/**
 * Fetch-based Server-Sent Events (SSE) consumer carrying standard Authorization,
 * X-Tenant-Id, and X-Portal headers. Safely handles chunk splits, CRLF, comments,
 * and AbortController cancellation.
 */
export async function streamSSE(path: string, opts: StreamSSEOptions): Promise<void> {
  const init: RequestInit = {
    method: opts.method || 'GET',
    signal: opts.signal,
    headers: { Accept: 'text/event-stream' },
  }
  if (opts.body !== undefined) {
    init.body = opts.body instanceof FormData ? opts.body : JSON.stringify(opts.body)
  }

  const resp = await authorized(path, init)
  opts.onOpen?.()
  const reader = resp.body?.getReader()
  if (!reader) return

  const decoder = new TextDecoder()
  let buffer = ''

  const dispatchFrame = (rawFrame: string) => {
    const lines = rawFrame.split(/\r?\n/)
    let eventName = 'message'
    const dataLines: string[] = []
    for (const line of lines) {
      if (!line || line.startsWith(':')) continue
      if (line.startsWith('event:')) {
        eventName = line.slice(6).trim() || 'message'
      } else if (line.startsWith('data:')) {
        dataLines.push(line.slice(5).trimStart())
      }
    }
    if (dataLines.length === 0) return
    const joined = dataLines.join('\n')
    try {
      opts.onEvent(eventName, JSON.parse(joined))
    } catch {
      opts.onEvent(eventName, joined)
    }
  }

  try {
    while (true) {
      const { value, done } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      const parts = buffer.split(/\r?\n\r?\n/)
      buffer = parts.pop() || ''
      for (const frame of parts) {
        if (frame.trim()) dispatchFrame(frame)
      }
    }
    if (buffer.trim()) dispatchFrame(buffer)
  } finally {
    try {
      reader.releaseLock()
    } catch {
      // ignore
    }
  }
}
