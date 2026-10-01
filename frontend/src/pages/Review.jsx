import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { CheckCircle2, XCircle, RefreshCw } from 'lucide-react'
import { api } from '../api.js'
import { Spinner, Badge, EmptyState, useToast } from '../components/ui.jsx'

export default function Review() {
  const toast = useToast()
  const navigate = useNavigate()
  const [items, setItems] = useState([])
  const [loading, setLoading] = useState(true)

  async function load() {
    setLoading(true)
    try {
      const r = await api.review()
      setItems(r.programs || [])
    } catch (e) {
      console.error(e)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
  }, [])

  async function decide(id, decision) {
    try {
      await api.reviewDecision(id, decision)
      toast.success(decision === 'approve' ? 'Approved' : decision === 'reject' ? 'Rejected' : 'Queued for re-verification')
      load()
    } catch (e) {
      toast.error(e.message)
    }
  }

  return (
    <div className="p-6 max-w-5xl mx-auto space-y-5">
      <div>
        <h2 className="text-2xl font-bold text-slate-100">Manual Review Queue</h2>
        <p className="text-sm text-slate-500 mt-0.5">
          Programs that could not be verified automatically. Manual approval is recorded separately and never fabricates evidence.
        </p>
      </div>

      {loading ? (
        <div className="flex justify-center py-20"><Spinner className="w-7 h-7" /></div>
      ) : items.length === 0 ? (
        <div className="card"><EmptyState title="Review queue empty" sub="Nothing needs manual review right now." /></div>
      ) : (
        <div className="space-y-4">
          {items.map(({ program: p, evidence }) => (
            <div key={p.id} className="card p-5">
              <div className="flex items-start justify-between gap-4">
                <div className="min-w-0">
                  <button className="text-slate-100 font-semibold hover:text-accent-cyan text-left" onClick={() => navigate(`/programs/${p.id}`)}>
                    {p.company_name || p.company_domain || '—'}
                  </button>
                  <p className="text-xs text-slate-500 truncate mono mt-0.5">{p.program_url}</p>
                </div>
                <Badge tone="amber">Needs review</Badge>
              </div>

              {p.review_reason && (
                <div className="mt-3 rounded-lg border border-accent-amber/30 bg-accent-amber/5 p-3 text-sm text-accent-amber">
                  <span className="font-semibold">Missing / uncertain:</span> {p.review_reason}
                </div>
              )}

              {evidence.length > 0 && (
                <div className="mt-3">
                  <p className="text-xs uppercase tracking-wider text-slate-500 font-medium mb-2">Available evidence</p>
                  <div className="flex flex-wrap gap-2">
                    {evidence.map((e, i) => (
                      <span key={i} className="text-xs bg-base-900 border border-base-700 rounded-md px-2 py-1 text-slate-300">
                        {e.field}: {e.value}
                      </span>
                    ))}
                  </div>
                </div>
              )}

              <div className="mt-4 flex gap-2">
                <button className="btn-primary" onClick={() => decide(p.id, 'approve')}>
                  <CheckCircle2 className="w-4 h-4" /> Approve
                </button>
                <button className="btn-danger" onClick={() => decide(p.id, 'reject')}>
                  <XCircle className="w-4 h-4" /> Reject
                </button>
                <button className="btn-secondary" onClick={() => decide(p.id, 'requeue')}>
                  <RefreshCw className="w-4 h-4" /> Re-verify
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
