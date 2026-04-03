import { motion } from 'framer-motion'

function ScoreBar({ label, value }) {
  const pct = Math.round((value ?? 0) * 100)
  const color =
    pct >= 80
      ? 'bg-green-500 shadow-[0_0_8px_#22c55e]'
      : pct >= 50
        ? 'bg-yellow-500 shadow-[0_0_8px_#eab308]'
        : 'bg-red-500 shadow-[0_0_8px_#ef4444]'

  return (
    <div className="flex items-center gap-3">
      <span className="text-[9px] font-headline text-on-surface-variant/60 uppercase tracking-widest w-24 shrink-0">
        {label}
      </span>
      <div className="flex-1 h-2 bg-white/5 rounded-full overflow-hidden">
        <motion.div
          initial={{ width: 0 }}
          animate={{ width: `${pct}%` }}
          transition={{ duration: 0.8, ease: 'easeOut' }}
          className={`h-full rounded-full ${color}`}
        />
      </div>
      <span className="text-[10px] font-headline font-bold text-on-surface w-8 text-right">
        {value != null ? pct : '—'}
      </span>
    </div>
  )
}

export default function DiagnosticsCard({ evaluation, isRunning }) {
  if (isRunning) {
    return (
      <div className="mt-2 p-3 rounded-xl bg-surface-container-lowest border border-secondary/20 flex items-center gap-3">
        <div className="w-3 h-3 border-2 border-secondary/40 border-t-secondary rounded-full animate-spin" />
        <span className="text-[10px] font-headline text-secondary/70 uppercase tracking-widest">
          Running RAGAS Test Suite...
        </span>
      </div>
    )
  }

  if (!evaluation || evaluation.status === 'failed') {
    if (evaluation?.error) {
      return (
        <div className="mt-2 p-3 rounded-xl bg-error/5 border border-error/20">
          <span className="text-[9px] font-headline text-error/70 uppercase tracking-wider">
            Evaluation failed: {evaluation.error}
          </span>
        </div>
      )
    }
    return null
  }

  if (evaluation.status !== 'complete') return null

  return (
    <motion.div
      initial={{ opacity: 0, height: 0 }}
      animate={{ opacity: 1, height: 'auto' }}
      className="mt-2 p-3 rounded-xl bg-surface-container-lowest border border-white/5 space-y-2"
    >
      <span className="text-[8px] font-headline text-secondary/50 uppercase tracking-widest block">
        RAGAS_DIAGNOSTICS
      </span>
      <ScoreBar label="Faithful" value={evaluation.faithfulness} />
      <ScoreBar label="Relevancy" value={evaluation.answerRelevancy} />
      <ScoreBar label="Precision" value={evaluation.contextPrecision} />
    </motion.div>
  )
}
