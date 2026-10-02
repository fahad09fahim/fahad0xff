import { useEffect, useRef, useState } from 'react'
import { useParams, Link } from 'react-router-dom'
import { Play, Square, ArrowLeft, Activity, RefreshCw, Save, Download, MessageSquare, Send } from 'lucide-react'
import { api } from '../api.js'
import { Spinner, Badge, EmptyState, useToast, formatDateTime, confidenceBadge } from '../components/ui.jsx'

const TABS = ['Brief', 'Endpoints', 'Parameters', 'Findings', 'Schemas', 'Runs']
const KIND_TONE = { api: 'cyan', form: 'violet', page: 'slate', js: 'amber', config: 'green', asset: 'slate', document: 'blue' }

export default function ReconTarget() {
  const { id } = useParams()
  const toast = useToast()
  const [tab, setTab] = useState('Brief')
  const [target, setTarget] = useState(null)
  const [limits, setLimits] = useState(null)
  const [summary, setSummary] = useState(null)
  const [status, setStatus] = useState(null)
  const [loading, setLoading] = useState(true)
  const pollRef = useRef(null)

  async function load() {
    try {
      const r = await api.reconTarget(id)
      setTarget(r.target)
      setLimits(r.limits)
      setSummary(r.summary)
    } catch (e) {
      toast.error(e.message)
    } finally {
      setLoading(false)
    }
  }

  async function poll() {
    try {
      const s = await api.reconStatus()
      setStatus(s)
      if (s.running && String(s.target_id) === String(id)) {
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
  }, [id])

  async function start() {
    try {
      await api.startReconScan(id, {})
      toast.success('Scan started')
      poll()
    } catch (e) {
      toast.error(e.message)
    }
  }

  async function stop() {
    try {
      await api.stopReconScan()
      toast.info('Stopping…')
    } catch (e) {
      toast.error(e.message)
    }
  }

  async function downloadReport() {
    try {
      const md = await api.reconReport(id, 100)
      const blob = new Blob([md], { type: 'text/markdown' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `recon-${target.domain || id}.md`
      a.click()
      URL.revokeObjectURL(url)
    } catch (e) {
      toast.error(e.message)
    }
  }

  if (loading) return <div className="flex justify-center py-20"><Spinner className="w-7 h-7" /></div>
  if (!target) return <EmptyState title="Target not found" />

  const running = status?.running && String(status.target_id) === String(id)
  const stats = running ? status.stats : null

  return (
    <div className="p-6 max-w-6xl mx-auto space-y-5">
      <div className="flex items-center gap-3">
        <Link to="/recon" className="btn-secondary"><ArrowLeft className="w-4 h-4" /> Back</Link>
        <div className="flex-1 min-w-0">
          <h2 className="text-2xl font-bold text-slate-100 truncate">{target.name || target.domain}</h2>
          <p className="text-xs text-slate-500 mono truncate">{target.seed_url}</p>
        </div>
        <button className="btn-secondary" onClick={downloadReport}>
          <Download className="w-4 h-4" /> Report
        </button>
        <button className="btn-primary" onClick={start} disabled={running}>
          {running ? <Activity className="w-4 h-4 animate-pulse" /> : <Play className="w-4 h-4" />}
          {running ? 'Scanning' : 'Start scan'}
        </button>
        <button className="btn-danger" onClick={stop} disabled={!running}>
          <Square className="w-4 h-4" /> Stop
        </button>
      </div>

      <div className="card p-4 grid grid-cols-2 md:grid-cols-6 gap-3">
        <Stat label="Endpoints" value={summary?.total} />
        <Stat label="Interesting" value={summary?.interesting} />
        <Stat label="Params" value={summary?.params} />
        <Stat label="Pages" value={(stats?.pages_crawled) ?? '—'} />
        <Stat label="Findings" value={(stats?.findings) ?? '—'} />
        <Stat label="Errors" value={(stats?.errors) ?? '—'} />
      </div>

      <LimitBar target={target} limits={limits} running={running} onSaved={load} />
      <NotificationsCard target={target} onSaved={load} reportPath={running ? '' : status?.report_path} />

      <div className="flex gap-1 border-b border-base-700 overflow-x-auto">
        {TABS.map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            className={`px-4 py-2 text-sm font-medium border-b-2 -mb-px whitespace-nowrap ${
              tab === t ? 'border-accent-cyan text-accent-cyan' : 'border-transparent text-slate-400 hover:text-slate-200'
            }`}
          >
            {t}
          </button>
        ))}
      </div>

      {tab === 'Brief' && <BriefTab id={id} />}
      {tab === 'Endpoints' && <EndpointsTab id={id} />}
      {tab === 'Parameters' && <ParamsTab id={id} />}
      {tab === 'Findings' && <FindingsTab id={id} />}
      {tab === 'Schemas' && <SchemasTab id={id} />}
      {tab === 'Runs' && <RunsTab id={id} />}
    </div>
  )
}

function LimitBar({ target, limits, running, onSaved }) {
  const toast = useToast()
  const [rps, setRps] = useState(target.requests_per_second ?? '')
  const [concurrency, setConcurrency] = useState(target.max_concurrency ?? '')
  const [saving, setSaving] = useState(false)

  async function save() {
    setSaving(true)
    try {
      await api.setReconLimits(target.id, {
        requests_per_second: rps === '' ? null : Number(rps),
        max_concurrency: concurrency === '' ? null : Number(concurrency),
      })
      toast.success(running ? 'Rate limit updated (applies live)' : 'Rate limit updated')
      onSaved()
    } catch (e) {
      toast.error(e.message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="card p-4 flex flex-wrap items-end gap-4">
      <div>
        <label className="label">Requests / second</label>
        <input type="number" min="0.1" max="20" step="0.1" className="input w-28"
          value={rps} placeholder={String(limits?.requests_per_second ?? 1)}
          onChange={(e) => setRps(e.target.value)} />
      </div>
      <div>
        <label className="label">Max concurrency</label>
        <input type="number" min="1" max="16" className="input w-28"
          value={concurrency} placeholder={String(limits?.max_concurrency ?? 2)}
          onChange={(e) => setConcurrency(e.target.value)} />
      </div>
      <button className="btn-secondary" onClick={save} disabled={saving}>
        {saving ? <Spinner className="w-4 h-4" /> : <Save className="w-4 h-4" />} Save limit
      </button>
      <p className="text-xs text-slate-500 basis-full">
        Effective: {limits?.requests_per_second} req/s · {limits?.max_concurrency} concurrent · limits apply live while a scan runs.
      </p>
    </div>
  )
}

function NotificationsCard({ target, onSaved, reportPath }) {
  const toast = useToast()
  const [webhook, setWebhook] = useState('')
  const [clear, setClear] = useState(false)
  const [busy, setBusy] = useState(false)

  async function save() {
    setBusy(true)
    try {
      await api.setReconWebhook(target.id, { discord_webhook_url: webhook.trim() || null, clear })
      setWebhook('')
      setClear(false)
      toast.success('Webhook updated')
      onSaved()
    } catch (e) {
      toast.error(e.message)
    } finally {
      setBusy(false)
    }
  }

  async function test() {
    setBusy(true)
    try {
      const r = await api.testReconWebhook(target.id, webhook.trim() || null)
      if (r.success) toast.success('Webhook test successful')
      else toast.error(`Webhook failed: ${r.error}`)
    } catch (e) {
      toast.error(e.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="card p-4 space-y-3">
      <div className="flex items-center gap-2">
        <MessageSquare className="w-4 h-4 text-accent-cyan" />
        <h3 className="font-semibold text-slate-200">Notifications</h3>
        <Badge tone={target.webhook_configured ? 'green' : 'slate'}>
          {target.webhook_configured ? 'per-target webhook' : 'uses global webhook'}
        </Badge>
      </div>
      <div className="flex flex-wrap items-end gap-2">
        <div className="flex-1 min-w-[280px]">
          <label className="label">Discord webhook URL for this target</label>
          <input
            type="password"
            className="input mono"
            placeholder={target.webhook_configured ? '•••••••• (enter a new URL to replace)' : 'leave empty to use the global webhook'}
            value={webhook}
            onChange={(e) => setWebhook(e.target.value)}
          />
        </div>
        <button className="btn-secondary" onClick={test} disabled={busy}>
          {busy ? <Spinner className="w-4 h-4" /> : <Send className="w-4 h-4" />} Test
        </button>
        <button className="btn-primary" onClick={save} disabled={busy}>
          <Save className="w-4 h-4" /> Save
        </button>
      </div>
      {target.webhook_configured && (
        <label className="flex items-center gap-2 text-xs text-slate-400">
          <input type="checkbox" checked={clear} onChange={(e) => setClear(e.target.checked)} />
          Clear per-target webhook (fall back to the global webhook)
        </label>
      )}
      <p className="text-xs text-slate-500">
        On completion the recon brief is saved locally (logs/recon/) and pushed to Discord as a summary embed with the
        full Markdown report attached. Enable/disable under Settings → Notifications.
      </p>
      {reportPath && (
        <p className="text-xs text-slate-500">
          Latest local report: <span className="mono text-slate-300">{reportPath}</span>
        </p>
      )}
    </div>
  )
}

function BriefTab({ id }) {
  const [brief, setBrief] = useState(null)
  const [loading, setLoading] = useState(true)
  useEffect(() => {
    api.reconBrief(id).then(setBrief).catch(() => {}).finally(() => setLoading(false))
  }, [id])
  if (loading) return <div className="flex justify-center py-10"><Spinner className="w-6 h-6" /></div>
  if (!brief || brief.leads.length === 0) {
    return <EmptyState title="No leads yet" sub="Run a scan to populate the recon brief." />
  }
  return (
    <div className="space-y-4">
      {brief.leads.map((lead) => (
        <div key={lead.id} className="card p-5">
          <div className="flex items-center gap-2">
            <Badge tone="cyan">{lead.surface}</Badge>
            <h3 className="font-semibold text-slate-100">{lead.title}</h3>
            <span className="ml-auto text-xs text-slate-500">score {lead.score} · {lead.count}</span>
          </div>
          <p className="text-sm text-slate-400 mt-2">{lead.reason}</p>
          {lead.note && <p className="text-xs text-accent-amber mt-1">→ {lead.note}</p>}
          <ul className="mt-2 space-y-1">
            {lead.examples.map((u) => (
              <li key={u} className="text-xs mono text-slate-400 truncate">{u}</li>
            ))}
          </ul>
        </div>
      ))}
      {brief.clusters?.length > 0 && (
        <div className="card p-5">
          <h3 className="font-semibold text-slate-200 mb-3">Route families</h3>
          <ul className="space-y-2">
            {brief.clusters.map((c) => (
              <li key={c.cluster} className="flex items-center justify-between text-sm">
                <span className="mono text-slate-300">{c.cluster}</span>
                <span className="text-xs text-slate-500">{c.count} endpoints · max score {c.max_score}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}

function EndpointsTab({ id }) {
  const [rows, setRows] = useState([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [filters, setFilters] = useState({ kind: '', source: '', scope: '', min_score: '', has_params: '', search: '' })

  async function load() {
    setLoading(true)
    try {
      const params = {}
      Object.entries(filters).forEach(([k, v]) => { if (v !== '') params[k] = v })
      const r = await api.reconEndpoints(id, params)
      setRows(r.endpoints || [])
      setTotal(r.total || 0)
    } catch (e) {
      /* ignore */
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [id, filters])

  return (
    <div className="card p-5 space-y-4">
      <div className="grid grid-cols-2 md:grid-cols-6 gap-2">
        <select className="input" value={filters.kind} onChange={(e) => setFilters({ ...filters, kind: e.target.value })}>
          <option value="">All kinds</option>
          {['api', 'page', 'form', 'js', 'config', 'document', 'asset', 'frame'].map((k) => <option key={k} value={k}>{k}</option>)}
        </select>
        <select className="input" value={filters.source} onChange={(e) => setFilters({ ...filters, source: e.target.value })}>
          <option value="">All sources</option>
          {['crawl', 'js', 'sitemap', 'robots', 'wayback', 'swagger', 'seed', 'wellknown'].map((s) => <option key={s} value={s}>{s}</option>)}
        </select>
        <select className="input" value={filters.scope} onChange={(e) => setFilters({ ...filters, scope: e.target.value })}>
          <option value="">All scope</option>
          <option value="internal">In scope</option>
          <option value="external">External</option>
        </select>
        <input className="input" type="number" placeholder="min score" value={filters.min_score}
          onChange={(e) => setFilters({ ...filters, min_score: e.target.value })} />
        <select className="input" value={filters.has_params} onChange={(e) => setFilters({ ...filters, has_params: e.target.value })}>
          <option value="">Any params</option>
          <option value="true">Has params</option>
          <option value="false">No params</option>
        </select>
        <input className="input" placeholder="Search URL…" value={filters.search}
          onChange={(e) => setFilters({ ...filters, search: e.target.value })} />
      </div>
      {loading ? (
        <div className="flex justify-center py-8"><Spinner className="w-6 h-6" /></div>
      ) : rows.length === 0 ? (
        <EmptyState title="No endpoints" sub="Run a scan or widen the filters." />
      ) : (
        <>
          <p className="text-xs text-slate-500">{total} endpoints</p>
          <div className="overflow-x-auto">
            <table className="w-full">
              <thead>
                <tr>
                  <th className="th">Score</th><th className="th">Method</th><th className="th">URL</th>
                  <th className="th">Kind</th><th className="th">Source</th><th className="th">Params</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((e) => (
                  <tr key={e.id} className="table-row">
                    <td className="td"><Badge tone={e.score >= 8 ? 'red' : e.score >= 4 ? 'amber' : 'slate'}>{e.score}</Badge></td>
                    <td className="td mono text-xs">{e.method}</td>
                    <td className="td mono text-xs text-slate-300 max-w-md truncate" title={e.url}>{e.url}</td>
                    <td className="td"><Badge tone={KIND_TONE[e.kind] || 'slate'}>{e.kind}</Badge></td>
                    <td className="td text-xs text-slate-400">{e.source}</td>
                    <td className="td text-xs text-slate-400">{e.param_names?.join(', ')}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  )
}

function ParamsTab({ id }) {
  const [rows, setRows] = useState([])
  const [loading, setLoading] = useState(true)
  useEffect(() => {
    api.reconParams(id).then((r) => setRows(r.params || [])).catch(() => {}).finally(() => setLoading(false))
  }, [id])
  if (loading) return <div className="flex justify-center py-10"><Spinner className="w-6 h-6" /></div>
  if (rows.length === 0) return <EmptyState title="No parameters" sub="Parameters are inventoried from links/forms and discovered by probing." />
  return (
    <div className="card p-5">
      <div className="flex flex-wrap gap-2">
        {rows.map((p) => (
          <span key={p.id} className="inline-flex items-center gap-2 rounded-lg border border-base-600 bg-base-900 px-3 py-1.5 text-sm">
            <span className="mono text-slate-200">{p.name}</span>
            <Badge tone={p.location === 'body' ? 'violet' : 'slate'}>{p.location}</Badge>
            <span className="text-[10px] text-slate-500">{p.confidence}</span>
          </span>
        ))}
      </div>
    </div>
  )
}

function FindingsTab({ id }) {
  const [rows, setRows] = useState([])
  const [loading, setLoading] = useState(true)
  useEffect(() => {
    api.reconFindings(id).then((r) => setRows(r.findings || [])).catch(() => {}).finally(() => setLoading(false))
  }, [id])
  if (loading) return <div className="flex justify-center py-10"><Spinner className="w-6 h-6" /></div>
  if (rows.length === 0) return <EmptyState title="No findings" sub="Secrets, source maps, config files, admin paths and rate limits appear here." />
  const tone = { high: 'red', medium: 'amber', low: 'cyan', info: 'slate' }
  return (
    <div className="card p-5">
      <ul className="divide-y divide-base-700">
        {rows.map((f) => (
          <li key={f.id} className="py-3 flex items-start justify-between gap-4">
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <Badge tone={tone[f.severity] || 'slate'}>{f.severity}</Badge>
                <span className="text-sm text-slate-200">{f.type} · {f.pattern}</span>
              </div>
              <p className="text-xs mono text-slate-400 mt-1 break-all">{f.value}</p>
              <p className="text-xs text-slate-500 mt-0.5 truncate">{f.note}</p>
            </div>
            <p className="text-[11px] text-slate-600 whitespace-nowrap">{formatDateTime(f.created_at)}</p>
          </li>
        ))}
      </ul>
    </div>
  )
}

function SchemasTab({ id }) {
  const [rows, setRows] = useState([])
  const [loading, setLoading] = useState(true)
  useEffect(() => {
    api.reconSchemas(id).then((r) => setRows(r.schemas || [])).catch(() => {}).finally(() => setLoading(false))
  }, [id])
  if (loading) return <div className="flex justify-center py-10"><Spinner className="w-6 h-6" /></div>
  if (rows.length === 0) return <EmptyState title="No API schemas" sub="Swagger/OpenAPI documents found on the target appear here." />
  return (
    <div className="card p-5">
      <ul className="divide-y divide-base-700">
        {rows.map((s) => (
          <li key={s.id} className="py-3 flex items-center justify-between">
            <div className="min-w-0">
              <p className="text-sm mono text-slate-200 truncate">{s.url}</p>
              <p className="text-xs text-slate-500">{s.title || s.spec_kind}</p>
            </div>
            <div className="flex items-center gap-2">
              <Badge tone="cyan">{s.spec_kind}</Badge>
              <span className="text-xs text-slate-500">{s.paths_count} paths</span>
            </div>
          </li>
        ))}
      </ul>
    </div>
  )
}

function RunsTab({ id }) {
  const [rows, setRows] = useState([])
  const [loading, setLoading] = useState(true)
  useEffect(() => {
    api.reconRuns(id).then((r) => setRows(r.runs || [])).catch(() => {}).finally(() => setLoading(false))
  }, [id])
  if (loading) return <div className="flex justify-center py-10"><Spinner className="w-6 h-6" /></div>
  if (rows.length === 0) return <EmptyState title="No runs yet" />
  return (
    <div className="card p-5">
      <ul className="divide-y divide-base-700">
        {rows.map((r) => (
          <li key={r.id} className="py-3 flex items-center justify-between">
            <div>
              <p className="text-sm text-slate-200 mono">Run #{r.id}</p>
              <p className="text-xs text-slate-500">
                {formatDateTime(r.started_at)} → {r.finished_at ? formatDateTime(r.finished_at) : 'in progress'}
              </p>
            </div>
            <div className="flex items-center gap-3">
              <span className="text-xs text-slate-500">
                pages {r.stats?.pages_crawled ?? 0} · endpoints {r.stats?.endpoints_discovered ?? 0}
              </span>
              <Badge tone={r.status === 'COMPLETE' ? 'green' : r.status === 'ERROR' ? 'red' : r.status === 'STOPPED' ? 'amber' : 'cyan'}>
                {r.status}
              </Badge>
            </div>
          </li>
        ))}
      </ul>
    </div>
  )
}

function Stat({ label, value }) {
  return (
    <div className="rounded-lg bg-base-900 border border-base-700 p-3">
      <p className="text-[11px] uppercase tracking-wider text-slate-500 font-medium">{label}</p>
      <p className="text-xl font-bold text-slate-100 mt-1">{value ?? 0}</p>
    </div>
  )
}
