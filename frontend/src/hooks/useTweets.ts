import { useEffect, useMemo, useRef, useState } from 'react'
import type { Tweet } from '../types'

// X re-sends the like and view counts of every recent post every few seconds, as
// ~70 events within a second or two. Applying them together redraws once.
const LIVE_BATCH_MS = 1000

/** Post time in ms; the API's times are UTC even when they carry no offset. */
const createdAtMs = ({ created_at: at }: Tweet) =>
  Date.parse(/(z|[+-]\d{2}:\d{2})$/i.test(at ?? '') ? at : `${at}Z`)

/** Refresh known tweets in place and put new ones on top. */
function applyLive(current: Tweet[], updates: Map<number, Tweet>): Tweet[] {
  const fresh = new Map(updates)
  const refreshed = current.map((tweet) => {
    const update = fresh.get(tweet.id)
    if (!update) return tweet
    fresh.delete(tweet.id)
    return { ...tweet, ...update }
  })
  // New counts for a post older than anything loaded aren't news: it is either
  // on a page still to come or outside the window.
  const oldest = current.length > 0 ? createdAtMs(current[current.length - 1]) : NaN
  const added = [...fresh.values()].filter((tweet) => !(createdAtMs(tweet) < oldest))
  return [...added.reverse(), ...refreshed]
}

/**
 * Loads tweets from /api/posts using a time window (24h by default), showing each page as it
 * arrives, supports pagination, and subscribes to /api/stream via SSE.
 * Dedups by tweet.id and keeps up to `maxItems` live tweets in memory.
 */
