import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { Plus, Play, Square, Trash2, Crosshair, ShieldAlert, Activity, Save } from 'lucide-react'
import { api } from '../api.js'
import { Spinner, Badge, EmptyState, useToast, formatDateTime } from '../components/ui.jsx'

const EMPTY_FORM = {
  seed_url: '',
  name: '',
  include_subdomains: false,
  requests_per_second: 1,
  max_concurrency: 2,
  max_depth: 3,
  max_pages: 300,
  respect_robots: true,
}

export default function ReconTargets() {
  const toast = useToast()
  const [targets, setTargets] = useState([])
  const [summaries, setSummaries] = useState({})
  const [loading, setLoading] = useState(true)
  const [form, setForm] = useState(EMPTY_FORM)
  const [creating, setCreating] = useState(false)
  const [status, setStatus] = useState(null)
  const pollRef = useRef(null)

  async function load() {
    try {
      const r = await api.reconTargets()
      setTargets(r.targets || [])
    } catch (e) {
      toast.error(e.message)
    } finally {
      setLoading(false)
    }
    try {
      const o = await api.reconOverview()
      const map = {}
      ;(o.targets || []).forEach((t) => { map[t.id] = t })
      setSummaries(map)
    } catch (e) {
      /* ignore */
    }
  }

  async function poll() {
    try {
      const s = await api.reconStatus()
      setStatus(s)
      if (s.running) {
        pollRef.current = setTimeout(poll, 1000)
      } else {
        pollRef.current = setTimeout(poll, 5000)
        load()
      }
    } catch {
      pollRef.current = setTimeout(poll, 6000)
    }
  }

  useEffect(() => {
    load()
    poll()
    return () => clearTimeout(pollRef.current)
  }, [])

  async function create(e) {
    e.preventDefault()
    setCreating(true)
    try {
      await api.createReconTarget({
        ...form,
        requests_per_second: Number(form.requests_per_second) || null,
        max_concurrency: Number(form.max_concurrency) || null,
        max_depth: Number(form.max_depth),
        max_pages: Number(form.max_pages),
      })
      toast.success('Recon target created')
      setForm(EMPTY_FORM)
      load()
    } catch (err) {
      toast.error(err.message)
    } finally {
      setCreating(false)
    }
  }

  async function start(id) {
    try {
      await api.startReconScan(id, {})
      toast.success('Recon scan started')
      poll()
    } catch (e) {
      toast.error(e.message)
    }
  }

  async function stop() {
    try {
      await api.stopReconScan()
      toast.info('Stopping scan…')
    } catch (e) {
      toast.error(e.message)
    }
  }

  async function remove(id) {
    if (!confirm('Delete this recon target and all its results?')) return
    try {
      await api.deleteReconTarget(id)
      toast.success('Deleted')
      load()
    } catch (e) {
      toast.error(e.message)
    }
  }

  const runningId = status?.running ? status.target_id : null
  const stats = status?.stats || {}

  return (
    <div className="p-6 max-w-6xl mx-auto space-y-5">
      <div className="flex items-center gap-2">
        <Crosshair className="w-6 h-6 text-accent-cyan" />
        <div>
          <h2 className="text-2xl font-bold text-slate-100">Recon</h2>
          <p className="text-sm text-slate-500">Recon-only attack-surface mapping — you hunt manually from the brief</p>
        </div>
      </div>

      <div className="rounded-lg border border-accent-amber/30 bg-accent-amber/5 p-3 text-xs text-accent-amber flex items-start gap-2">
        <ShieldAlert className="w-4 h-4 mt-0.5 shrink-0" />
        <span>
          Only run recon against targets you are authorized to test. This engine is read-only (GET/HEAD),
          robots-respecting by default, and never submits forms or sends attack payloads.
        </span>
      </div>

      {status?.running && (
        <div className="card p-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              <div className="w-3 h-3 rounded-full bg-accent-green animate-pulse" />
              <div>
                <p className="font-semibold text-slate-100">Scan in progress — target #{runningId}</p>
                <p className="text-xs text-slate-500 truncate max-w-lg">{status.current_url || status.status}</p>
              </div>
            </div>
            <button className="btn-danger" onClick={stop}>
              <Square className="w-4 h-4" /> Stop
            </button>
          </div>
          <div className="grid grid-cols-2 md:grid-cols-5 gap-3 mt-4">
            <Mini label="Pages" value={stats.pages_crawled} />
            <Mini label="Endpoints" value={stats.endpoints_discovered} />
            <Mini label="Findings" value={stats.findings} />
            <Mini label="Params" value={stats.params} />
            <Mini label="Errors" value={stats.errors} />
          </div>
        </div>
      )}

      <form className="card p-6 space-y-4" onSubmit={create}>
        <h3 className="font-semibold text-slate-200 flex items-center gap-2">
          <Plus className="w-4 h-4 text-accent-cyan" /> New recon target
        </h3>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          <div>
            <label className="label">Seed URL</label>
            <input
              className="input mono"
              placeholder="https://example.com"
              value={form.seed_url}
              onChange={(e) => setForm({ ...form, seed_url: e.target.value })}
              required
            />
          </div>
          <div>
            <label className="label">Name (optional)</label>
            <input
              className="input"
              placeholder="example.com"
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
            />
          </div>
          <div>
            <label className="label">Requests / second (per target)</label>
            <input
              type="number" min="0.1" max="20" step="0.1" className="input"
              value={form.requests_per_second}
              onChange={(e) => setForm({ ...form, requests_per_second: e.target.value })}
            />
          </div>
          <div>
            <label className="label">Max concurrency</label>
            <input
              type="number" min="1" max="16" className="input"
              value={form.max_concurrency}
              onChange={(e) => setForm({ ...form, max_concurrency: e.target.value })}
            />
          </div>
          <div>
            <label className="label">Max depth</label>
            <input
              type="number" min="0" max="10" className="input"
              value={form.max_depth}
              onChange={(e) => setForm({ ...form, max_depth: e.target.value })}
            />
          </div>
          <div>
            <label className="label">Max pages</label>
            <input
              type="number" min="1" max="5000" className="input"
              value={form.max_pages}
              onChange={(e) => setForm({ ...form, max_pages: e.target.value })}
            />
          </div>
        </div>
        <div className="flex items-center gap-4">
          <label className="flex items-center gap-2 text-sm text-slate-300">
            <input type="checkbox" checked={form.include_subdomains}
              onChange={(e) => setForm({ ...form, include_subdomains: e.target.checked })} />
            Include subdomains
          </label>
          <label className="flex items-center gap-2 text-sm text-slate-300">
            <input type="checkbox" checked={form.respect_robots}
              onChange={(e) => setForm({ ...form, respect_robots: e.target.checked })} />
            Respect robots.txt
          </label>
          <button className="btn-primary ml-auto" type="submit" disabled={creating}>
            {creating ? <Spinner className="w-4 h-4" /> : <Plus className="w-4 h-4" />} Add target
          </button>
        </div>
      </form>

      <div className="card p-6">
        <h3 className="font-semibold text-slate-200 mb-4">Targets</h3>
        {loading ? (
          <div className="flex justify-center py-8"><Spinner className="w-6 h-6" /></div>
        ) : targets.length === 0 ? (
          <EmptyState title="No recon targets" sub="Add a target above to start mapping its attack surface." />
        ) : (
          <ul className="divide-y divide-base-700">
            {targets.map((t) => (
              <TargetRow
                key={t.id}
                target={t}
                counts={summaries[t.id]}
                running={runningId === t.id}
                onStart={() => start(t.id)}
                onRemove={() => remove(t.id)}
                onSaved={load}
              />
            ))}
          </ul>
        )}
      </div>
    </div>
  )
}

