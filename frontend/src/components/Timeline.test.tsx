import { act, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { Tweet } from '../types'
import Timeline, { TIMELINE_STEP } from './Timeline'

const cardRenders = vi.hoisted(() => ({ ids: [] as number[] }))
vi.mock('./TweetCard', () => ({
  default: ({ t }: { t: Tweet }) => {
    cardRenders.ids.push(t.id)
    return <article>{t.text}</article>
  },
}))

let reachEnd: () => void
class MockIntersectionObserver {
  constructor(callback: IntersectionObserverCallback) {
    reachEnd = () =>
      callback([{ isIntersecting: true } as IntersectionObserverEntry], this as never)
  }
  observe = vi.fn()
  disconnect = vi.fn()
}

const tweets = Array.from({ length: TIMELINE_STEP * 2 + 5 }, (_, i) => ({
  id: 1000 - i,
  text: `Tweet ${i}`,
})) as Tweet[]

const props = {
  onTickerSelect: vi.fn(),
  onUserSelect: vi.fn(),
  portfolioLookup: () => null,
  optionsMode: false,
}

describe('Timeline', () => {
  beforeEach(() => {
    cardRenders.ids = []
    vi.stubGlobal('IntersectionObserver', MockIntersectionObserver)
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: false }))
  })
  afterEach(() => vi.unstubAllGlobals())

  it('draws the first cards and adds more near the end', () => {
    render(
      <Timeline {...props} tweets={tweets} resetKey="home">
        the end
      </Timeline>
    )
    expect(screen.getAllByRole('article')).toHaveLength(TIMELINE_STEP)
    expect(screen.queryByText('the end')).not.toBeInTheDocument()

    act(() => reachEnd())
    expect(screen.getAllByRole('article')).toHaveLength(TIMELINE_STEP * 2)

    act(() => reachEnd())
    expect(screen.getAllByRole('article')).toHaveLength(tweets.length)
    expect(screen.getByText('the end')).toBeInTheDocument()
  })

  it('starts again from the first cards when the filter changes', () => {
    const { rerender } = render(<Timeline {...props} tweets={tweets} resetKey="home" />)
    act(() => reachEnd())
    rerender(<Timeline {...props} tweets={tweets} resetKey="crypto" />)
    expect(screen.getAllByRole('article')).toHaveLength(TIMELINE_STEP)
  })

  it('redraws only the card whose tweet changed', () => {
    const { rerender } = render(<Timeline {...props} tweets={tweets} resetKey="home" />)
    cardRenders.ids = []
    const next = tweets.map((t, i) => (i === 3 ? { ...t, likes: 5 } : t))
    rerender(<Timeline {...props} tweets={next} resetKey="home" />)
    expect(cardRenders.ids).toEqual([997])
  })
})