export function useTweets(
  apiBase = '',
  maxItems = 2000,
  pageSize = 200,
  optionsOnly = false,
  sinceHours: number | null = 24
) {
  const [tweets, setTweets] = useState<Tweet[]>([])
  const [hasMore, setHasMore] = useState(true)
  // Starts true so the first render shows the loading state, not "no tweets".
  const [isInitialLoading, setIsInitialLoading] = useState(true)
  const [loadError, setLoadError] = useState(false)
  const [isLoadingOlder, setIsLoadingOlder] = useState(false)
  const [lastLoadDurationMs, setLastLoadDurationMs] = useState<number | null>(null)
  const [lastLoadedCount, setLastLoadedCount] = useState(0)
  // Tweets that arrived live while the first page was still being fetched.
  const earlyLive = useRef<Map<number, Tweet> | null>(null)
  const loadingOlderRef = useRef(false)

  const buildPostsQuery = (beforeId?: number) => {
    const params = new URLSearchParams()
    params.set('limit', String(pageSize))
    if (beforeId !== undefined) params.set('before_id', String(beforeId))
    if (sinceHours !== null) params.set('since_hours', String(sinceHours))
    if (optionsOnly) params.set('options_only', 'true')
    return params.toString()
  }

  const isWithinWindow = (tweet: Tweet, cutoffMs: number | null) => {
    if (cutoffMs === null) return true
    const createdAtMs = Date.parse(tweet.created_at)
    return !Number.isFinite(createdAtMs) || createdAtMs >= cutoffMs
  }

  const shouldContinuePaging = (page: Tweet[], cutoffMs: number | null) => {
    if (cutoffMs === null) return false
    if (page.length < pageSize) return false
    const oldest = page[page.length - 1]
    return oldest ? isWithinWindow(oldest, cutoffMs) : false
  }

  const fetchPage = async (beforeId?: number) => {
    const query = buildPostsQuery(beforeId)
    const r = await fetch(`${apiBase}/api/posts?${query}`, {
      credentials: 'include',
    })
    if (!r.ok) throw new Error(`/api/posts returned ${r.status}`)
    const page: unknown = await r.json()
    return Array.isArray(page) ? (page as Tweet[]) : []
  }

  // initial load
  useEffect(() => {
    let cancelled = false
    setIsInitialLoading(true)
    setLoadError(false)
    earlyLive.current = new Map()
    ;(async () => {
      const startedAt = globalThis.performance?.now?.() ?? Date.now()
      try {
        const cutoffMs = sinceHours !== null ? Date.now() - sinceHours * 60 * 60 * 1000 : null
        const loaded = new Map<number, Tweet>()
        let beforeId: number | undefined = undefined

        while (true) {
          const page = await fetchPage(beforeId)
          if (cancelled) return

          const fresh = page.filter(
            (tweet) => isWithinWindow(tweet, cutoffMs) && !loaded.has(tweet.id)
          )
          for (const tweet of fresh) loaded.set(tweet.id, tweet)

          // The first page replaces the previous window's tweets, the others
          // go below it, so the newest tweets never wait for the oldest.
          const early = earlyLive.current
          earlyLive.current = null
          if (early) {
            setTweets(applyLive(fresh, early))
          } else if (fresh.length > 0) {
            setTweets((prev) => {
              const seen = new Set(prev.map((t) => t.id))
              return [...prev, ...fresh.filter((t) => !seen.has(t.id))]
            })
          }

          if (!shouldContinuePaging(page, cutoffMs)) {
            break
          }

          beforeId = page[page.length - 1]?.id
          if (!beforeId) {
            break
          }
        }

        const endedAt = globalThis.performance?.now?.() ?? Date.now()
        setLastLoadedCount(loaded.size)
        setLastLoadDurationMs(Math.max(0, Math.round(endedAt - startedAt)))
        setHasMore(sinceHours === null && loaded.size === pageSize)
      } catch (e) {
        if (cancelled) return
        console.error('initial load failed', e)
        setLoadError(true)
        setLastLoadedCount(0)
        setHasMore(false)
      } finally {
        if (!cancelled) {
          earlyLive.current = null
          setIsInitialLoading(false)
        }
      }
    })()
    return () => {
      cancelled = true
    }
  }, [apiBase, optionsOnly, pageSize, sinceHours])

  const loadOlder = async () => {
    if (loadingOlderRef.current || !hasMore) return

    const oldest = tweets[tweets.length - 1]
    if (!oldest?.id) {
      setHasMore(false)
      return
    }

    loadingOlderRef.current = true
    setIsLoadingOlder(true)

    try {
      const older = await fetchPage(oldest.id)

      setTweets((prev) => {
        const seen = new Set(prev.map((t) => t.id))
        const fresh = older.filter((t) => !seen.has(t.id))
        const next = [...prev, ...fresh]
        return next.slice(0, maxItems)
      })

      setHasMore(older.length === pageSize)
    } catch (e) {
      console.error('older page load failed', e)
      setHasMore(false)
    } finally {
      loadingOlderRef.current = false
      setIsLoadingOlder(false)
    }
  }

  // live updates
  useEffect(() => {
    const optionsQuery = optionsOnly ? '?options_only=true' : ''
    const es = new EventSource(`${apiBase}/api/stream${optionsQuery}`, { withCredentials: true })
    let pending = new Map<number, Tweet>()
    let timer: ReturnType<typeof setTimeout> | null = null

    const flush = () => {
      const updates = pending
      pending = new Map()
      if (updates.size === 0) {
        timer = null
        return
      }
      timer = setTimeout(flush, LIVE_BATCH_MS)
      if (earlyLive.current) {
        for (const [id, tweet] of updates) earlyLive.current.set(id, tweet)
      }
      setTweets((prev) => applyLive(prev, updates).slice(0, maxItems))
    }

    es.onmessage = (ev) => {
      try {
        const t: Tweet = JSON.parse(ev.data)
        pending.set(t.id, { ...pending.get(t.id), ...t })
      } catch (e) {
        console.error('error parsing event', e)
        return
      }
      // The first event shows at once; those right behind it go in one batch.
      if (timer === null) flush()
    }
    es.onerror = () => {
      // Default EventSource will auto-reconnect; you could also show a small banner.
    }
    return () => {
      es.close()
      if (timer !== null) clearTimeout(timer)
    }
  }, [apiBase, maxItems, optionsOnly])

  return useMemo(
    () => ({
      tweets,
      hasMore,
      isInitialLoading,
      loadError,
      isLoadingOlder,
      loadOlder,
      lastLoadDurationMs,
      lastLoadedCount,
    }),
    [tweets, hasMore, isInitialLoading, loadError, isLoadingOlder, lastLoadDurationMs, lastLoadedCount]
  )
}