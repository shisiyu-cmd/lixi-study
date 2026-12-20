import { useEffect, useState } from 'react'
import { request } from '../../lib/api'

export function useData<T>(path: string | null, nonce = 0, keep = false) {
  const [result, setResult] = useState<{ path: string; nonce: number; data?: T; error: string }>()
  useEffect(() => {
    if (path === null) return
    let active = true
    request<T>('/api/v1' + path)
      .then((data) => {
        if (active) setResult({ path, nonce, data, error: '' })
      })
      .catch((e) => {
        if (active)
          setResult((previous) => ({
            path,
            nonce,
            error: e.message,
            data: keep && previous?.path === path ? previous.data : undefined,
          }))
      })
    return () => {
      active = false
    }
  }, [path, nonce, keep])

  // Only a refresh of the same resource can reuse its last response.
  const current = result?.path === path && result.nonce === nonce
  return {
    data: current || (keep && result?.path === path) ? result?.data : undefined,
    error: current ? result.error : '',
  }
}
