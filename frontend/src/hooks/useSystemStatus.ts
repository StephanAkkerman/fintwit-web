import { useEffect, useState } from 'react'
import type { SystemStatus } from '../types'

const POLL_INTERVAL_MS = 60_000

/** Polls every background job and data source while the status page is open. */
export function useSystemStatus() {
  const [status, setStatus] = useState<SystemStatus | null>(null)
  const [error, setError] = useState(false)

  useEffect(() => {
    let cancelled = false

    const load = () => {
      fetch('/api/system/status')
        .then((res) => {
          if (!res.ok) throw new Error('system status fetch failed')
          return res.json() as Promise<SystemStatus>
        })
        .then((payload) => {
          if (cancelled) return
          setStatus(payload)
          setError(false)
        })
        .catch(() => {
          if (!cancelled) setError(true)
        })
    }

    load()
    const id = setInterval(load, POLL_INTERVAL_MS)
    return () => {
      cancelled = true
      clearInterval(id)
    }
  }, [])

  return { status, error }
}
