import { useCallback, useEffect, useRef, useState } from 'react'
import { motion } from 'framer-motion'
import { triggerEvaluation, fetchEvaluation } from '../api/client'
import { useToast } from '../hooks/useToast'
import { useCassetteEngine } from '../hooks/useCassetteEngine'
import DiagnosticsCard from './DiagnosticsCard'

const ACCEPTED = '.txt,.pdf,.md'

export default function MemoryCard({ id, title, subtext, isLoaded, isToggling, onToggle }) {
  const toast = useToast()
  const { actions } = useCassetteEngine()
  const disabled = isToggling
  const reingestInputRef = useRef(null)

  const [evaluation, setEvaluation] = useState(null)
  const [evalRunning, setEvalRunning] = useState(false)
  const [confirmDelete, setConfirmDelete] = useState(false)

  // Fetch existing evaluation on mount if loaded
  useEffect(() => {
    if (!isLoaded) return
    fetchEvaluation(id)
      .then(setEvaluation)
      .catch(() => {})
  }, [id, isLoaded])

  // Poll while evaluation is running
  useEffect(() => {
    if (!evalRunning) return
    const interval = setInterval(async () => {
      try {
        const result = await fetchEvaluation(id)
        setEvaluation(result)
        if (result.status === 'complete') {
          setEvalRunning(false)
          toast.success(`Diagnostics complete for ${id}`)
        } else if (result.status === 'failed') {
          setEvalRunning(false)
          toast.error(`Diagnostics failed for ${id}`)
        }
      } catch {}
    }, 3000)
    return () => clearInterval(interval)
  }, [evalRunning, id, toast])

  const handleEvaluate = useCallback(
    async (e) => {
      e.stopPropagation()
      setEvalRunning(true)
      setEvaluation(null)
      try {
        await triggerEvaluation(id)
      } catch {
        toast.error('Failed to start evaluation')
        setEvalRunning(false)
      }
    },
    [id, toast],
  )

  const handleDelete = useCallback(
    async (e) => {
      e.stopPropagation()
      if (!confirmDelete) {
        setConfirmDelete(true)
        setTimeout(() => setConfirmDelete(false), 3000)
        return
      }
      setConfirmDelete(false)
      await actions.deleteTape(id)
    },
    [id, confirmDelete, actions],
  )

  const handleReingest = useCallback(
    async (e) => {
      e.stopPropagation()
      const files = Array.from(e.target.files || [])
      e.target.value = ''
      if (files.length === 0) return
      await actions.reingestTape(id, files)
    },
    [id, actions],
  )

  return (
    <motion.div
      whileTap={disabled ? {} : { scale: 0.98 }}
      className={`relative group transition-all duration-300 ease-in-out ${
        disabled ? 'cursor-wait' : ''
      } ${isLoaded ? 'opacity-100' : 'opacity-40 hover:opacity-60'}`}
    >
      {/* Active indicator — Neon Magenta vertical bar */}
      {isLoaded && (
        <motion.div
          layoutId={`indicator-${id}`}
          className="absolute -left-4 top-0 bottom-0 w-1 rounded-full bg-secondary shadow-[0_0_10px_#FF00FF]"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ duration: 0.3 }}
        />
      )}

      <div
        onClick={() => !disabled && onToggle(id)}
        className={`p-4 rounded-2xl transition-all duration-300 ease-in-out flex flex-col gap-3 border cursor-pointer ${
          isLoaded
            ? 'bg-surface-container-high border-primary/40 shadow-[0_0_15px_rgba(0,255,255,0.15)]'
            : 'bg-surface-container-low border-transparent hover:border-white/10'
        }`}
      >
        {/* Header row: title + toggle */}
        <div className="flex justify-between items-start">
          <div className="flex flex-col">
            <span
              className={`font-headline font-bold text-[12px] tracking-wider uppercase transition-colors duration-300 ${
                isLoaded ? 'text-primary' : 'text-on-surface'
              }`}
            >
              {title}
            </span>
            <span
              className={`text-[10px] transition-colors duration-300 ${
                isLoaded ? 'text-on-surface-variant/60' : 'text-on-surface-variant/40'
              }`}
            >
              {subtext}
            </span>
          </div>

          {/* Toggle switch / loading spinner */}
          {isToggling ? (
            <div className="w-8 h-4 flex items-center justify-center">
              <div className="w-3 h-3 border-2 border-primary/40 border-t-primary rounded-full animate-spin" />
            </div>
          ) : (
            <div
              className={`w-8 h-4 rounded-full flex items-center px-1 transition-colors duration-300 ease-in-out ${
                isLoaded ? 'bg-primary/20' : 'bg-white/5'
              }`}
            >
              <motion.div
                animate={{ x: isLoaded ? 14 : 0 }}
                transition={{ type: 'spring', stiffness: 500, damping: 30 }}
                className={`w-2.5 h-2.5 rounded-full shadow-[0_0_5px_#00ffff] ${
                  isLoaded ? 'bg-primary' : 'bg-white/20'
                }`}
              />
            </div>
          )}
        </div>

        {/* Cassette reels */}
        <div
          className={`flex justify-between px-2 transition-opacity duration-300 ease-in-out ${
            isLoaded ? 'opacity-100' : 'opacity-20'
          }`}
        >
          <div
            className={`cassette-reel w-8 h-8 rounded-full flex items-center justify-center ${
              isToggling ? 'animate-spin' : ''
            }`}
          >
            <div className="w-1 h-1 bg-white/10 rounded-full" />
          </div>
          <div
            className={`cassette-reel w-8 h-8 rounded-full flex items-center justify-center ${
              isToggling ? 'animate-spin' : ''
            }`}
          >
            <div className="w-1 h-1 bg-white/10 rounded-full" />
          </div>
        </div>

        {/* Tape label strip */}
        <div
          className={`h-1 w-full rounded-full overflow-hidden transition-all duration-300 ease-in-out ${
            isLoaded ? 'bg-secondary' : 'bg-transparent opacity-30'
          }`}
        />

        {/* Action buttons — only when loaded */}
        {isLoaded && (
          <div className="flex flex-col gap-1.5">
            {!evalRunning && (
              <button
                onClick={handleEvaluate}
                className="flex items-center justify-center gap-1.5 py-1.5 rounded-lg border border-dashed border-secondary/20 text-secondary/50 hover:border-secondary/40 hover:text-secondary/80 hover:bg-secondary/5 transition-all duration-200 text-[9px] font-headline uppercase tracking-widest"
              >
                <span className="material-symbols-outlined text-[14px]">science</span>
                Run Diagnostics
              </button>
            )}
            <div className="flex gap-1.5">
              <button
                onClick={(e) => { e.stopPropagation(); reingestInputRef.current?.click() }}
                className="flex-1 flex items-center justify-center gap-1 py-1.5 rounded-lg border border-dashed border-primary/20 text-primary/50 hover:border-primary/40 hover:text-primary/80 hover:bg-primary/5 transition-all duration-200 text-[9px] font-headline uppercase tracking-widest"
              >
                <span className="material-symbols-outlined text-[14px]">refresh</span>
                Re-ingest
              </button>
              <button
                onClick={handleDelete}
                className={`flex-1 flex items-center justify-center gap-1 py-1.5 rounded-lg border border-dashed transition-all duration-200 text-[9px] font-headline uppercase tracking-widest ${
                  confirmDelete
                    ? 'border-red-500/60 text-red-400 bg-red-500/10'
                    : 'border-red-500/20 text-red-500/50 hover:border-red-500/40 hover:text-red-400 hover:bg-red-500/5'
                }`}
              >
                <span className="material-symbols-outlined text-[14px]">delete</span>
                {confirmDelete ? 'Confirm?' : 'Delete'}
              </button>
            </div>
            <input
              ref={reingestInputRef}
              type="file"
              accept={ACCEPTED}
              multiple
              onChange={handleReingest}
              className="hidden"
            />
          </div>
        )}
      </div>

      {/* Diagnostics results */}
      <DiagnosticsCard evaluation={evaluation} isRunning={evalRunning} />
    </motion.div>
  )
}
