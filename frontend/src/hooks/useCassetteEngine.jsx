import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react'
import { fetchStatus, fetchTapes, toggleTape, askQuestion, fetchTapeStatus, deleteTape as deleteTapeApi, reingestTape as reingestTapeApi } from '../api/client'
import { useToast } from './useToast'

/**
 * CassetteEngine — centralised state for the entire UI.
 *
 * Exposes:
 *   status      — SystemStatus | null
 *   tapes       — TapeModule[]
 *   chat        — ChatMessage[]
 *   isInferring — boolean  (AI is generating)
 *   togglingIds — Set<string> (tape IDs currently mid-toggle)
 *   actions     — { toggleModule, sendMessage, refreshStatus, refreshTapes }
 */

const EngineContext = createContext(null)

// ─── Helpers ───

function timestamp() {
  const now = new Date()
  return `${now.getHours()}:${String(now.getMinutes()).padStart(2, '0')}:${String(now.getSeconds()).padStart(2, '0')}`
}

function uid() {
  return `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
}

const MAX_CHAT_MESSAGES = 200

// ─── Provider ───

const DEFAULT_SEARCH_CONFIG = {
  omniMode: false,
  topK: 5,
  useHyde: false,
  useReranker: true,
  maxTokens: 8192,
  temperature: 0.1,
}

export function CassetteEngineProvider({ children }) {
  const toast = useToast()
  const bootedRef = useRef(false)

  // ── Search config ──
  const [searchConfig, setSearchConfig] = useState(DEFAULT_SEARCH_CONFIG)

  // ── Status ──
  const [status, setStatus] = useState(null)

  const refreshStatus = useCallback(async () => {
    try {
      const data = await fetchStatus()
      setStatus(data)
    } catch {
      setStatus({ status: 'Offline', hardware: '—', isOnline: false })
    }
  }, [])

  // ── Tapes ──
  const [tapes, setTapes] = useState([])
  const [togglingIds, setTogglingIds] = useState(new Set())

  const refreshTapes = useCallback(async (silent = false) => {
    try {
      const data = await fetchTapes()
      setTapes(data)
    } catch {
      if (!silent && bootedRef.current) toast.error('Failed to load memory modules')
    }
  }, [toast])

  const toggleModule = useCallback(
    async (tapeId) => {
      // Guard: already toggling this tape
      if (togglingIds.has(tapeId)) return

      setTogglingIds((prev) => new Set(prev).add(tapeId))
      try {
        const result = await toggleTape(tapeId)
        // Pessimistic update — only apply after 200 OK
        setTapes((prev) =>
          prev.map((t) => (t.id === result.id ? { ...t, isLoaded: result.isLoaded } : t)),
        )
        toast.success(
          result.isLoaded ? `${tapeId} loaded` : `${tapeId} ejected`,
        )
      } catch {
        toast.error(`Failed to toggle ${tapeId}`)
      } finally {
        setTogglingIds((prev) => {
          const next = new Set(prev)
          next.delete(tapeId)
          return next
        })
      }
    },
    [togglingIds, toast],
  )

  const deleteTape = useCallback(
    async (tapeId) => {
      // Optimistic: remove from UI immediately
      setTapes((prev) => prev.filter((t) => t.id !== tapeId))
      try {
        await deleteTapeApi(tapeId)
        toast.success(`${tapeId} deleted`)
      } catch {
        toast.error(`Failed to delete ${tapeId}`)
        // Rollback: re-fetch the real state
        refreshTapes(true)
      }
    },
    [toast, refreshTapes],
  )

  const reingestTape = useCallback(
    async (tapeId, files) => {
      try {
        await reingestTapeApi(tapeId, files)
        toast.success(`Re-ingesting "${tapeId}" in background`)
        startIngestionPolling(tapeId)
      } catch {
        toast.error(`Failed to re-ingest ${tapeId}`)
      }
    },
    [toast],
  )

  // ── Ingestion polling ──
  const [ingestingTapes, setIngestingTapes] = useState([])

  const startIngestionPolling = useCallback((tapeName) => {
    setIngestingTapes((prev) => (prev.includes(tapeName) ? prev : [...prev, tapeName]))
  }, [])

  // Track completed tapes so we can refresh after the effect re-runs
  const completedRef = useRef([])
  const pollIntervalRef = useRef(2000)

  useEffect(() => {
    // If tapes just completed (removed from ingestingTapes), refresh the sidebar
    if (completedRef.current.length > 0) {
      completedRef.current = []
      pollIntervalRef.current = 2000 // reset backoff
      refreshTapes(true)
    }

    if (ingestingTapes.length === 0) return

    let cancelled = false

    const poll = async () => {
      for (const tapeName of ingestingTapes) {
        try {
          const result = await fetchTapeStatus(tapeName)
          if (result.status === 'ready') {
            completedRef.current.push(tapeName)
            setIngestingTapes((prev) => prev.filter((t) => t !== tapeName))
            toast.success(`Tape "${tapeName}" is ready`)
            return
          } else if (result.status === 'failed') {
            setIngestingTapes((prev) => prev.filter((t) => t !== tapeName))
            toast.error(`Tape "${tapeName}" failed: ${result.error || 'Unknown error'}`)
            return
          }
        } catch {
          // Status endpoint not available yet — keep polling
        }
      }
      // Exponential backoff: 2s -> 3s -> 4.5s -> ... -> max 15s
      pollIntervalRef.current = Math.min(pollIntervalRef.current * 1.5, 15000)
      if (!cancelled) scheduleNext()
    }

    const scheduleNext = () => {
      timeoutId = setTimeout(poll, pollIntervalRef.current)
    }

    let timeoutId = setTimeout(poll, pollIntervalRef.current)
    return () => { cancelled = true; clearTimeout(timeoutId) }
  }, [ingestingTapes, toast, refreshTapes])

  // ── Chat ──
  const [chat, setChat] = useState([
    {
      id: 'welcome',
      role: 'assistant',
      content:
        "Welcome back to the Studio. All neural buffers have been purged. I'm ready to synthesize new audio modules or process your existing archive. What's the directive for today?",
      timestamp: '14:20:01',
      sourceTapes: [],
    },
  ])
  const [isInferring, setIsInferring] = useState(false)
  const chatTruncated = chat.length >= MAX_CHAT_MESSAGES

  // Abort controller ref so we can cancel in-flight inference
  const abortRef = useRef(null)

  const sendMessage = useCallback(
    async (text) => {
      if (!text.trim() || isInferring) return

      const userMsg = {
        id: uid(),
        role: 'user',
        content: text,
        timestamp: timestamp(),
      }
      setChat((prev) => [...prev.slice(-MAX_CHAT_MESSAGES + 1), userMsg])
      setIsInferring(true)

      abortRef.current = new AbortController()

      try {
        // Build minimal history for context-aware rewriting (last 6 turns)
        const historySlice = [...chat, userMsg].slice(-6).map(({ role, content }) => ({
          role,
          content,
        }))

        const loadedTapeIds = tapes.filter((t) => t.isLoaded).map((t) => t.id)

        const response = await askQuestion({
          query: text,
          tapeIds: loadedTapeIds,
          chatHistory: historySlice,
          ...searchConfig,
        })

        const aiMsg = {
          id: uid(),
          role: 'assistant',
          content: response.answer,
          timestamp: response.timestamp,
          sourceTapes: response.sourceTapes,
        }
        setChat((prev) => [...prev.slice(-MAX_CHAT_MESSAGES + 1), aiMsg])
      } catch (err) {
        if (err?.name !== 'CanceledError') {
          toast.error('Inference failed — check model status')
          // Append a visible error message in the chat stream
          setChat((prev) => [
            ...prev,
            {
              id: uid(),
              role: 'assistant',
              content: '⚠ Signal lost. The inference engine did not respond. Please retry.',
              timestamp: timestamp(),
              sourceTapes: [],
            },
          ])
        }
      } finally {
        setIsInferring(false)
        abortRef.current = null
      }
    },
    [chat, tapes, isInferring, toast, searchConfig],
  )

  // ── Boot sequence — fetch status + tapes silently on mount ──
  useEffect(() => {
    async function boot() {
      await refreshStatus()
      await refreshTapes(true)
      // Delay marking as booted so onboarding modal has time to render
      setTimeout(() => { bootedRef.current = true }, 2000)
    }
    boot()
  }, [refreshStatus, refreshTapes])

  // ── Context value ──
  const value = {
    status,
    tapes,
    chat,
    chatTruncated,
    isInferring,
    togglingIds,
    ingestingTapes,
    searchConfig,
    actions: { toggleModule, deleteTape, reingestTape, sendMessage, refreshStatus, refreshTapes, startIngestionPolling, setSearchConfig },
  }

  return <EngineContext.Provider value={value}>{children}</EngineContext.Provider>
}

export function useCassetteEngine() {
  const ctx = useContext(EngineContext)
  if (!ctx) throw new Error('useCassetteEngine must be used within <CassetteEngineProvider>')
  return ctx
}
