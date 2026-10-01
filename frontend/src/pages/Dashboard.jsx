import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Database,
  ShieldCheck,
  Sparkles,
  GitCompareArrows,
  ClipboardCheck,
  XCircle,
  Radar,
  MessageSquare,
  Clock,
} from 'lucide-react'
import { PieChart, Pie, Cell, BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer } from 'recharts'
import { api } from '../api.js'
import { StatCard, Spinner, Badge, EmptyState } from '../components/ui.jsx'

const HOSTING_COLORS = { SELF_HOSTED: '#22c55e', THIRD_PARTY: '#f59e0b', UNKNOWN: '#64748b' }
const REWARD_COLORS = { PAID: '#22c55e', VDP: '#3b82f6', HALL_OF_FAME: '#a78bfa', SWAG: '#22d3ee', NONE: '#64748b', UNKNOWN: '#475569' }

export default function Dashboard() {
  const [status, setStatus] = useState(null)
  const [changes, setChanges] = useState([])
  const [programs, setPrograms] = useState([])
  const [loading, setLoading] = useState(true)

  async function load() {
    try {
      const [s, c, p] = await Promise.all([
        api.status(),
        api.changes(8),
        api.programs({ limit: 500 }),
      ])
      setStatus(s)
      setChanges(c.changes || [])
      setPrograms(p.programs || [])
    } catch (e) {
      console.error(e)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
  }, [])

  if (loading) {
    return (
      <div className="flex items-center justify-center h-full">
        <Spinner className="w-8 h-8" />
      </div>
    )
  }

  const stats = status?.programs || {}
  const disc = status?.discovery || {}
  const discord = status?.discord || {}

  const hostingData = Object.entries(
    programs.reduce((acc, p) => {
      const k = p.hosting_type || 'UNKNOWN'
      acc[k] = (acc[k] || 0) + 1
      return acc
    }, {}),
  ).map(([name, value]) => ({ name, value }))

  const rewardData = Object.entries(
    programs.reduce((acc, p) => {
      const k = p.reward_type || 'UNKNOWN'
      acc[k] = (acc[k] || 0) + 1
      return acc
    }, {}),
  ).map(([name, value]) => ({ name, value }))

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold text-slate-100">Dashboard</h2>
          <p className="text-sm text-slate-500 mt-0.5">
            Self-hosted bug bounty discovery overview
          </p>
        </div>
        <div className="flex items-center gap-2">
          {disc.running ? (
            <Badge tone="cyan"><Radar className="w-3 h-3 mr-1" /> Discovery running</Badge>
          ) : (
            <Badge tone="slate">Idle</Badge>
          )}
          <Badge tone={discord.configured ? 'green' : 'red'}>
            <MessageSquare className="w-3 h-3 mr-1" /> Discord {discord.configured ? 'ready' : 'not set'}
          </Badge>
        </div>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-4">
        <StatCard label="Programs" value={stats.total ?? 0} icon={Database} tone="cyan" />
        <StatCard label="Verified paid" value={stats.verified ?? 0} icon={ShieldCheck} tone="green" />
        <StatCard label="Self-hosted paid" value={stats.self_hosted_paid ?? 0} icon={Sparkles} tone="violet" />
        <StatCard label="Needs review" value={stats.needs_review ?? 0} icon={ClipboardCheck} tone="amber" />
        <StatCard label="Rejected" value={stats.rejected ?? 0} icon={XCircle} tone="red" />
        <StatCard
          label="Last discovery"
          value={status?.last_discovery ? status.last_discovery.slice(0, 10) : '—'}
          icon={Clock}
          tone="blue"
        />
      </div>

      <div className="grid lg:grid-cols-2 gap-6">
        <div className="card p-5">
          <h3 className="font-semibold text-slate-200 mb-4">Hosting distribution</h3>
          {hostingData.length === 0 ? (
            <EmptyState title="No data yet" sub="Run a discovery to populate charts." />
          ) : (
            <ResponsiveContainer width="100%" height={240}>
              <PieChart>
                <Pie data={hostingData} dataKey="value" nameKey="name" innerRadius={55} outerRadius={90} paddingAngle={3}>
                  {hostingData.map((e) => (
                    <Cell key={e.name} fill={HOSTING_COLORS[e.name] || '#64748b'} />
                  ))}
                </Pie>
                <Tooltip contentStyle={{ background: '#0f1320', border: '1px solid #1d2538', borderRadius: 8 }} />
              </PieChart>
            </ResponsiveContainer>
          )}
          <div className="flex gap-4 justify-center mt-2">
            {hostingData.map((e) => (
              <span key={e.name} className="flex items-center gap-1.5 text-xs text-slate-400">
                <span className="w-2.5 h-2.5 rounded-full" style={{ background: HOSTING_COLORS[e.name] || '#64748b' }} />
                {e.name}
              </span>
            ))}
          </div>
        </div>

        <div className="card p-5">
          <h3 className="font-semibold text-slate-200 mb-4">Reward classification</h3>
          {rewardData.length === 0 ? (
            <EmptyState title="No data yet" sub="Run a discovery to populate charts." />
          ) : (
            <ResponsiveContainer width="100%" height={240}>
              <BarChart data={rewardData}>
                <XAxis dataKey="name" stroke="#475569" tick={{ fill: '#94a3b8', fontSize: 12 }} />
                <YAxis stroke="#475569" tick={{ fill: '#94a3b8', fontSize: 12 }} allowDecimals={false} />
                <Tooltip cursor={{ fill: '#141a2b' }} contentStyle={{ background: '#0f1320', border: '1px solid #1d2538', borderRadius: 8 }} />
                <Bar dataKey="value" radius={[4, 4, 0, 0]}>
                  {rewardData.map((e) => (
                    <Cell key={e.name} fill={REWARD_COLORS[e.name] || '#64748b'} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          )}
        </div>
      </div>

      <div className="card p-5">
        <div className="flex items-center justify-between mb-3">
          <h3 className="font-semibold text-slate-200 flex items-center gap-2">
            <GitCompareArrows className="w-4 h-4 text-accent-cyan" /> Recent changes
          </h3>
          <Link to="/changes" className="text-xs text-accent-cyan hover:underline">View all</Link>
        </div>
        {changes.length === 0 ? (
          <EmptyState title="No changes detected" sub="Changes to existing programs appear here." />
        ) : (
          <ul className="divide-y divide-base-700">
            {changes.map((c) => (
              <li key={c.id} className="py-2.5 flex items-center justify-between gap-4">
                <div className="min-w-0">
                  <p className="text-sm text-slate-200 truncate">{c.company_name || '—'}</p>
                  <p className="text-xs text-slate-500 truncate">{c.field.replace(/_/g, ' ')}</p>
                </div>
                <div className="text-xs text-slate-400 text-right shrink-0">
                  <p className="line-through text-slate-600">{c.previous_value || '—'}</p>
                  <p className="text-accent-green">{c.current_value || '—'}</p>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  )
}
