import { useEffect, useState } from 'react'
import { useParams, Link } from 'react-router-dom'
import { ExternalLink, ArrowLeft, ShieldCheck, Mail, FileText } from 'lucide-react'
import { api } from '../api.js'
import { Spinner, Badge, hostingBadge, statusBadge, confidenceBadge, formatDateTime } from '../components/ui.jsx'

function Field({ label, value, mono = false }) {
  return (
    <div>
      <dt className="text-xs uppercase tracking-wider text-slate-500 font-medium">{label}</dt>
      <dd className={`text-sm text-slate-200 mt-0.5 break-words ${mono ? 'mono' : ''}`}>{value || '—'}</dd>
    </div>
  )
}

export default function ProgramDetail() {
  const { id } = useParams()
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    setLoading(true)
    api
      .program(id)
      .then(setData)
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false))
  }, [id])

  if (loading) return <div className="flex justify-center py-20"><Spinner className="w-7 h-7" /></div>
  if (error) return <div className="p-6 text-accent-red">Failed to load: {error}</div>

  const p = data.program

  return (
    <div className="p-6 max-w-5xl mx-auto space-y-5">
      <Link to="/programs" className="inline-flex items-center gap-1 text-sm text-slate-400 hover:text-slate-200">
        <ArrowLeft className="w-4 h-4" /> Back to programs
      </Link>

      <div className="card p-6">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 className="text-2xl font-bold text-slate-100">{p.company_name || 'Unknown organization'}</h2>
            <p className="text-slate-400 mt-0.5">{p.program_name || p.program_url}</p>
          </div>
          <a
            href={p.program_url}
            target="_blank"
            rel="noreferrer"
            className="btn-primary shrink-0"
          >
            <ExternalLink className="w-4 h-4" /> Official page
          </a>
        </div>

        <div className="flex flex-wrap gap-2 mt-4">
          {hostingBadge(p.hosting_type)}
          {statusBadge(p.status)}
          {confidenceBadge(p.confidence)}
          <Badge tone={p.reward_type === 'PAID' ? 'green' : 'slate'}>
            {p.reward_type === 'PAID' ? 'Paid bounty' : p.reward_type}
          </Badge>
          {p.needs_review && <Badge tone="amber">Needs review</Badge>}
          {p.rejected && <Badge tone="red">Rejected</Badge>}
          {p.manually_approved && <Badge tone="green">Manually approved</Badge>}
          {p.recently_launched && <Badge tone="violet">Recently launched</Badge>}
          {p.saturation === 'LOW_SATURATION' && <Badge tone="cyan">Low-saturation signals</Badge>}
        </div>

        <dl className="grid grid-cols-1 md:grid-cols-3 gap-x-6 gap-y-4 mt-6">
          <Field label="Reward range" value={p.reward_type === 'PAID'
            ? `${p.minimum_reward != null ? `$${p.minimum_reward.toLocaleString()}` : '—'} – ${p.maximum_reward != null ? `$${p.maximum_reward.toLocaleString()}` : '—'} ${p.currency || 'USD'}`
            : '—'} />
          <Field label="Currency" value={p.currency || '—'} />
          <Field label="Platform" value={p.platform || 'Self-hosted'} />
          <Field label="Company domain" value={p.company_domain} mono />
          <Field label="Canonical URL" value={p.canonical_url} mono />
          <Field label="Submission method" value={p.submission_method} />
          <Field label="Security email" value={p.security_email} mono />
          <Field label="Hall of fame" value={p.hall_of_fame_url} mono />
          <Field label="Launch date" value={p.program_launch_date} mono />
          <Field label="Updated date" value={p.program_updated_date} mono />
          <Field label="Eligibility" value={p.eligibility_summary} />
          <Field label="Disclosure / policy" value={p.policy_summary} />
          <Field label="First seen" value={formatDateTime(p.first_seen)} mono />
          <Field label="Last seen" value={formatDateTime(p.last_seen)} mono />
          <Field label="Last verified" value={formatDateTime(p.last_verified)} mono />
        </dl>

        <div className="mt-5">
          <h3 className="text-sm font-semibold text-slate-200 mb-1.5 flex items-center gap-2"><ShieldCheck className="w-4 h-4 text-accent-cyan" /> Scope</h3>
          <p className="text-sm text-slate-300 bg-base-900 rounded-lg p-3">{p.scope_summary || 'No scope summary extracted.'}</p>
        </div>

        {p.review_reason && (
          <div className="mt-4 rounded-lg border border-accent-amber/30 bg-accent-amber/5 p-3 text-sm text-accent-amber">
            Review reason: {p.review_reason}
          </div>
        )}
        {p.reject_reason && (
          <div className="mt-4 rounded-lg border border-accent-red/30 bg-accent-red/5 p-3 text-sm text-accent-red">
            Rejection reason: {p.reject_reason}
          </div>
        )}
      </div>

      <div className="card p-6">
        <h3 className="font-semibold text-slate-200 mb-3 flex items-center gap-2"><FileText className="w-4 h-4 text-accent-cyan" /> Evidence</h3>
        {(data.program.evidence || []).length === 0 ? (
          <p className="text-sm text-slate-500">No evidence recorded.</p>
        ) : (
          <ul className="space-y-2">
            {data.program.evidence.map((e, i) => (
              <li key={i} className="rounded-lg bg-base-900 p-3 border border-base-700">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold uppercase tracking-wider text-accent-cyan">{e.field}</span>
                  {e.currency && <span className="text-xs text-slate-500">{e.currency}</span>}
                </div>
                <p className="text-sm text-slate-200 mt-1">{e.value}</p>
                {e.evidence_text && <p className="text-xs text-slate-500 mt-1">“{e.evidence_text}”</p>}
                {e.source && <p className="text-xs text-slate-600 mt-0.5 mono truncate">{e.source}</p>}
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className="grid md:grid-cols-2 gap-5">
        <div className="card p-6">
          <h3 className="font-semibold text-slate-200 mb-3">Discovery sources</h3>
          {(data.sources || []).length === 0 ? (
            <p className="text-sm text-slate-500">None recorded.</p>
          ) : (
            <ul className="space-y-2">
              {data.sources.map((s, i) => (
                <li key={i} className="flex items-center justify-between text-sm">
                  <span className="text-slate-300 capitalize">{s.source}</span>
                  <span className="text-xs text-slate-500 mono truncate ml-2">{formatDateTime(s.first_seen)}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
        <div className="card p-6">
          <h3 className="font-semibold text-slate-200 mb-3">Change history</h3>
          {(data.changes || []).length === 0 ? (
            <p className="text-sm text-slate-500">No changes recorded.</p>
          ) : (
            <ul className="space-y-2 max-h-64 overflow-y-auto">
              {data.changes.map((c) => (
                <li key={c.id} className="text-sm">
                  <span className="text-slate-300">{c.field.replace(/_/g, ' ')}</span>
                  <span className="text-slate-500 ml-2">{c.previous_value} → {c.current_value}</span>
                  <span className="text-xs text-slate-600 block">{formatDateTime(c.detected_at)}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>
  )
}
