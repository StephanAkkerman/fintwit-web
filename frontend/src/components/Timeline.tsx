import { memo, useEffect, useMemo, useRef, useState } from 'react'
import type { Tweet } from '../types'
import type { PortfolioTickerLookup } from '../hooks/usePortfolioTickers'
import { useMentionFrequency } from '../hooks/useMentionFrequency'
import { useTraderCredibility } from '../hooks/useTraderCredibility'
import ErrorBoundary from './ErrorBoundary'
import TweetCard from './TweetCard'

/** Cards added each time the reader gets near the end of the drawn ones. */
export const TIMELINE_STEP = 30
/** How far below the screen the next cards are drawn, so scrolling never waits. */
const DRAW_AHEAD = '2000px 0px'

// A like or view update replaces one tweet object and leaves the others as they
// were, so memo redraws that one card instead of the whole timeline.
const MemoTweetCard = memo(TweetCard)

/**
 * Draws the newest tweets first and more as the reader scrolls down. A 24h
 * window is ~800 cards (~50k DOM nodes); drawing them all froze the page on
 * every live update.
 */
function Timeline({
  tweets,
  resetKey,
  onTickerSelect,
  onUserSelect,
  portfolioLookup,
  optionsMode,
  children,
}: {
  tweets: Tweet[]
  /** A change (other route or filter) starts again from the first cards. */
  resetKey: string
  onTickerSelect: (ticker: string) => void
  onUserSelect: (user: string) => void
  portfolioLookup: PortfolioTickerLookup
  optionsMode: boolean
  /** Shown under the last tweet, once all of them are drawn. */
  children?: React.ReactNode
}) {
  // Without IntersectionObserver nothing can ask for more, so draw everything.
  const canGrow = typeof IntersectionObserver !== 'undefined'
  const [drawn, setDrawn] = useState({ key: resetKey, count: TIMELINE_STEP })
  const count = drawn.key === resetKey ? drawn.count : TIMELINE_STEP
  const allDrawn = !canGrow || count >= tweets.length
  const visible = useMemo(
    () => (allDrawn ? tweets : tweets.slice(0, count)),
    [tweets, count, allDrawn]
  )

  const sentinel = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (allDrawn || !sentinel.current) return
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          setDrawn({ key: resetKey, count: count + TIMELINE_STEP })
        }
      },
      { rootMargin: DRAW_AHEAD }
    )
    observer.observe(sentinel.current)
    return () => observer.disconnect()
  }, [allDrawn, count, resetKey])

  const mentionLookup = useMentionFrequency(visible)
  const traderLookup = useTraderCredibility(visible)

  return (
    <>
      {visible.map((t) => (
        // Per card: tweet payloads vary with upstream, and one malformed post
        // should cost its own card, not the timeline.
        <ErrorBoundary key={t.id} label="This tweet" compact>
          <MemoTweetCard
            t={t}
            onTickerSelect={onTickerSelect}
            onUserSelect={onUserSelect}
            mentionLookup={mentionLookup}
            portfolioLookup={portfolioLookup}
            traderLookup={traderLookup}
            optionsMode={optionsMode}
          />
        </ErrorBoundary>
      ))}
      {allDrawn ? children : <div ref={sentinel} aria-hidden="true" className="h-px" />}
    </>
  )
}

export default Timeline
