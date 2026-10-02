import { NavLink } from 'react-router-dom'
import {
  LayoutDashboard,
  Globe,
  Database,
  Radar,
  GitCompareArrows,
  ClipboardCheck,
  Settings,
  ShieldCheck,
  Crosshair,
} from 'lucide-react'

const NAV = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard, end: true },
  { to: '/platform', label: 'Platforms', icon: Globe },
  { to: '/programs', label: 'Programs', icon: Database },
  { to: '/discovery', label: 'Discovery', icon: Radar },
  { to: '/recon', label: 'Recon', icon: Crosshair },
  { to: '/changes', label: 'New & Changes', icon: GitCompareArrows },
  { to: '/review', label: 'Review Queue', icon: ClipboardCheck },
  { to: '/settings', label: 'Settings', icon: Settings },
]

export default function Sidebar() {
  return (
    <aside className="w-60 shrink-0 border-r border-base-700 bg-base-900/70 flex flex-col">
      <div className="px-5 py-5 border-b border-base-700">
        <div className="flex items-center gap-2">
          <ShieldCheck className="w-7 h-7 text-accent-cyan" />
          <div>
            <h1 className="text-lg font-bold text-slate-100 leading-none">Fahad0xFinder</h1>
            <p className="text-[11px] text-slate-500 mt-0.5">Bounty Discovery Monitor</p>
          </div>
        </div>
      </div>
      <nav className="flex-1 py-4 px-3 space-y-1">
        {NAV.map(({ to, label, icon: Icon, end }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            className={({ isActive }) =>
              `flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                isActive
                  ? 'bg-accent-cyan/10 text-accent-cyan border border-accent-cyan/20'
                  : 'text-slate-400 hover:text-slate-200 hover:bg-base-800 border border-transparent'
              }`
            }
          >
            <Icon className="w-4.5 h-4.5 w-5 h-5" />
            {label}
          </NavLink>
        ))}
      </nav>
      <div className="px-5 py-4 border-t border-base-700 text-[11px] text-slate-600">
        Local-first · Responsible discovery
      </div>
    </aside>
  )
}
