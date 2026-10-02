import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { GitCompareArrows, Sparkles } from 'lucide-react'
import { api } from '../api.js'
import { Spinner, Badge, EmptyState, formatDateTime } from '../components/ui.jsx'

const KIND_TONE = {
  reward: 'green',
  scope: 'cyan',
  status: 'amber',
  reporting: 'blue',
  policy: 'violet',
}

function kindLabel(kind) {
  return { reward: 'Reward', scope: 'Scope', status: 'Status', reporting: 'Reporting', policy: 'Policy' }[kind] || kind
}

export default function Changes() {
  const navigate = useNavigate()
  const [tab, setTab] = useState('changes')
  const [changes, setChanges] = useState([])
  const [newPrograms, setNewPrograms] = useState([])
  const [loading, setLoading] = useState(true)

  async function load() {
    setLoading(true)
    try {
      const [c, p] = await Promise.all([api.changes(300), api.programs({ limit: 100 })])
      setChanges(c.changes || [])
      setNewPrograms((p.programs || []).slice(0, 30))
    } catch (e) {
      console.error(e)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
  }, [])

  if (loading) return <div className="flex justify-center py-20"><Spinner className="w-7 h-7" /></div>

  return (
    <div className="p-6 max-w-5xl mx-auto space-y-5">
      <div>
        <h2 className="text-2xl font-bold text-slate-100">New Programs & Changes</h2>
        <p className="text-sm text-slate-500 mt-0.5">Material changes to tracked programs</p>
      </div>

      <div className="flex gap-1 bg-base-850 border border-base-700 rounded-lg p-1 w-fit">
        <TabButton active={tab === 'changes'} onClick={() => setTab('changes')}>
          <GitCompareArrows className="w-4 h-4" /> Changes ({changes.length})
        </TabButton>
        <TabButton active={tab === 'new'} onClick={() => setTab('new')}>
          <Sparkles className="w-4 h-4" /> Recently discovered ({newPrograms.length})
        </TabButton>
      </div>

      {tab === 'changes' ? (
        changes.length === 0 ? (
          <div className="card"><EmptyState title="No changes detected" sub="Changes appear after re-discovery or verification." /></div>
        ) : (
          <div className="space-y-3">
            {changes.map((c) => (
              <div key={c.id} className="card p-4">
                <div className="flex items-center justify-between gap-4">
                  <div className="min-w-0">
                    <button
                      className="text-slate-100 font-medium hover:text-accent-cyan text-left truncate"
                      onClick={() => c.program_id && navigate(`/programs/${c.program_id}`)}
                    >
                      {c.company_name || '—'}
                    </button>
                    <p className="text-xs text-slate-500 truncate">{c.program_url}</p>
                  </div>
                  <Badge tone={KIND_TONE[c.change_kind] || 'slate'}>{kindLabel(c.change_kind)}</Badge>
                </div>
                <div className="mt-3 grid grid-cols-[1fr_auto_1fr] items-center gap-3 text-sm">
                  <div className="rounded-lg bg-base-900 p-2.5 border border-base-700">
                    <p className="text-[11px] text-slate-500 uppercase mb-0.5">Previous</p>
                    <p className="text-slate-400 line-through">{c.previous_value || '—'}</p>
                  </div>
                  <span className="text-accent-cyan">→</span>
                  <div className="rounded-lg bg-accent-green/5 p-2.5 border border-accent-green/30">
                    <p className="text-[11px] text-accent-green/70 uppercase mb-0.5">Current</p>
                    <p className="text-accent-green">{c.current_value || '—'}</p>
                  </div>
                </div>
                <p className="text-xs text-slate-600 mt-2 mono">{formatDateTime(c.detected_at)}</p>
              </div>
            ))}
          </div>
        )
      ) : newPrograms.length === 0 ? (
        <div className="card"><EmptyState title="No programs discovered yet" sub="Run a discovery to find programs." /></div>
      ) : (
        <div className="card overflow-hidden">
          <table className="w-full">
            <thead className="bg-base-800/60">
              <tr>
                <th className="th">Company</th>
                <th className="th">Reward</th>
                <th className="th">Hosting</th>
                <th className="th">Discovered</th>
              </tr>
            </thead>
            <tbody>
              {newPrograms.map((p) => (
                <tr key={p.id} className="table-row" onClick={() => navigate(`/programs/${p.id}`)}>
                  <td className="td">
                    <p className="text-slate-200 font-medium">{p.company_name || p.company_domain || '—'}</p>
                    <p className="text-xs text-slate-500 truncate max-w-[300px]">{p.program_url}</p>
                  </td>
                  <td className="td mono text-xs">{p.reward_type === 'PAID'
                    ? `$${(p.minimum_reward ?? 0).toLocaleString()} – $${(p.maximum_reward ?? 0).toLocaleString()}`
                    : p.reward_type}</td>
                  <td className="td"><Badge tone={p.hosting_type === 'SELF_HOSTED' ? 'green' : 'amber'}>{p.hosting_type}</Badge></td>
                  <td className="td mono text-xs text-slate-400">{formatDateTime(p.first_seen)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}

function TabButton({ active, onClick, children }) {
  return (
    <button
      onClick={onClick}
      className={`flex items-center gap-2 rounded-md px-4 py-2 text-sm font-medium transition-colors ${
        active ? 'bg-base-700 text-slate-100' : 'text-slate-400 hover:text-slate-200'
      }`}
    >
      {children}
    </button>
  )
}
