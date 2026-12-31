import { useSystemStatus } from '../hooks/useSystemStatus'
import type { BackendStatus, MonitorRow, MonitorState } from '../types'
import { formatMemory, formatStarted } from './BackendStatusLine'

const CARD =
  'rounded-2xl border border-zinc-200 bg-white p-4 shadow-sm dark:border-zinc-800 dark:bg-zinc-900'
const HEADING = 'text-sm font-semibold uppercase tracking-wider text-zinc-500'

const BAD = 'bg-rose-100 text-rose-800 dark:bg-rose-950 dark:text-rose-300'
const WARN = 'bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300'
const GOOD = 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300'
const NEUTRAL = 'bg-zinc-100 text-zinc-600 dark:bg-zinc-800 dark:text-zinc-400'

// Listed in this order, so whatever needs attention comes first.
const STATES: Record<MonitorState, { label: string; tone: string; rank: number }> = {
  stopped: { label: 'Stopped', tone: BAD, rank: 0 },
  failing: { label: 'Failing', tone: BAD, rank: 0 },
  stale: { label: 'Overdue', tone: WARN, rank: 1 },
  starting: { label: 'Starting', tone: NEUTRAL, rank: 2 },
  ok: { label: 'Working', tone: GOOD, rank: 3 },
  unknown: { label: 'Not used yet', tone: NEUTRAL, rank: 4 },
  off: { label: 'Off', tone: NEUTRAL, rank: 5 },
}

function describe(row: MonitorRow): string {
  if (row.state === 'off') return 'Switched off'
  if (row.state === 'unknown') return 'Nothing has asked for it yet'
  const parts = [row.last_success ? `Last worked ${formatStarted(row.last_success)}` : 'No success on record']
  if (row.failing_since) {
    parts.push(
      `failing since ${formatStarted(row.failing_since)} (${row.failures} ${row.failures === 1 ? 'try' : 'tries'})`,
    )
  }
  if (row.duration_ms != null) parts.push(`took ${(row.duration_ms / 1000).toFixed(1)}s`)
  return parts.join(' · ')
}

function Rows({ rows }: { rows: MonitorRow[] }) {
  const sorted = [...rows].sort((a, b) => STATES[a.state].rank - STATES[b.state].rank)
  return (
    <ul className="mt-3 divide-y divide-zinc-200 dark:divide-zinc-800">
      {sorted.map((row) => (
        <li key={row.key} className="flex items-start justify-between gap-3 py-2">
          <div className="min-w-0">
            <p className="text-sm font-semibold">{row.label}</p>
            <p className="text-xs text-zinc-500">{describe(row)}</p>
            {row.last_error && (
              <p className="mt-0.5 break-words text-xs text-rose-700 dark:text-rose-300">{row.last_error}</p>
            )}
            {row.first_error && row.first_error !== row.last_error && (
              <p className="mt-0.5 break-words text-xs text-zinc-500">First error: {row.first_error}</p>
            )}
          </div>
          <span className={`shrink-0 rounded-full px-2 py-0.5 text-xs font-semibold ${STATES[row.state].tone}`}>
            {STATES[row.state].label}
          </span>
        </li>
      ))}
    </ul>
  )
}

function BackendCard({ backend }: { backend: BackendStatus }) {
  const { host, restarts = [] } = backend
  const figures = [
    ['Running since', backend.started_at ? formatStarted(backend.started_at) : null],
    ['Memory now', backend.rss_mb != null ? formatMemory(backend.rss_mb) : null],
    ['Peak memory', backend.peak_memory_mb != null ? formatMemory(backend.peak_memory_mb) : null],
    [
      'Free on the machine',
      host?.available_mb != null && host.total_mb != null
        ? `${formatMemory(host.available_mb)} of ${formatMemory(host.total_mb)}`
        : null,
    ],
    ['Swap in use', host?.swap_used_mb != null ? formatMemory(host.swap_used_mb) : null],
  ].filter(([, value]) => value != null)

  return (
    <section className={CARD}>
      <h2 className={HEADING}>Backend</h2>
      <dl className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-3">
        {figures.map(([label, value]) => (
          <div key={label}>
            <dt className="text-xs text-zinc-500">{label}</dt>
            <dd className="text-sm font-semibold">{value}</dd>
          </div>
        ))}
      </dl>
      <h3 className="mt-4 text-xs font-semibold text-zinc-500">Restarts in the last 7 days</h3>
      {restarts.length === 0 ? (
        <p className="mt-1 text-sm">None</p>
      ) : (
        <ul className="mt-1 max-h-64 divide-y divide-zinc-200 overflow-y-auto dark:divide-zinc-800">
          {restarts.map((restart) => (
            <li key={restart.restarted_at} className="flex items-start justify-between gap-3 py-2">
              <div>
                <p className="text-sm">{formatStarted(restart.restarted_at)}</p>
                <p className="text-xs text-zinc-500">
                  {[
                    restart.last_seen && `last seen ${formatStarted(restart.last_seen)}`,
                    restart.peak_memory_mb != null && `peak memory ${formatMemory(restart.peak_memory_mb)}`,
                    restart.host?.available_mb != null &&
                      `${formatMemory(restart.host.available_mb)} free on the machine`,
                  ]
                    .filter(Boolean)
                    .join(' · ')}
                </p>
              </div>
              <span
                className={`shrink-0 rounded-full px-2 py-0.5 text-xs font-semibold ${restart.unexpected ? BAD : NEUTRAL}`}
              >
                {restart.unexpected ? 'Crash' : 'Normal restart'}
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

/** Backend memory and restarts, then every background job and data source. */
export default function SystemStatusPanel({ backend }: { backend: BackendStatus | null }) {
  const { status, error } = useSystemStatus()

  return (
    <div className="space-y-3">
      {backend && <BackendCard backend={backend} />}
      {error && (
        <p role="alert" className={`${CARD} text-sm text-rose-700 dark:text-rose-300`}>
          The status could not be refreshed. The backend may be down.
        </p>
      )}
      {!status && !error && <p className={`${CARD} text-sm text-zinc-500`}>Loading status...</p>}
      {status && (
        <>
          <section className={CARD}>
            <h2 className={HEADING}>Background jobs</h2>
            <Rows rows={status.jobs} />
          </section>
          <section className={CARD}>
            <h2 className={HEADING}>Data sources</h2>
            <p className="mt-1 text-xs text-zinc-500">
              These load when a page needs them, so this shows how the latest request went.
            </p>
            <Rows rows={status.sources} />
          </section>
        </>
      )}
    </div>
  )
}