function TargetRow({ target, counts, running, onStart, onRemove, onSaved }) {
  const toast = useToast()
  const [rps, setRps] = useState(target.requests_per_second ?? '')
  const [concurrency, setConcurrency] = useState(target.max_concurrency ?? '')
  const [saving, setSaving] = useState(false)

  async function saveLimits() {
    setSaving(true)
    try {
      await api.setReconLimits(target.id, {
        requests_per_second: rps === '' ? null : Number(rps),
        max_concurrency: concurrency === '' ? null : Number(concurrency),
      })
      toast.success('Rate limit updated')
      onSaved()
    } catch (e) {
      toast.error(e.message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <li className="py-4 flex flex-col md:flex-row md:items-center gap-3">
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2">
          <Link to={`/recon/${target.id}`} className="font-semibold text-slate-100 hover:text-accent-cyan truncate">
            {target.name || target.domain || target.seed_url}
          </Link>
          <Badge tone={running ? 'green' : 'slate'}>{running ? 'scanning' : target.status}</Badge>
        </div>
        <p className="text-xs text-slate-500 mono truncate">{target.seed_url}</p>
        <p className="text-[11px] text-slate-600 mt-0.5">
          last scan: {target.last_scan_at ? formatDateTime(target.last_scan_at) : 'never'}
        </p>
        <div className="flex items-center gap-3 mt-1.5 text-[11px] text-slate-400">
          <span><span className="text-slate-200 font-semibold">{counts?.endpoints ?? 0}</span> endpoints</span>
          <span><span className="text-slate-200 font-semibold">{counts?.findings ?? 0}</span> findings</span>
          <span><span className="text-slate-200 font-semibold">{counts?.params ?? 0}</span> params</span>
          <Link to={`/recon/${target.id}`} className="text-accent-cyan hover:underline">View results →</Link>
        </div>
      </div>
      <div className="flex items-center gap-2">
        <div>
          <label className="label">rps</label>
          <input type="number" min="0.1" max="20" step="0.1" className="input w-20"
            value={rps} placeholder="1" onChange={(e) => setRps(e.target.value)} />
        </div>
        <div>
          <label className="label">conc</label>
          <input type="number" min="1" max="16" className="input w-20"
            value={concurrency} placeholder="2" onChange={(e) => setConcurrency(e.target.value)} />
        </div>
        <button className="btn-secondary mt-4" onClick={saveLimits} disabled={saving} title="Save rate limit">
          {saving ? <Spinner className="w-4 h-4" /> : <Save className="w-4 h-4" />}
        </button>
        <button className="btn-primary mt-4" onClick={onStart} disabled={running}>
          {running ? <Activity className="w-4 h-4 animate-pulse" /> : <Play className="w-4 h-4" />}
          {running ? 'Running' : 'Scan'}
        </button>
        <button className="btn-danger mt-4" onClick={onRemove} title="Delete target">
          <Trash2 className="w-4 h-4" />
        </button>
      </div>
    </li>
  )
}

function Mini({ label, value }) {
  return (
    <div className="rounded-lg bg-base-900 border border-base-700 p-3">
      <p className="text-[11px] uppercase tracking-wider text-slate-500 font-medium">{label}</p>
      <p className="text-xl font-bold text-slate-100 mt-1">{value ?? 0}</p>
    </div>
  )
}
