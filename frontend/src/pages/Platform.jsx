import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Globe, ExternalLink, Layers } from 'lucide-react'
import { api } from '../api.js'
import { Spinner, Badge, EmptyState, hostingBadge, statusBadge } from '../components/ui.jsx'

function rewardLabel(p) {
  if (p.reward_type !== 'PAID') return p.reward_type || '—'
  const cur = p.currency || 'USD'
  const lo = p.minimum_reward ?? 0
  const hi = p.maximum_reward
  if (hi == null) return `from $${lo.toLocaleString()} ${cur}`
  return `$${lo.toLocaleString()} – $${hi.toLocaleString()} ${cur}`
}

function isRecent(ts) {
  if (!ts) return false
  const then = new Date(ts)
  const now = new Date()
  return (now - then) < 7 * 24 * 60 * 60 * 1000
}

export default function Platform() {
  const navigate = useNavigate()
  const [platforms, setPlatforms] = useState([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    api
      .platforms()
      .then((d) => {
        setPlatforms(d.platforms || [])
        setTotal(d.total || 0)
      })
      .catch((e) => console.error(e))
      .finally(() => setLoading(false))
  }, [])

  if (loading) return <div className="flex justify-center py-20"><Spinner className="w-7 h-7" /></div>

  return (
    <div className="p-6 max-w-6xl mx-auto space-y-5">
      <div>
        <h2 className="text-2xl font-bold text-slate-100 flex items-center gap-2">
          <Globe className="w-6 h-6 text-accent-cyan" /> Platforms
        </h2>
        <p className="text-sm text-slate-500 mt-0.5">
          Programs hosted on third-party bounty platforms (HackerOne, Bugcrowd, Intigriti, …) — tracked for reference.
        </p>
      </div>

      <div className="flex items-center gap-3">
        <Badge tone="cyan">{total} third-party programs tracked</Badge>
        {platforms.length === 0 && <span className="text-sm text-slate-500">Run a discovery to populate this section.</span>}
      </div>

      {platforms.length === 0 ? (
        <div className="card">
          <EmptyState
            title="No platform programs yet"
            sub="Run a discovery — platform-targeted queries (HackerOne, Bugcrowd, Intigriti, YesWeHack, Immunefi, HackenProof) are included."
          />
        </div>
      ) : (
        <div className="space-y-5">
          {platforms.map((pl) => (
            <div key={pl.name} className="card overflow-hidden">
              <div className="px-5 py-3 border-b border-base-700 bg-base-800/50 flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Layers className="w-4 h-4 text-accent-cyan" />
                  <h3 className="font-semibold text-slate-100">{pl.name}</h3>
                  <Badge tone="cyan">{pl.count}</Badge>
                </div>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full">
                  <thead className="bg-base-800/40">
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
                    {pl.programs.map((p) => (
                      <tr key={p.id} className="table-row" onClick={() => navigate(`/programs/${p.id}`)}>
                        <td className="td">
                          <p className="text-slate-200 font-medium">
                            {p.company_name || p.program_name || '—'}
                            {isRecent(p.first_seen) && <Badge tone="violet">New</Badge>}
                          </p>
                          <p className="text-xs text-slate-500 truncate max-w-[300px]">{p.program_url}</p>
                        </td>
                        <td className="td mono text-xs text-slate-300">{rewardLabel(p)}</td>
                        <td className="td">{statusBadge(p.status)}</td>
                        <td className="td">{p.confidence}</td>
                        <td className="td mono text-xs text-slate-400">{p.first_seen?.slice(0, 10) || '—'}</td>
                        <td className="td text-right">
                          <a
                            href={p.program_url}
                            target="_blank"
                            rel="noreferrer"
                            onClick={(e) => e.stopPropagation()}
                            className="text-accent-cyan hover:text-cyan-300 inline-flex items-center gap-1"
                          >
                            <ExternalLink className="w-4 h-4" />
                          </a>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
