import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Globe, ExternalLink, Layers, Search, SlidersHorizontal, ChevronDown, RefreshCw, ArrowRight } from 'lucide-react'
import { api } from '../api.js'
import { Spinner, Badge, EmptyState, statusBadge, confidenceBadge, formatDateTime, formatDate } from '../components/ui.jsx'
import Modal from '../components/Modal.jsx'

const REWARD_TYPES = ['', 'PAID', 'VDP', 'HALL_OF_FAME', 'SWAG', 'NONE', 'UNKNOWN']
const STATUSES = ['', 'ACTIVE', 'CLOSED', 'PAUSED', 'UNKNOWN']
const PLATFORM_VIEWS = [
  { value: 'all', label: 'All programs' },
  { value: 'paid', label: 'Paid only' },
  { value: 'top', label: 'Top rewards' },
]
const INLINE_LIMIT = 8

export function rewardLabel(p) {
  if (p.reward_type !== 'PAID') return p.reward_type || '—'
  const cur = p.currency || 'USD'
  const lo = p.minimum_reward ?? 0
  const hi = p.maximum_reward
  if (hi == null && !p.minimum_reward) return 'Paid (amount n/a)'
  if (hi == null) return `from $${lo.toLocaleString()} ${cur}`
  return `$${lo.toLocaleString()} – $${hi.toLocaleString()} ${cur}`
}

function firstSeenRecent(ts) {
  if (!ts) return false
  return (new Date() - new Date(ts)) < 7 * 24 * 60 * 60 * 1000
}

const KIND_TONE = {
  reward: 'green',
  scope: 'cyan',
  status: 'amber',
  eligibility: 'violet',
  policy: 'violet',
  reporting: 'blue',
}

function kindLabel(kind) {
  return { reward: 'Reward', scope: 'Scope', status: 'Status', eligibility: 'Eligibility', policy: 'Policy', reporting: 'Reporting' }[kind] || kind
}

