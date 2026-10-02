import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Search, ArrowUpDown } from 'lucide-react'
import { api } from '../api.js'
import { Spinner, Badge, EmptyState, hostingBadge, statusBadge, confidenceBadge, formatDateTime } from '../components/ui.jsx'

const HOSTING = ['', 'SELF_HOSTED', 'THIRD_PARTY']
const REWARDS = ['', 'PAID', 'VDP', 'HALL_OF_FAME', 'SWAG', 'NONE', 'UNKNOWN']
const STATUSES = ['', 'ACTIVE', 'CLOSED', 'PAUSED', 'UNKNOWN']
const CONFIDENCES = ['', 'HIGH', 'MEDIUM', 'LOW', 'NEEDS_REVIEW']

function rewardLabel(p) {
  if (p.reward_type !== 'PAID') return p.reward_type || '—'
  const cur = p.currency || 'USD'
  const lo = p.minimum_reward ?? 0
  const hi = p.maximum_reward
  if (hi == null) return `from $${lo.toLocaleString()} ${cur}`
  return `$${lo.toLocaleString()} – $${hi.toLocaleString()} ${cur}`
}

export default function Programs() {
  const navigate = useNavigate()
  const [programs, setPrograms] = useState([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [search, setSearch] = useState('')
  const [hosting, setHosting] = useState('')
  const [reward, setReward] = useState('')
  const [status, setStatus] = useState('')
  const [confidence, setConfidence] = useState('')
  const [recentlyLaunched, setRecentlyLaunched] = useState(false)
  const [sortKey, setSortKey] = useState('id')
  const [sortDir, setSortDir] = useState('desc')
  const [page, setPage] = useState(0)
  const PAGE_SIZE = 20

  async function load() {
    setLoading(true)
    try {
      const data = await api.programs({
        search,
        hosting_type: hosting,
        reward_type: reward,
        status,
        confidence,
        limit: 500,
      })
      setPrograms(data.programs || [])
      setTotal(data.total || 0)
    } catch (e) {
      console.error(e)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    const t = setTimeout(load, 250)
    return () => clearTimeout(t)
  }, [search, hosting, reward, status, confidence])

  const sorted = useMemo(() => {
    let arr = [...programs]
    if (recentlyLaunched) arr = arr.filter((p) => p.recently_launched)
    arr.sort((a, b) => {
      let av = a[sortKey]
      let bv = b[sortKey]
      if (sortKey === 'reward') {
        av = a.maximum_reward ?? 0
        bv = b.maximum_reward ?? 0
      }
      if (av == null) av = ''
      if (bv == null) bv = ''
      if (typeof av === 'string') return sortDir === 'asc' ? av.localeCompare(bv) : bv.localeCompare(av)
      return sortDir === 'asc' ? av - bv : bv - av
    })
    return arr
  }, [programs, sortKey, sortDir, recentlyLaunched])

  const pageCount = Math.max(1, Math.ceil(sorted.length / PAGE_SIZE))
  const pageItems = sorted.slice(page * PAGE_SIZE, page * PAGE_SIZE + PAGE_SIZE)

  function sortBy(key) {
    if (sortKey === key) {
      setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'))
    } else {
      setSortKey(key)
      setSortDir('desc')
    }
  }

  function Th({ label, k }) {
    return (
      <th className="th cursor-pointer select-none" onClick={() => sortBy(k)}>
        <span className="inline-flex items-center gap-1">
          {label}
          {sortKey === k && <ArrowUpDown className="w-3 h-3" />}
        </span>
      </th>
    )
  }

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-5">
      <div>
        <h2 className="text-2xl font-bold text-slate-100">Program Explorer</h2>
        <p className="text-sm text-slate-500 mt-0.5">{total} programs stored locally</p>
      </div>

      <div className="card p-4 flex flex-wrap gap-3 items-center">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-500" />
          <input
            className="input pl-9"
            placeholder="Search company, domain, program…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <select className="input w-auto" value={hosting} onChange={(e) => setHosting(e.target.value)}>
          {HOSTING.map((h) => <option key={h} value={h}>{h || 'All hosting'}</option>)}
        </select>
        <select className="input w-auto" value={reward} onChange={(e) => setReward(e.target.value)}>
          {REWARDS.map((r) => <option key={r} value={r}>{r || 'All rewards'}</option>)}
        </select>
        <select className="input w-auto" value={status} onChange={(e) => setStatus(e.target.value)}>
          {STATUSES.map((s) => <option key={s} value={s}>{s || 'All status'}</option>)}
        </select>
        <select className="input w-auto" value={confidence} onChange={(e) => setConfidence(e.target.value)}>
          {CONFIDENCES.map((c) => <option key={c} value={c}>{c || 'All confidence'}</option>)}
        </select>
        <label className="flex items-center gap-2 text-sm text-slate-300 cursor-pointer select-none">
          <input
            type="checkbox"
            checked={recentlyLaunched}
            onChange={(e) => setRecentlyLaunched(e.target.checked)}
            className="accent-cyan-500"
          />
          Recently launched
        </label>
      </div>

      <div className="card overflow-hidden">
        {loading ? (
          <div className="flex justify-center py-16"><Spinner className="w-7 h-7" /></div>
        ) : pageItems.length === 0 ? (
          <EmptyState title="No programs found" sub="Try adjusting filters or run a discovery." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full">
              <thead className="bg-base-800/60">
                <tr>
                  <Th label="Company" k="company_name" />
                  <Th label="Reward" k="reward" />
                  <th className="th">Scope</th>
                  <th className="th">Hosting</th>
                  <th className="th">Status</th>
                  <Th label="Confidence" k="confidence" />
                  <Th label="Launched" k="program_launch_date" />
                  <Th label="Discovered" k="first_seen" />
                  <Th label="Verified" k="last_verified" />
                </tr>
              </thead>
              <tbody>
                {pageItems.map((p) => (
                  <tr key={p.id} className="table-row" onClick={() => navigate(`/programs/${p.id}`)}>
                    <td className="td">
                      <p className="text-slate-200 font-medium">{p.company_name || p.company_domain || '—'}</p>
                      <p className="text-xs text-slate-500 truncate max-w-[260px]">{p.program_url}</p>
                    </td>
                    <td className="td mono text-xs text-slate-300">{rewardLabel(p)}</td>
                    <td className="td text-slate-400 max-w-[180px] truncate">{p.scope_summary || '—'}</td>
                    <td className="td">{hostingBadge(p.hosting_type)}</td>
                    <td className="td">{statusBadge(p.status)}</td>
                    <td className="td">{confidenceBadge(p.confidence)}</td>
                    <td className="td mono text-xs text-slate-300">
                      {p.program_launch_date || '—'}
                      {p.recently_launched && <span className="block"><Badge tone="violet">Recently launched</Badge></span>}
                    </td>
                    <td className="td mono text-xs text-slate-400">{formatDateTime(p.first_seen)}</td>
                    <td className="td mono text-xs text-slate-400">{formatDateTime(p.last_verified)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="flex items-center justify-between text-sm text-slate-400">
        <span>Page {page + 1} of {pageCount}</span>
        <div className="flex gap-2">
          <button className="btn-secondary" disabled={page === 0} onClick={() => setPage((p) => p - 1)}>Previous</button>
          <button className="btn-secondary" disabled={page >= pageCount - 1} onClick={() => setPage((p) => p + 1)}>Next</button>
        </div>
      </div>
    </div>
  )
}
