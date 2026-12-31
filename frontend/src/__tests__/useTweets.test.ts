import { act, renderHook, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useTweets } from '../hooks/useTweets'
import type { Tweet } from '../types'

const makeTweet = (id: number): Tweet => ({
  id,
  text: `Tweet ${id}`,
  user_name: 'User',
  user_screen_name: 'user',
  user_img: '',
  url: `https://x.com/user/status/${id}`,
  created_at: new Date().toISOString(),
  replies: 0,
  likes: 0,
  views: 0,
  retweets: 0,
  media: [],
  tickers: [],
  hashtags: [],
  title: '',
  media_types: [],
})

// Minimal EventSource mock
class MockEventSource {
  static instances: MockEventSource[] = []
  onmessage: ((ev: MessageEvent) => void) | null = null
  onerror: (() => void) | null = null
  close = vi.fn()

  constructor(public url: string, _init?: EventSourceInit) {
    MockEventSource.instances.push(this)
  }

  emit(data: unknown) {
    this.onmessage?.({ data: JSON.stringify(data) } as MessageEvent)
  }
}

describe('useTweets', () => {
  beforeEach(() => {
    MockEventSource.instances = []
    vi.stubGlobal('EventSource', MockEventSource)
    vi.stubGlobal('fetch', vi.fn())
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('loads initial tweets from /api/posts', async () => {
    const initialData = [makeTweet(1), makeTweet(2)]
    vi.mocked(fetch).mockResolvedValueOnce({
      ok: true,
      json: async () => initialData,
    } as Response)

    const { result } = renderHook(() => useTweets(''))

    await waitFor(() => expect(result.current.tweets).toHaveLength(2))
    expect(fetch).toHaveBeenCalledWith('/api/posts?limit=200&since_hours=24', { credentials: 'include' })
    expect(result.current.tweets[0].id).toBe(1)
    expect(result.current.tweets[1].id).toBe(2)
  })

  it('uses selected lookback window and reloads when it changes', async () => {
    vi.mocked(fetch)
      .mockResolvedValueOnce({ ok: true, json: async () => [makeTweet(1)] } as Response)
      .mockResolvedValueOnce({ ok: true, json: async () => [makeTweet(2)] } as Response)

    const { result, rerender } = renderHook(
      ({ hours }) => useTweets('', 2000, 200, false, hours),
      { initialProps: { hours: 48 as number | null } }
    )

    await waitFor(() => expect(result.current.tweets[0]?.id).toBe(1))
    expect(fetch).toHaveBeenNthCalledWith(1, '/api/posts?limit=200&since_hours=48', {
      credentials: 'include',
    })

    rerender({ hours: 168 })

    await waitFor(() => expect(result.current.tweets[0]?.id).toBe(2))
    expect(fetch).toHaveBeenNthCalledWith(2, '/api/posts?limit=200&since_hours=168', {
      credentials: 'include',
    })
  })

  it('keeps paging until the lookback window is fully loaded', async () => {
    const now = Date.now()
    const within24h = new Date(now - 2 * 60 * 60 * 1000).toISOString()
    const justInside24h = new Date(now - 23 * 60 * 60 * 1000).toISOString()
    const justOutside24h = new Date(now - 25 * 60 * 60 * 1000).toISOString()

    const firstPage = [
      { ...makeTweet(3), created_at: within24h },
      { ...makeTweet(2), created_at: justInside24h },
    ]
    const secondPage = [
      { ...makeTweet(1), created_at: justInside24h },
      { ...makeTweet(0), created_at: justOutside24h },
    ]

    vi.mocked(fetch)
      .mockResolvedValueOnce({ ok: true, json: async () => firstPage } as Response)
      .mockResolvedValueOnce({ ok: true, json: async () => secondPage } as Response)

    const { result } = renderHook(() => useTweets('', 2000, 2, false, 24))

    await waitFor(() => expect(result.current.tweets).toHaveLength(3))
    expect(fetch).toHaveBeenNthCalledWith(1, '/api/posts?limit=2&since_hours=24', {
      credentials: 'include',
    })
    expect(fetch).toHaveBeenNthCalledWith(2, '/api/posts?limit=2&before_id=2&since_hours=24', {
      credentials: 'include',
    })
    expect(result.current.tweets.map((tweet) => tweet.id)).toEqual([3, 2, 1])
  })

  it('loads older tweets using before_id pagination', async () => {
    const initialData = [makeTweet(5), makeTweet(4)]
    const olderData = [makeTweet(3), makeTweet(2)]
    vi.mocked(fetch)
      .mockResolvedValueOnce({ ok: true, json: async () => initialData } as Response)
      .mockResolvedValueOnce({ ok: true, json: async () => olderData } as Response)

    const { result } = renderHook(() => useTweets('', 2000, 2, false, null))
    await waitFor(() => expect(result.current.tweets).toHaveLength(2))

    await act(async () => {
      await result.current.loadOlder()
    })

    await waitFor(() => expect(result.current.tweets).toHaveLength(4))
    expect(fetch).toHaveBeenNthCalledWith(2, '/api/posts?limit=2&before_id=4', {
      credentials: 'include',
    })
    expect(result.current.tweets.map((t) => t.id)).toEqual([5, 4, 3, 2])
  })

  it('prepends new tweet received via SSE', async () => {
    const initialData = [makeTweet(1)]
    vi.mocked(fetch).mockResolvedValueOnce({
      ok: true,
      json: async () => initialData,
    } as Response)

    const { result } = renderHook(() => useTweets(''))
    await waitFor(() => expect(result.current.tweets).toHaveLength(1))

    const [es] = MockEventSource.instances
    act(() => {
      es.emit(makeTweet(2))
    })

    await waitFor(() => expect(result.current.tweets).toHaveLength(2))
    expect(result.current.tweets[0].id).toBe(2)
  })

  it('deduplicates tweets with the same id', async () => {
    const initialData = [makeTweet(1)]
    vi.mocked(fetch).mockResolvedValueOnce({
      ok: true,
      json: async () => initialData,
    } as Response)

    const { result } = renderHook(() => useTweets(''))
    await waitFor(() => expect(result.current.tweets).toHaveLength(1))

    const [es] = MockEventSource.instances
    act(() => {
      es.emit({ ...makeTweet(1), text: 'Updated Tweet 1' }) // duplicate ID update
    })

    // Still only one tweet, but with refreshed content
    expect(result.current.tweets).toHaveLength(1)
    expect(result.current.tweets[0].text).toBe('Updated Tweet 1')
  })

  it('reports loading from the first render until the backend answers', async () => {
    let resolve!: (r: Response) => void
    vi.mocked(fetch).mockReturnValueOnce(new Promise<Response>((r) => (resolve = r)))

    const { result } = renderHook(() => useTweets(''))
    expect(result.current.isInitialLoading).toBe(true)

    resolve({ ok: true, json: async () => [] } as Response)
    await waitFor(() => expect(result.current.isInitialLoading).toBe(false))
    expect(result.current.loadError).toBe(false)
  })

  it('flags a failed initial load instead of an empty timeline', async () => {
    vi.mocked(fetch).mockResolvedValueOnce({ ok: false, status: 503, json: async () => ({}) } as Response)
    vi.spyOn(console, 'error').mockImplementation(() => {})

    const { result } = renderHook(() => useTweets(''))

    await waitFor(() => expect(result.current.loadError).toBe(true))
    expect(result.current.isInitialLoading).toBe(false)
    expect(result.current.tweets).toHaveLength(0)
  })

  it('caps the list at maxItems', async () => {
    vi.mocked(fetch).mockResolvedValueOnce({
      ok: true,
      json: async () => [],
    } as Response)

    const { result } = renderHook(() => useTweets('', 3))
    await waitFor(() => expect(result.current.tweets).toHaveLength(0))

    const [es] = MockEventSource.instances
    act(() => {
      es.emit(makeTweet(1))
      es.emit(makeTweet(2))
      es.emit(makeTweet(3))
      es.emit(makeTweet(4))
    })

    await waitFor(() => expect(result.current.tweets.length).toBeLessThanOrEqual(3))
  })

  it('shows the first page while older pages are still loading', async () => {
    let resolveSecond!: (r: Response) => void
    vi.mocked(fetch)
      .mockResolvedValueOnce({ ok: true, json: async () => [makeTweet(4), makeTweet(3)] } as Response)
      .mockReturnValueOnce(new Promise<Response>((r) => (resolveSecond = r)))

    const { result } = renderHook(() => useTweets('', 2000, 2, false, 24))

    await waitFor(() => expect(result.current.tweets.map((t) => t.id)).toEqual([4, 3]))
    expect(result.current.isInitialLoading).toBe(true)

    resolveSecond({ ok: true, json: async () => [makeTweet(2)] } as Response)
    await waitFor(() => expect(result.current.tweets.map((t) => t.id)).toEqual([4, 3, 2]))
    expect(result.current.isInitialLoading).toBe(false)
  })

  it('keeps a tweet that arrives live before the first page', async () => {
    let resolve!: (r: Response) => void
    vi.mocked(fetch).mockReturnValueOnce(new Promise<Response>((r) => (resolve = r)))
    const { result } = renderHook(() => useTweets(''))

    act(() => MockEventSource.instances[0].emit(makeTweet(9)))
    const earlier = new Date(Date.now() - 60_000).toISOString()
    resolve({
      ok: true,
      json: async () => [{ ...makeTweet(8), created_at: earlier }],
    } as Response)

    await waitFor(() => expect(result.current.tweets.map((t) => t.id)).toEqual([9, 8]))
  })

  it('applies a burst of live updates in one go and leaves other tweets untouched', async () => {
    vi.mocked(fetch).mockResolvedValueOnce({
      ok: true,
      json: async () => [makeTweet(3), makeTweet(2), makeTweet(1)],
    } as Response)
    let renders = 0
    const { result } = renderHook(() => {
      renders += 1
      return useTweets('')
    })
    await waitFor(() => expect(result.current.tweets).toHaveLength(3))

    vi.useFakeTimers()
    try {
      const untouched = result.current.tweets[2]
      const before = renders
      const [es] = MockEventSource.instances
      for (let i = 1; i <= 20; i += 1) {
        act(() => es.emit({ ...makeTweet(i % 2 ? 3 : 2), likes: i }))
      }
      act(() => vi.advanceTimersByTime(1000))

      expect(renders - before).toBeLessThanOrEqual(2)
      expect(result.current.tweets.map((t) => t.likes)).toEqual([19, 20, 0])
      expect(result.current.tweets[2]).toBe(untouched)
    } finally {
      vi.useRealTimers()
    }
  })

  it('ignores new counts for a post older than the loaded window', async () => {
    vi.mocked(fetch).mockResolvedValueOnce({ ok: true, json: async () => [makeTweet(5)] } as Response)
    const { result } = renderHook(() => useTweets(''))
    await waitFor(() => expect(result.current.tweets).toHaveLength(1))

    const old = new Date(Date.now() - 48 * 60 * 60 * 1000).toISOString()
    act(() => MockEventSource.instances[0].emit({ ...makeTweet(1), created_at: old }))

    expect(result.current.tweets.map((t) => t.id)).toEqual([5])
  })

  it('closes the EventSource on unmount', async () => {
    vi.mocked(fetch).mockResolvedValueOnce({
      ok: true,
      json: async () => [],
    } as Response)

    const { unmount } = renderHook(() => useTweets(''))
    await waitFor(() => MockEventSource.instances.length > 0)

    unmount()
    expect(MockEventSource.instances[0].close).toHaveBeenCalled()
  })

  it('uses options-only feed params when optionsOnly is enabled', async () => {
    const initialData = [makeTweet(10)]
    const olderData = [makeTweet(9)]
    vi.mocked(fetch)
      .mockResolvedValueOnce({ ok: true, json: async () => initialData } as Response)
      .mockResolvedValueOnce({ ok: true, json: async () => olderData } as Response)

    const { result } = renderHook(() => useTweets('', 2000, 1, true, null))

    await waitFor(() => expect(result.current.tweets).toHaveLength(1))
    expect(fetch).toHaveBeenNthCalledWith(1, '/api/posts?limit=1&options_only=true', {
      credentials: 'include',
    })
    expect(MockEventSource.instances[0].url).toBe('/api/stream?options_only=true')

    await act(async () => {
      await result.current.loadOlder()
    })

    expect(fetch).toHaveBeenNthCalledWith(
      2,
      '/api/posts?limit=1&before_id=10&options_only=true',
      {
        credentials: 'include',
      }
    )
  })
})
