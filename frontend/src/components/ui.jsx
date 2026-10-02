import React, { createContext, useCallback, useContext, useState } from 'react'
import { AlertTriangle, CheckCircle2, Info, XCircle } from 'lucide-react'

const ToastContext = createContext(null)

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([])

  const push = useCallback((kind, message) => {
    const id = Date.now() + Math.random()
    setToasts((t) => [...t, { id, kind, message }])
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 4500)
  }, [])

  const toast = {
    success: (m) => push('success', m),
    error: (m) => push('error', m),
    info: (m) => push('info', m),
    warning: (m) => push('warning', m),
  }

  return (
    <ToastContext.Provider value={toast}>
      {children}
      <div className="fixed bottom-4 right-4 z-[100] flex flex-col gap-2 w-80">
        {toasts.map((t) => (
          <Toast key={t.id} toast={t} />
        ))}
      </div>
    </ToastContext.Provider>
  )
}

const ICONS = {
  success: <CheckCircle2 className="w-5 h-5 text-accent-green" />,
  error: <XCircle className="w-5 h-5 text-accent-red" />,
  info: <Info className="w-5 h-5 text-accent-cyan" />,
  warning: <AlertTriangle className="w-5 h-5 text-accent-amber" />,
}

function Toast({ toast }) {
  const border = {
    success: 'border-accent-green/40',
    error: 'border-accent-red/40',
    info: 'border-accent-cyan/40',
    warning: 'border-accent-amber/40',
  }[toast.kind]
  return (
    <div className={`card border ${border} p-3 flex items-start gap-3 shadow-xl animate-in`}>
      {ICONS[toast.kind]}
      <p className="text-sm text-slate-200 break-words">{toast.message}</p>
    </div>
  )
}

export const useToast = () => useContext(ToastContext)

// All timestamps are displayed in Bangladesh local time (Asia/Dhaka).
const BD = 'Asia/Dhaka'

export function formatDateTime(ts) {
  if (!ts) return '—'
  const d = new Date(ts)
  if (isNaN(d.getTime())) return ts
  const s = new Intl.DateTimeFormat('sv-SE', {
    timeZone: BD,
    year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', second: '2-digit',
    hour12: false,
  }).format(d)
  return `${s} BD`
}

export function formatDate(ts) {
  if (!ts) return '—'
  const d = new Date(ts)
  if (isNaN(d.getTime())) return ts
  return new Intl.DateTimeFormat('sv-SE', { timeZone: BD }).format(d)
}

export function Spinner({ className = 'w-6 h-6' }) {
  return (
    <svg className={`animate-spin text-accent-cyan ${className}`} viewBox="0 0 24 24" fill="none">
      <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
      <path className="opacity-90" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
    </svg>
  )
}

export function StatCard({ label, value, sub, icon: Icon, tone = 'cyan' }) {
  const tones = {
    cyan: 'text-accent-cyan',
    green: 'text-accent-green',
    amber: 'text-accent-amber',
    red: 'text-accent-red',
    violet: 'text-accent-violet',
    blue: 'text-accent-blue',
  }
  return (
    <div className="card p-4 flex flex-col gap-2">
      <div className="flex items-center justify-between">
        <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">{label}</span>
        {Icon && <Icon className={`w-5 h-5 ${tones[tone]}`} />}
      </div>
      <span className={`text-3xl font-bold ${tones[tone]}`}>{value}</span>
      {sub && <span className="text-xs text-slate-500">{sub}</span>}
    </div>
  )
}

const BADGE_TONES = {
  green: 'bg-accent-green/15 text-accent-green border-accent-green/30',
  red: 'bg-accent-red/15 text-accent-red border-accent-red/30',
  amber: 'bg-accent-amber/15 text-accent-amber border-accent-amber/30',
  cyan: 'bg-accent-cyan/15 text-accent-cyan border-accent-cyan/30',
  blue: 'bg-accent-blue/15 text-accent-blue border-accent-blue/30',
  violet: 'bg-accent-violet/15 text-accent-violet border-accent-violet/30',
  slate: 'bg-base-700/60 text-slate-300 border-base-600',
}

export function Badge({ children, tone = 'slate' }) {
  return (
    <span className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-medium ${BADGE_TONES[tone]}`}>
      {children}
    </span>
  )
}

export function hostingBadge(hosting) {
  if (hosting === 'SELF_HOSTED') return <Badge tone="green">Self-hosted</Badge>
  if (hosting === 'THIRD_PARTY') return <Badge tone="amber">Third-party</Badge>
  return <Badge tone="slate">{hosting || 'Unknown'}</Badge>
}

export function statusBadge(status) {
  const tone = {
    ACTIVE: 'green',
    CLOSED: 'red',
    PAUSED: 'amber',
    UNKNOWN: 'slate',
  }[status] || 'slate'
  return <Badge tone={tone}>{status || 'Unknown'}</Badge>
}

export function confidenceBadge(confidence) {
  const tone = {
    HIGH: 'green',
    MEDIUM: 'cyan',
    LOW: 'amber',
    NEEDS_REVIEW: 'violet',
  }[confidence] || 'slate'
  return <Badge tone={tone}>{confidence}</Badge>
}

export function EmptyState({ title, sub }) {
  return (
    <div className="flex flex-col items-center justify-center py-16 text-center">
      <div className="text-4xl mb-3 opacity-40">🔍</div>
      <p className="text-slate-300 font-medium">{title}</p>
      {sub && <p className="text-sm text-slate-500 mt-1 max-w-md">{sub}</p>}
    </div>
  )
}
