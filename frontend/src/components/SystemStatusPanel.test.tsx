import { render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { BackendStatus, MonitorRow } from '../types'
import SystemStatusPanel from './SystemStatusPanel'

const row = (fields: Partial<MonitorRow>): MonitorRow => ({
  key: 'job',
  label: 'Job',
  state: 'ok',
  last_attempt: null,
  last_success: '2026-12-31T12:00:00Z',
  failing_since: null,
  failures: 0,
  last_error: null,
  first_error: null,
  duration_ms: null,
  ...fields,
})

const BACKEND: BackendStatus = {
  started_at: '2026-12-29T09:45:59Z',
  unexpected_restarts_24h: 0,
  last_unexpected_restart: null,
  peak_memory_mb: 6239,
  rss_mb: 2048,
  host: { total_mb: 8192, available_mb: 1024, swap_used_mb: 0 },
  restarts: [
    {
      last_seen: '2026-12-29T09:44:00Z',
      restarted_at: '2026-12-29T09:45:59Z',
      peak_memory_mb: 2000,
      host: null,
      unexpected: false,
    },
    {
      last_seen: '2026-12-28T12:44:23Z',
      restarted_at: '2026-12-28T12:46:00Z',
      peak_memory_mb: 6239,
      host: null,
      unexpected: true,
    },
  ],
}

const answer = (body: unknown, ok = true) =>
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok, json: async () => body })))

afterEach(() => vi.unstubAllGlobals())

describe('SystemStatusPanel', () => {
  it('lists failing jobs first, with the error that started it', async () => {
    answer({
      jobs: [
        row({ key: 'a', label: 'Healthy job' }),
        row({
          key: 'b',
          label: 'Flex',
          state: 'failing',
          failures: 9,
          failing_since: '2026-12-17T12:00:00Z',
          last_error: 'Too many failed attempts',
          first_error: 'Token has expired',
        }),
      ],
      sources: [row({ key: 'c', label: 'Treemap', state: 'unknown', last_success: null })],
    })
    render(<SystemStatusPanel backend={null} />)

    expect(await screen.findByText('First error: Token has expired')).toBeInTheDocument()
    expect(screen.getByText(/9 tries/)).toBeInTheDocument()
    expect(screen.getAllByRole('listitem')[0]).toHaveTextContent('Flex')
    expect(screen.getByText('Not used yet')).toBeInTheDocument()
  })

  it('separates crashes from normal restarts', async () => {
    answer({ jobs: [], sources: [] })
    render(<SystemStatusPanel backend={BACKEND} />)

    expect(await screen.findByText('Background jobs')).toBeInTheDocument()
    expect(screen.getByText('Crash')).toBeInTheDocument()
    expect(screen.getByText('Normal restart')).toBeInTheDocument()
    expect(screen.getByText('1.0 GB of 8.0 GB')).toBeInTheDocument()
  })

  it('says so when the status cannot be loaded', async () => {
    answer({}, false)
    render(<SystemStatusPanel backend={null} />)

    expect(await screen.findByRole('alert')).toHaveTextContent('could not be refreshed')
  })
})