export default function Platform() {
  const navigate = useNavigate()
  const [all, setAll] = useState([])
  const [changes, setChanges] = useState([])
  const [loading, setLoading] = useState(true)

  const [search, setSearch] = useState('')
  const [rewardFilter, setRewardFilter] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [paidOnly, setPaidOnly] = useState(false)
  const [sortKey, setSortKey] = useState('reward')
  const [updateWindow, setUpdateWindow] = useState('30d')

  const [viewByPlatform, setViewByPlatform] = useState({})
  const [detail, setDetail] = useState(null)
  const [listPlatform, setListPlatform] = useState(null)

  useEffect(() => {
    Promise.all([api.platforms(), api.changes(300)])
      .then(([d, c]) => {
        const flat = []
        for (const pl of d.platforms || []) {
          for (const p of pl.programs) flat.push(p)
        }
        setAll(flat)
        setChanges(c.changes || [])
      })
      .catch((e) => console.error(e))
      .finally(() => setLoading(false))
  }, [])

  const programById = useMemo(() => {
    const m = {}
    for (const p of all) m[p.id] = p
    return m
  }, [all])

  const recentUpdates = useMemo(() => {
    const days = updateWindow === '7d' ? 7 : updateWindow === '30d' ? 30 : 36500
    const cutoff = Date.now() - days * 24 * 60 * 60 * 1000
    return changes
      .filter((c) => programById[c.program_id])
      .filter((c) => !c.detected_at || new Date(c.detected_at).getTime() >= cutoff)
      .sort((a, b) => (b.detected_at || '').localeCompare(a.detected_at || ''))
  }, [changes, programById, updateWindow])

  const filtered = useMemo(() => {
    let arr = all
    if (search.trim()) {
      const q = search.toLowerCase()
      arr = arr.filter(
        (p) =>
          (p.company_name || '').toLowerCase().includes(q) ||
          (p.program_name || '').toLowerCase().includes(q) ||
          (p.program_url || '').toLowerCase().includes(q),
      )
    }
    if (rewardFilter) arr = arr.filter((p) => p.reward_type === rewardFilter)
    if (statusFilter) arr = arr.filter((p) => p.status === statusFilter)
    if (paidOnly) arr = arr.filter((p) => p.reward_type === 'PAID')
    return arr
  }, [all, search, rewardFilter, statusFilter, paidOnly])

  const grouped = useMemo(() => {
    const map = {}
    for (const p of filtered) {
      const name = p.platform || 'Other'
      ;(map[name] = map[name] || []).push(p)
    }
    return Object.entries(map).sort((a, b) => b[1].length - a[1].length)
  }, [filtered])

  function sortPrograms(list) {
    const arr = [...list]
    arr.sort((a, b) => {
      if (sortKey === 'name') return (a.company_name || '').localeCompare(b.company_name || '')
      if (sortKey === 'first_seen') return (b.first_seen || '').localeCompare(a.first_seen || '')
      return (b.maximum_reward ?? -1) - (a.maximum_reward ?? -1)
    })
    return arr
  }

  function applyView(list, view) {
    let arr = list
    if (view === 'paid') arr = arr.filter((p) => p.reward_type === 'PAID')
    arr = sortPrograms(arr)
    if (view === 'top') arr = arr.filter((p) => p.reward_type === 'PAID').slice(0, 20)
    return arr
  }

  if (loading) return <div className="flex justify-center py-20"><Spinner className="w-7 h-7" /></div>

  const hasFilters = search || rewardFilter || statusFilter || paidOnly

  return (
    <div className="p-6 max-w-6xl mx-auto space-y-5">
      <div>
        <h2 className="text-2xl font-bold text-slate-100 flex items-center gap-2">
          <Globe className="w-6 h-6 text-accent-cyan" /> Platforms
        </h2>
        <p className="text-sm text-slate-500 mt-0.5">
          Programs hosted on third-party bounty platforms — tracked for reference.
        </p>
      </div>

      {/* Filter section */}
      <div className="card p-4 space-y-3">
        <div className="flex items-center gap-2 text-sm font-medium text-slate-300">
          <SlidersHorizontal className="w-4 h-4 text-accent-cyan" /> Filters
        </div>
        <div className="flex flex-wrap gap-3 items-center">
          <div className="relative flex-1 min-w-[220px]">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-500" />
            <input
              className="input pl-9"
              placeholder="Search program or URL…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
          <select className="input w-auto" value={rewardFilter} onChange={(e) => setRewardFilter(e.target.value)}>
            {REWARD_TYPES.map((r) => <option key={r} value={r}>{r || 'All rewards'}</option>)}
          </select>
          <select className="input w-auto" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
            {STATUSES.map((s) => <option key={s} value={s}>{s || 'All status'}</option>)}
          </select>
          <select className="input w-auto" value={sortKey} onChange={(e) => setSortKey(e.target.value)}>
            <option value="reward">Sort: Top reward</option>
            <option value="name">Sort: Name (A–Z)</option>
            <option value="first_seen">Sort: Recently added</option>
          </select>
          <label className="flex items-center gap-2 text-sm text-slate-300 cursor-pointer select-none">
            <input type="checkbox" checked={paidOnly} onChange={(e) => setPaidOnly(e.target.checked)} className="accent-cyan-500" />
            Paid only
          </label>
          {hasFilters && (
            <button
              className="btn-secondary"
              onClick={() => { setSearch(''); setRewardFilter(''); setStatusFilter(''); setPaidOnly(false) }}
            >
              Clear
            </button>
          )}
        </div>
        <p className="text-xs text-slate-500">
          {filtered.length} of {all.length} third-party programs match
        </p>
      </div>

      {/* Recently updated section */}
      <div className="card p-5">
        <div className="flex flex-wrap items-center gap-3 mb-4">
          <RefreshCw className="w-4 h-4 text-accent-cyan" />
          <h3 className="font-semibold text-slate-200">Recently updated</h3>
          <Badge tone="cyan">{recentUpdates.length}</Badge>
          <div className="ml-auto relative">
            <select
              className="input w-auto pr-8 appearance-none"
              value={updateWindow}
              onChange={(e) => setUpdateWindow(e.target.value)}
            >
              <option value="7d">Last 7 days</option>
              <option value="30d">Last 30 days</option>
              <option value="all">All time</option>
            </select>
            <ChevronDown className="w-4 h-4 text-slate-500 absolute right-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
          </div>
        </div>

        {recentUpdates.length === 0 ? (
          <p className="text-sm text-slate-500">
            No recorded changes to platform programs in this window. Updates appear when a program's
            reward, scope, status, or policy changes between runs.
          </p>
        ) : (
          <ul className="divide-y divide-base-700">
            {recentUpdates.slice(0, 25).map((c) => {
              const prog = programById[c.program_id]
              return (
                <li
                  key={c.id}
                  className="py-3 flex flex-wrap items-center gap-x-3 gap-y-1 cursor-pointer hover:bg-base-800/40 -mx-2 px-2 rounded"
                  onClick={() => (prog ? setDetail(prog) : navigate(`/programs/${c.program_id}`))}
                >
                  <div className="min-w-0 flex-1">
                    <p className="text-sm text-slate-200 font-medium truncate">
                      {prog?.company_name || c.company_name || '—'}
                      <span className="ml-2 text-xs text-slate-500">{prog?.platform}</span>
                    </p>
                    <p className="text-xs text-slate-500 truncate">
                      {c.field.replace(/_/g, ' ')}:{' '}
                      <span className="line-through text-slate-600">{c.previous_value || '—'}</span>
                      <ArrowRight className="inline w-3 h-3 mx-1" />
                      <span className="text-accent-green">{c.current_value || '—'}</span>
                    </p>
                  </div>
                  <Badge tone={KIND_TONE[c.change_kind] || 'slate'}>{kindLabel(c.change_kind)}</Badge>
                  <span className="text-xs text-slate-500 mono shrink-0">{formatDateTime(c.detected_at)}</span>
                </li>
              )
            })}
          </ul>
        )}
      </div>

      {grouped.length === 0 ? (
        <div className="card">
          <EmptyState
            title="No platform programs match"
            sub={all.length === 0 ? 'Run a discovery to populate this section.' : 'Try adjusting the filters.'}
          />
        </div>
      ) : (
        <div className="space-y-5">
          {grouped.map(([name, programs]) => {
            const view = viewByPlatform[name] || 'all'
            const visible = applyView(programs, view)
            const inline = visible.slice(0, INLINE_LIMIT)
            return (
              <div key={name} className="card overflow-hidden">
                <div className="px-5 py-3 border-b border-base-700 bg-base-800/50 flex flex-wrap items-center gap-3">
                  <div className="flex items-center gap-2">
                    <Layers className="w-4 h-4 text-accent-cyan" />
                    <h3 className="font-semibold text-slate-100">{name}</h3>
                    <Badge tone="cyan">{programs.length}</Badge>
                  </div>
                  <div className="ml-auto flex items-center gap-2">
                    <div className="relative">
                      <select
                        className="input w-auto pr-8 appearance-none"
                        value={view}
                        onChange={(e) => setViewByPlatform((s) => ({ ...s, [name]: e.target.value }))}
                      >
                        {PLATFORM_VIEWS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
                      </select>
                      <ChevronDown className="w-4 h-4 text-slate-500 absolute right-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
                    </div>
                    <button className="btn-secondary" onClick={() => setListPlatform({ name, programs: visible })}>
                      View all
                    </button>
                  </div>
                </div>

                {inline.length === 0 ? (
                  <div className="px-5 py-6 text-sm text-slate-500">No programs match this view.</div>
                ) : (
                  <table className="w-full">
                    <thead className="bg-base-800/40">
                      <tr>
                        <th className="th">Program</th>
                        <th className="th">Reward</th>
                        <th className="th">Status</th>
                        <th className="th">First seen</th>
                        <th className="th"></th>
                      </tr>
                    </thead>
                    <tbody>
                      {inline.map((p) => (
                        <tr key={p.id} className="table-row" onClick={() => setDetail(p)}>
                          <td className="td">
                            <p className="text-slate-200 font-medium">
                              {p.company_name || p.program_name || '—'}
                              {firstSeenRecent(p.first_seen) && <span className="ml-2"><Badge tone="violet">New</Badge></span>}
                            </p>
                            <p className="text-xs text-slate-500 truncate max-w-[320px]">{p.program_url}</p>
                          </td>
                          <td className="td mono text-xs text-slate-300">{rewardLabel(p)}</td>
                          <td className="td">{statusBadge(p.status)}</td>
                          <td className="td mono text-xs text-slate-400">{formatDate(p.first_seen)}</td>
                          <td className="td text-right">
                            <a
                              href={p.program_url}
                              target="_blank"
                              rel="noreferrer"
                              onClick={(e) => e.stopPropagation()}
                              className="text-accent-cyan hover:text-cyan-300 inline-flex"
                            >
                              <ExternalLink className="w-4 h-4" />
                            </a>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
                {visible.length > INLINE_LIMIT && (
                  <button
                    className="w-full py-2.5 text-xs text-accent-cyan hover:bg-base-800/60 border-t border-base-700"
                    onClick={() => setListPlatform({ name, programs: visible })}
                  >
                    Show all {visible.length} programs on {name}
                  </button>
                )}
              </div>
            )
          })}
        </div>
      )}

      {/* Program detail modal */}
      <Modal open={!!detail} onClose={() => setDetail(null)} title={detail?.company_name || detail?.program_name || 'Program'}>
        {detail && <ProgramDetailModal program={detail} navigate={navigate} onClose={() => setDetail(null)} />}
      </Modal>

      {/* Platform full-list modal */}
      <Modal
        open={!!listPlatform}
        onClose={() => setListPlatform(null)}
        title={listPlatform ? `${listPlatform.name} — ${listPlatform.programs.length} programs` : ''}
        wide
      >
        {listPlatform && (
          <table className="w-full">
            <thead>
              <tr>
                <th className="th">Program</th>
                <th className="th">Reward</th>
                <th className="th">Status</th>
                <th className="th">Confidence</th>
                <th className="th">First seen</th>
                <th className="th"></th>
              </tr>
            </thead>
            <tbody>
              {listPlatform.programs.map((p) => (
                <tr key={p.id} className="table-row" onClick={() => { setDetail(p); setListPlatform(null) }}>
                  <td className="td">
                    <p className="text-slate-200 font-medium">{p.company_name || p.program_name || '—'}</p>
                    <p className="text-xs text-slate-500 truncate max-w-[320px]">{p.program_url}</p>
                  </td>
                  <td className="td mono text-xs text-slate-300">{rewardLabel(p)}</td>
                  <td className="td">{statusBadge(p.status)}</td>
                  <td className="td text-xs">{p.confidence}</td>
                  <td className="td mono text-xs text-slate-400">{formatDate(p.first_seen)}</td>
                  <td className="td text-right">
                    <a href={p.program_url} target="_blank" rel="noreferrer" onClick={(e) => e.stopPropagation()} className="text-accent-cyan inline-flex">
                      <ExternalLink className="w-4 h-4" />
                    </a>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Modal>
    </div>
  )
}

function Row({ label, value, mono }) {
  return (
    <div className="flex justify-between gap-4 py-1.5 border-b border-base-800 last:border-0">
      <span className="text-xs uppercase tracking-wider text-slate-500">{label}</span>
      <span className={`text-sm text-slate-200 text-right break-words ${mono ? 'mono' : ''}`}>{value || '—'}</span>
    </div>
  )
}

function ProgramDetailModal({ program: p, navigate, onClose }) {
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2">
        <Badge tone="cyan">{p.platform}</Badge>
        {statusBadge(p.status)}
        {confidenceBadge(p.confidence)}
        <Badge tone={p.reward_type === 'PAID' ? 'green' : 'slate'}>{p.reward_type}</Badge>
      </div>

      <div>
        <Row label="Program" value={p.program_name || p.company_name} />
        <Row label="Reward" value={rewardLabel(p)} />
        <Row label="Scope" value={p.scope_summary} />
        <Row label="First seen" value={formatDateTime(p.first_seen)} mono />
        <Row label="Last verified" value={formatDateTime(p.last_verified)} mono />
        <Row label="URL" value={p.program_url} mono />
      </div>

      <div className="flex flex-wrap gap-2 pt-1">
        <a href={p.program_url} target="_blank" rel="noreferrer" className="btn-primary">
          <ExternalLink className="w-4 h-4" /> Official program page
        </a>
        {p.id && (
          <button className="btn-secondary" onClick={() => { onClose(); navigate(`/programs/${p.id}`) }}>
            Open full details
          </button>
        )}
      </div>
    </div>
  )
}
