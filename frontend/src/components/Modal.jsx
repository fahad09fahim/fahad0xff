import { X } from 'lucide-react'

export default function Modal({ open, onClose, title, children, wide = false, footer = null }) {
  if (!open) return null
  return (
    <div className="fixed inset-0 z-[90] flex items-center justify-center p-4" role="dialog" aria-modal="true">
      <div className="absolute inset-0 bg-black/70 backdrop-blur-sm" onClick={onClose} />
      <div
        className={`relative w-full ${wide ? 'max-w-5xl' : 'max-w-2xl'} card max-h-[85vh] flex flex-col`}
      >
        <div className="flex items-center justify-between px-5 py-3.5 border-b border-base-700">
          <h3 className="font-semibold text-slate-100 truncate">{title}</h3>
          <button
            onClick={onClose}
            className="text-slate-400 hover:text-slate-100 rounded-md p-1 hover:bg-base-700"
            aria-label="Close"
          >
            <X className="w-5 h-5" />
          </button>
        </div>
        <div className="p-5 overflow-y-auto">{children}</div>
        {footer && <div className="px-5 py-3 border-t border-base-700">{footer}</div>}
      </div>
    </div>
  )
}
