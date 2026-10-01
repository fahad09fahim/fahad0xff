import { useEffect, useState, useRef } from 'react'
import { Play, Square, RefreshCw, Radar, Loader2 } from 'lucide-react'
import { api } from '../api.js'
import { Spinner, Badge, EmptyState, useToast } from '../components/ui.jsx'

const STAGES = {
  idle: 'Idle',
  starting: 'Starting',
  start: 'Searching public sources',
  search: 'Searching public sources',
  security_txt: 'Checking security.txt',
  fetch: 'Fetching candidate pages',
  verify: 'Analyzing programs',
  done: 'Complete',
  error: 'Error',
}

export default function Discovery() {
  const toast = useToast()
  const [state, setState] = useState(null)
  const [runs, setRuns] = useState([])
  const [runsLoading, setRunsLoading] = useState(true)
  const pollRef = useRef(null)

  async function loadRuns() {
    try {
      const r = await api.runs()
      setRuns(r.runs || [])
    } catch (e) {
      console.error(e)
    } finally {
      setRunsLoading(false)
    }
  }

  async function poll() {
    try {
      const s = await api.discoverStatus()
      setState(s)
      if (s.running) {
        pollRef.current = setTimeout(poll, 1000)
      } else {
        pollRef.current = setTimeout(poll, 4000)
        loadRuns()
      }
    } catch {
      pollRef.current = setTimeout(poll, 4000)
    }
  }

  useEffect(() => {
    loadRuns()
    poll()
    return () => clearTimeout(pollRef.current)
  }, [])

  async function start() {
    try {
      await api.startDiscover()
      toast.success('Discovery started')
      setState((s) => ({ ...s, running: true }))
      poll()
    } catch (e) {
      toast.error(e.message)
    }
  }

  async function stop() {
    try {
      await api.stopDiscover()
      toast.info('Stopping discovery…')
    } catch (e) {
      toast.error(e.message)
    }
  }

  const stats = state?.stats || {}
  const running = state?.running || false
  const stageLabel = STAGES[state?.stage] || state?.status || 'Idle'

  return (
    <div className="p-6 max-w-5xl mx-auto space-y-5">
      <div>
        <h2 className="text-2xl font-bold text-slate-100">Discovery Control</h2>
        <p className="text-sm text-slate-500 mt-0.5">Run the discovery engine locally</p>
      </div>

      <div className="card p-6">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className={`w-3 h-3 rounded-full ${running ? 'bg-accent-green animate-pulse' : 'bg-slate-600'}`} />
            <div>
              <p className="font-semibold text-slate-100">{running ? 'Discovery in progress' : 'Discovery idle'}</p>
              <p className="text-sm text-slate-500">{stageLabel}</p>
            </div>
          </div>
          <div className="flex gap-2">
            <button className="btn-primary" onClick={start} disabled={running}>
              {running ? <Loader2 className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4" />}
              {running ? 'Running' : 'Start Discovery'}
            </button>
            <button className="btn-danger" onClick={stop} disabled={!running}>
              <Square className="w-4 h-4" /> Stop
            </button>
          </div>
        </div>

        {state?.error && (
          <div className="mt-4 rounded-lg border border-accent-red/30 bg-accent-red/5 p-3 text-sm text-accent-red">
            {state.error}
          </div>
        )}

        <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mt-6">
          <Stat label="URLs discovered" value={stats.urls_discovered} />
          <Stat label="Candidates" value={stats.candidates} />
          <Stat label="Verified paid" value={stats.verified_paid} />
          <Stat label="Self-hosted paid" value={stats.self_hosted_paid} />
          <Stat label="New" value={stats.new} />
          <Stat label="Changed" value={stats.changed} />
          <Stat label="Needs review" value={stats.needs_review} />
          <Stat label="Rejected" value={stats.rejected} />
        </div>

        {running && (
          <div className="mt-6">
            <div className="h-1.5 bg-base-700 rounded-full overflow-hidden">
              <div className="h-full bg-accent-cyan transition-all duration-700" style={{ width: '60%' }} />
            </div>
            <p className="text-xs text-slate-500 mt-2 flex items-center gap-2">
              <Radar className="w-3.5 h-3.5 animate-pulse" /> Processing — the frontend stays responsive while discovery runs in the background.
            </p>
          </div>
        )}
      </div>

      <div className="card p-6">
        <div className="flex items-center justify-between mb-4">
          <h3 className="font-semibold text-slate-200">Discovery history</h3>
          <button className="btn-secondary" onClick={() => { loadRuns(); toast.info('Refreshed') }}>
            <RefreshCw className="w-4 h-4" /> Refresh
          </button>
        </div>
        {runsLoading ? (
          <div className="flex justify-center py-8"><Spinner className="w-6 h-6" /></div>
        ) : runs.length === 0 ? (
          <EmptyState title="No runs yet" sub="Start a discovery to see history here." />
        ) : (
          <ul className="divide-y divide-base-700">
            {runs.map((r) => (
              <li key={r.id} className="py-3 flex items-center justify-between">
                <div>
                  <p className="text-sm text-slate-200 mono">{r.started_at?.replace('T', ' ').slice(0, 16) || '—'}</p>
                  <p className="text-xs text-slate-500">
                    {r.finished_at ? `Finished ${r.finished_at.replace('T', ' ').slice(0, 16)}` : 'In progress'}
                  </p>
                </div>
                <div className="flex items-center gap-3">
                  <Badge tone={
                    r.status === 'COMPLETE' ? 'green' : r.status === 'ERROR' ? 'red' : r.status === 'STOPPED' ? 'amber' : 'cyan'
                  }>
                    {r.status}
                  </Badge>
                  {r.error && <span className="text-xs text-accent-red max-w-[200px] truncate">{r.error}</span>}
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  )
}

function Stat({ label, value }) {
  return (
    <div className="rounded-lg bg-base-900 border border-base-700 p-3">
      <p className="text-[11px] uppercase tracking-wider text-slate-500 font-medium">{label}</p>
      <p className="text-2xl font-bold text-slate-100 mt-1">{value ?? 0}</p>
    </div>
  )
}
