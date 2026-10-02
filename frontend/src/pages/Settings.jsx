import { useEffect, useState } from 'react'
import { Save, Send, MessageSquare, Clock, BellRing } from 'lucide-react'
import { api } from '../api.js'
import { Spinner, Badge, useToast, formatDateTime } from '../components/ui.jsx'

const SCHEDULE_OPTIONS = [
  { value: 'manual', label: 'Manual only' },
  { value: '6h', label: 'Every 6 hours' },
  { value: '12h', label: 'Every 12 hours' },
  { value: '24h', label: 'Every 24 hours' },
  { value: 'custom', label: 'Custom interval (hours)' },
]

export default function Settings() {
  const toast = useToast()
  const [settings, setSettings] = useState(null)
  const [loading, setLoading] = useState(true)
  const [programWebhook, setProgramWebhook] = useState('')
  const [reconWebhook, setReconWebhook] = useState('')
  const [clearProgram, setClearProgram] = useState(false)
  const [clearRecon, setClearRecon] = useState(false)
  const [testing, setTesting] = useState('')
  const [saving, setSaving] = useState(false)
  const [notifications, setNotifications] = useState([])

  async function load() {
    try {
      const [s, n] = await Promise.all([api.settings(), api.notifications(100)])
      setSettings(s)
      setNotifications(n.notifications || [])
    } catch (e) {
      console.error(e)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
  }, [])

  async function save() {
    setSaving(true)
    try {
      const payload = {}
      if (programWebhook.trim()) payload.discord_webhook_url = programWebhook.trim()
      if (clearProgram) payload.clear_webhook = true
      if (reconWebhook.trim()) payload.recon_webhook_url = reconWebhook.trim()
      if (clearRecon) payload.clear_recon_webhook = true
      const s = await api.saveSettings(payload)
      setSettings(s)
      setProgramWebhook('')
      setReconWebhook('')
      setClearProgram(false)
      setClearRecon(false)
      toast.success('Settings saved')
    } catch (e) {
      toast.error(e.message)
    } finally {
      setSaving(false)
    }
  }

  async function toggle(field, value) {
    try {
      const s = await api.saveSettings({ [field]: value })
      setSettings(s)
      toast.success('Updated')
    } catch (e) {
      toast.error(e.message)
    }
  }

  async function testWebhook(which, url) {
    setTesting(which)
    try {
      const r = await api.testWebhook(url.trim() || null, which)
      if (r.success) toast.success(`${which === 'recon' ? 'Recon' : 'Programs'} webhook test successful`)
      else toast.error(`Webhook failed: ${r.error}`)
    } catch (e) {
      toast.error(e.message)
    } finally {
      setTesting('')
    }
  }

  if (loading) return <div className="flex justify-center py-20"><Spinner className="w-7 h-7" /></div>

  const s = settings

  return (
    <div className="p-6 max-w-4xl mx-auto space-y-5">
      <div>
        <h2 className="text-2xl font-bold text-slate-100">Settings</h2>
        <p className="text-sm text-slate-500 mt-0.5">Discord, notifications, and scheduling</p>
      </div>

      {/* Webhooks — one per job type */}
      <WebhookCard
        title="Program discovery webhook"
        hint="Receives bug-bounty program discovery / change / status notifications."
        configured={s.webhook_configured}
        value={programWebhook}
        onChange={setProgramWebhook}
        clear={clearProgram}
        onClear={setClearProgram}
        testing={testing === 'programs'}
        onTest={() => testWebhook('programs', programWebhook)}
        onSave={save}
        saving={saving}
      />
      <WebhookCard
        title="Recon webhook"
        hint="Receives recon results (summary embed + attached report). Leave empty to fall back to the program webhook. Each recon target can also override this."
        configured={s.recon_webhook_configured}
        value={reconWebhook}
        onChange={setReconWebhook}
        clear={clearRecon}
        onClear={setClearRecon}
        testing={testing === 'recon'}
        onTest={() => testWebhook('recon', reconWebhook)}
        onSave={save}
        saving={saving}
      />

      {/* Notification toggles */}
      <div className="card p-6">
        <h3 className="font-semibold text-slate-200 flex items-center gap-2 mb-4">
          <BellRing className="w-4 h-4 text-accent-cyan" /> Notification controls
        </h3>
        <ToggleRow label="Enable all notifications" checked={s.notifications_enabled} onChange={(v) => toggle('notifications_enabled', v)} />
        <div className="ml-6 space-y-3 mt-3 opacity-80">
          <ToggleRow label="New programs" checked={s.notify_new} onChange={(v) => toggle('notify_new', v)} />
          <ToggleRow label="Reward changes" checked={s.notify_reward_change} onChange={(v) => toggle('notify_reward_change', v)} />
          <ToggleRow label="Scope changes" checked={s.notify_scope_change} onChange={(v) => toggle('notify_scope_change', v)} />
          <ToggleRow label="Status changes" checked={s.notify_status_change} onChange={(v) => toggle('notify_status_change', v)} />
          <ToggleRow label="Eligibility changes" checked={s.notify_eligibility_change} onChange={(v) => toggle('notify_eligibility_change', v)} />
          <ToggleRow label="Policy / disclosure changes" checked={s.notify_policy_change} onChange={(v) => toggle('notify_policy_change', v)} />
          <ToggleRow label="Recon scan results (brief + attachment)" checked={s.notify_recon} onChange={(v) => toggle('notify_recon', v)} />
        </div>
      </div>

      {/* Scheduler */}
      <div className="card p-6">
        <h3 className="font-semibold text-slate-200 flex items-center gap-2 mb-4">
          <Clock className="w-4 h-4 text-accent-cyan" /> Automatic discovery
        </h3>
        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="label">Schedule</label>
            <select
              className="input"
              value={s.schedule_mode}
              onChange={(e) => toggle('schedule_mode', e.target.value)}
            >
              {SCHEDULE_OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
            </select>
          </div>
          {s.schedule_mode === 'custom' && (
            <div>
              <label className="label">Interval (hours)</label>
              <input
                type="number"
                min="1"
                className="input"
                value={s.schedule_interval_hours || ''}
                onChange={(e) => toggle('schedule_interval_hours', parseFloat(e.target.value) || 0)}
              />
            </div>
          )}
        </div>
        <p className="text-xs text-slate-500 mt-3">
          Scheduling runs while the local backend is running. Next run is computed live.
        </p>
      </div>

      {/* Notification history */}
      <div className="card p-6">
        <h3 className="font-semibold text-slate-200 mb-4">Notification history</h3>
        {notifications.length === 0 ? (
          <p className="text-sm text-slate-500">No notifications sent yet.</p>
        ) : (
          <ul className="divide-y divide-base-700 max-h-72 overflow-y-auto">
            {notifications.map((n) => (
              <li key={n.id} className="py-2.5 flex items-center justify-between text-sm">
                <div className="flex items-center gap-2">
                  <Badge tone={n.success ? 'green' : 'red'}>{n.success ? 'sent' : 'failed'}</Badge>
                  <span className="text-slate-300 capitalize">{n.kind}</span>
                </div>
                <div className="text-right">
                  <p className="text-xs text-slate-400 mono">{formatDateTime(n.sent_at)}</p>
                  {n.error && <p className="text-xs text-accent-red">{n.error}</p>}
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  )
}

function WebhookCard({ title, hint, configured, value, onChange, clear, onClear, testing, onTest, onSave, saving }) {
  return (
    <div className="card p-6">
      <h3 className="font-semibold text-slate-200 flex items-center gap-2 mb-1">
        <MessageSquare className="w-4 h-4 text-accent-cyan" /> {title}
      </h3>
      <p className="text-xs text-slate-500 mb-3">{hint}</p>
      <div className="flex items-center gap-2 mb-3">
        <Badge tone={configured ? 'green' : 'red'}>{configured ? 'Configured' : 'Not configured'}</Badge>
        {!configured && (
          <p className="text-xs text-slate-500">Create a webhook in Discord → channel → Integrations → Webhooks.</p>
        )}
      </div>
      <label className="label">Webhook URL</label>
      <input
        type="password"
        className="input mono"
        placeholder={configured ? '•••••••• (enter a new URL to replace)' : 'https://discord.com/api/webhooks/…'}
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
      {configured && (
        <label className="flex items-center gap-2 mt-2 text-xs text-slate-400">
          <input type="checkbox" checked={clear} onChange={(e) => onClear(e.target.checked)} />
          Clear stored webhook
        </label>
      )}
      <div className="flex gap-2 mt-4">
        <button className="btn-secondary" onClick={onTest} disabled={testing || (!value.trim() && !configured)}>
          {testing ? <Spinner className="w-4 h-4" /> : <Send className="w-4 h-4" />} Test
        </button>
        <button className="btn-primary" onClick={onSave} disabled={saving}>
          <Save className="w-4 h-4" /> Save
        </button>
      </div>
    </div>
  )
}

function ToggleRow({ label, checked, onChange }) {
  return (
    <label className="flex items-center justify-between py-1 cursor-pointer">
      <span className="text-sm text-slate-300">{label}</span>
      <button
        type="button"
        onClick={() => onChange(!checked)}
        className={`relative w-11 h-6 rounded-full transition-colors ${checked ? 'bg-accent-green' : 'bg-base-600'}`}
      >
        <span className={`absolute top-0.5 w-5 h-5 rounded-full bg-white transition-transform ${checked ? 'translate-x-[22px]' : 'translate-x-0.5'}`} />
      </button>
    </label>
  )
}
