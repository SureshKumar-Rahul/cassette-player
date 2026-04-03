import { createContext, useCallback, useContext, useState } from 'react'
import { AnimatePresence, motion } from 'framer-motion'

/**
 * Lightweight toast notification system.
 * Renders a fixed stack of toasts in the bottom-right corner.
 *
 * Usage:
 *   const toast = useToast()
 *   toast.error('Network request failed')
 *   toast.success('Tape loaded')
 */

const ToastContext = createContext(null)

let toastId = 0

const VARIANT_STYLES = {
  error:   'border-red-500/40 bg-red-950/80 text-red-200',
  success: 'border-primary/40 bg-primary/10 text-primary',
  info:    'border-on-surface-variant/30 bg-surface-container-high text-on-surface',
}

const DURATION_MS = 4000

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([])

  const dismiss = useCallback((id) => {
    setToasts((prev) => prev.filter((t) => t.id !== id))
  }, [])

  const push = useCallback((message, variant = 'info') => {
    const id = ++toastId
    setToasts((prev) => [...prev, { id, message, variant }])
    setTimeout(() => dismiss(id), DURATION_MS)
    return id
  }, [dismiss])

  const api = {
    error:   (msg) => push(msg, 'error'),
    success: (msg) => push(msg, 'success'),
    info:    (msg) => push(msg, 'info'),
    dismiss,
  }

  return (
    <ToastContext.Provider value={api}>
      {children}

      {/* Toast stack — fixed bottom-right, above noise overlay */}
      <div className="fixed bottom-6 right-6 z-[10000] flex flex-col gap-2 pointer-events-none max-w-sm">
        <AnimatePresence mode="popLayout">
          {toasts.map((t) => (
            <motion.div
              key={t.id}
              layout
              initial={{ opacity: 0, y: 20, scale: 0.95 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, x: 60, scale: 0.9 }}
              transition={{ duration: 0.25 }}
              className={`pointer-events-auto px-4 py-3 rounded-xl border backdrop-blur-md text-xs font-body leading-relaxed shadow-lg cursor-pointer ${VARIANT_STYLES[t.variant]}`}
              onClick={() => dismiss(t.id)}
            >
              {t.message}
            </motion.div>
          ))}
        </AnimatePresence>
      </div>
    </ToastContext.Provider>
  )
}

export function useToast() {
  const ctx = useContext(ToastContext)
  if (!ctx) throw new Error('useToast must be used within <ToastProvider>')
  return ctx
}
