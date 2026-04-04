import { useCallback, useEffect, useState } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import { fetchProviders, switchProvider } from '../api/client'
import { useToast } from '../hooks/useToast'
import { useCassetteEngine } from '../hooks/useCassetteEngine'
import ModalBackdrop from './ModalBackdrop'

function ToggleSwitch({ label, description, value, onChange }) {
  return (
    <button
      onClick={() => onChange(!value)}
      className="w-full flex items-center justify-between p-3 rounded-xl border border-white/5 bg-surface-container-lowest hover:border-white/10 transition-all duration-200"
    >
      <div className="flex flex-col items-start">
        <span className="text-[10px] font-headline font-bold uppercase tracking-wider">{label}</span>
        {description && (
          <span className="text-[8px] font-headline text-on-surface-variant/40 uppercase tracking-wider mt-0.5">{description}</span>
        )}
      </div>
      <div className={`w-8 h-4 rounded-full flex items-center px-1 transition-colors duration-300 ${value ? 'bg-primary/20' : 'bg-white/5'}`}>
        <motion.div
          animate={{ x: value ? 14 : 0 }}
          transition={{ type: 'spring', stiffness: 500, damping: 30 }}
          className={`w-2.5 h-2.5 rounded-full ${value ? 'bg-primary shadow-[0_0_5px_#00ffff]' : 'bg-white/20'}`}
        />
      </div>
    </button>
  )
}

function NumericInput({ label, value, onChange, min, max, step = 1 }) {
  return (
    <div className="flex items-center justify-between p-3 rounded-xl border border-white/5 bg-surface-container-lowest">
      <span className="text-[10px] font-headline font-bold uppercase tracking-wider">{label}</span>
      <input
        type="number"
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        min={min}
        max={max}
        step={step}
        className="w-20 bg-surface-container border border-white/5 rounded-lg px-2 py-1.5 text-sm font-body text-on-surface text-right focus:outline-none focus:border-primary/40 transition-all duration-200"
      />
    </div>
  )
}

export default function SettingsModal({ isOpen, onClose, onSaved }) {
  const toast = useToast()
  const { searchConfig, actions } = useCassetteEngine()
  const [localConfig, setLocalConfig] = useState(searchConfig)
  const [providers, setProviders] = useState(null)
  const [selectedProvider, setSelectedProvider] = useState('')
  const [selectedModel, setSelectedModel] = useState('')
  const [saving, setSaving] = useState(false)
  const [fetchError, setFetchError] = useState(false)

  useEffect(() => {
    if (!isOpen) return
    setLocalConfig(searchConfig)
    // Guard: don't re-fetch if we already have data
    if (providers) return

    setFetchError(false)

    let cancelled = false
    const timeout = setTimeout(() => {
      if (!cancelled && !providers) setFetchError(true)
    }, 10000)

    fetchProviders()
      .then((data) => {
        if (cancelled) return
        setProviders(data)
        setSelectedProvider(data.activeProvider)
        setSelectedModel(data.activeModel)
      })
      .catch(() => {
        if (cancelled) return
        setFetchError(true)
      })

    return () => {
      cancelled = true
      clearTimeout(timeout)
    }
  }, [isOpen, providers])

  const currentProviderInfo = providers?.providers.find((p) => p.name === selectedProvider)
  const availableModels = currentProviderInfo?.models || []
  const hasModels = availableModels.length > 0

  const handleProviderChange = useCallback(
    (name) => {
      setSelectedProvider(name)
      const info = providers?.providers.find((p) => p.name === name)
      setSelectedModel(info?.models[0] || '')
    },
    [providers],
  )

  const handleClose = useCallback(() => {
    setProviders(null)
    setFetchError(false)
    onClose()
  }, [onClose])

  const handleSave = useCallback(async () => {
    if (!selectedModel) {
      toast.error('Select a model first')
      return
    }
    setSaving(true)
    try {
      const result = await switchProvider(selectedProvider, selectedModel)
      actions.setSearchConfig(localConfig)
      toast.success(`Switched to ${result.provider} / ${result.model}`)
      onSaved?.()
    } catch {
      toast.error('Failed to switch provider')
    } finally {
      setSaving(false)
    }
  }, [selectedProvider, selectedModel, toast, onSaved])

  return (
    <AnimatePresence>
      {isOpen && (
        <ModalBackdrop onClose={handleClose}>
          <div className="p-6 border-b border-white/5">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="font-headline font-bold text-lg tracking-widest text-on-surface uppercase">
                  Engine Config
                </h2>
                <p className="font-headline text-[10px] text-secondary tracking-tighter opacity-80 uppercase mt-1">
                  PROVIDER_SELECT_V2
                </p>
              </div>
              <button
                onClick={handleClose}
                className="text-on-surface-variant hover:text-white transition-colors"
              >
                <span className="material-symbols-outlined">close</span>
              </button>
            </div>
          </div>

          <div className="p-6 space-y-5">
            {!providers && !fetchError ? (
              <div className="flex flex-col items-center justify-center py-8 gap-3">
                <div className="flex gap-1">
                  <div className="w-2 h-2 bg-primary rounded-full animate-bounce [animation-delay:-0.3s]" />
                  <div className="w-2 h-2 bg-primary rounded-full animate-bounce [animation-delay:-0.15s]" />
                  <div className="w-2 h-2 bg-primary rounded-full animate-bounce" />
                </div>
                <span className="text-[10px] font-headline text-on-surface-variant/50 uppercase tracking-widest">
                  Scanning local hardware for models...
                </span>
              </div>
            ) : fetchError ? (
              <div className="flex flex-col items-center justify-center py-8 gap-2">
                <span className="material-symbols-outlined text-error text-2xl">error</span>
                <span className="text-xs font-headline text-error/80 uppercase tracking-wider">
                  Failed to reach backend
                </span>
              </div>
            ) : (
              <>
                {/* Provider grid */}
                <div>
                  <label className="text-[10px] font-headline text-on-surface-variant/60 uppercase tracking-widest mb-2 block">
                    Provider
                  </label>
                  <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
                    {providers.providers.map((p) => (
                      <button
                        key={p.name}
                        onClick={() => handleProviderChange(p.name)}
                        className={`relative p-3 rounded-xl border text-left transition-all duration-200 ${
                          selectedProvider === p.name
                            ? 'border-primary/50 bg-primary/5 shadow-[0_0_15px_rgba(0,255,255,0.08)]'
                            : 'border-white/5 bg-surface-container hover:border-white/15'
                        } ${!p.hasKey ? 'opacity-40' : ''}`}
                        disabled={!p.hasKey}
                      >
                        <span className="text-xs font-headline font-bold uppercase tracking-wider block">
                          {p.name}
                        </span>
                        {!p.hasKey && (
                          <span className="text-[8px] font-headline text-error uppercase tracking-wider mt-0.5 block">
                            No API Key
                          </span>
                        )}
                        {p.hasKey && selectedProvider === p.name && (
                          <div className="absolute top-2 right-2 w-1.5 h-1.5 rounded-full bg-primary shadow-[0_0_5px_#00FFFF]" />
                        )}
                      </button>
                    ))}
                  </div>
                </div>

                {/* Model dropdown */}
                <div>
                  <label className="text-[10px] font-headline text-on-surface-variant/60 uppercase tracking-widest mb-2 block">
                    Model
                  </label>
                  {hasModels ? (
                    <div className="relative">
                      <select
                        value={selectedModel}
                        onChange={(e) => setSelectedModel(e.target.value)}
                        className="w-full appearance-none bg-surface-container-lowest border border-white/5 rounded-xl px-4 py-3 pr-10 text-sm font-body text-on-surface focus:outline-none focus:border-primary/40 focus:shadow-[0_0_10px_rgba(0,255,255,0.1)] transition-all duration-200 cursor-pointer"
                      >
                        {availableModels.map((m) => (
                          <option key={m} value={m} className="bg-charcoal text-on-surface">
                            {m}
                          </option>
                        ))}
                      </select>
                      <span className="material-symbols-outlined absolute right-3 top-1/2 -translate-y-1/2 text-on-surface-variant/40 pointer-events-none text-lg">
                        expand_more
                      </span>
                    </div>
                  ) : (
                    <div className="w-full bg-surface-container-lowest border border-error/20 rounded-xl px-4 py-3 flex items-center gap-2">
                      <span className="material-symbols-outlined text-error/60 text-sm">warning</span>
                      <span className="text-xs font-body text-error/70">
                        {selectedProvider === 'ollama'
                          ? 'No models found. Ensure Ollama is running.'
                          : 'No models configured for this provider.'}
                      </span>
                    </div>
                  )}
                </div>
                {/* Search Architecture */}
                <div className="pt-3 border-t border-white/5">
                  <label className="text-[10px] font-headline text-on-surface-variant/60 uppercase tracking-widest mb-3 block">
                    Search Architecture
                  </label>
                  <div className="space-y-2">
                    <ToggleSwitch
                      label="Hypothetical Embeddings (HyDE)"
                      description="LLM generates a hypothetical answer for better retrieval"
                      value={localConfig.useHyde}
                      onChange={(v) => setLocalConfig((c) => ({ ...c, useHyde: v }))}
                    />
                    <ToggleSwitch
                      label="Neural Re-Ranking"
                      description="Cross-Encoder re-ranks results for precision"
                      value={localConfig.useReranker}
                      onChange={(v) => setLocalConfig((c) => ({ ...c, useReranker: v }))}
                    />
                    <NumericInput
                      label="Default Top-K"
                      value={localConfig.topK}
                      onChange={(v) => setLocalConfig((c) => ({ ...c, topK: Math.max(1, Math.min(50, v)) }))}
                      min={1}
                      max={50}
                    />
                    <NumericInput
                      label="Context Limit (Max Tokens)"
                      value={localConfig.maxTokens}
                      onChange={(v) => setLocalConfig((c) => ({ ...c, maxTokens: Math.max(1024, Math.min(32768, v)) }))}
                      min={1024}
                      max={32768}
                      step={1024}
                    />
                    <NumericInput
                      label="Temperature"
                      value={localConfig.temperature}
                      onChange={(v) => setLocalConfig((c) => ({ ...c, temperature: Math.max(0, Math.min(2, v)) }))}
                      min={0}
                      max={2}
                      step={0.1}
                    />
                  </div>
                </div>
              </>
            )}
          </div>

          <div className="p-6 border-t border-white/5 flex justify-end gap-3">
            <button
              onClick={handleClose}
              className="px-5 py-2 rounded-full text-[10px] font-headline font-bold uppercase tracking-widest text-on-surface-variant hover:text-white transition-colors"
            >
              Cancel
            </button>
            <button
              onClick={handleSave}
              disabled={saving || !providers || !selectedModel}
              className={`px-6 py-2 rounded-full text-[10px] font-headline font-bold uppercase tracking-widest transition-all duration-300 ${
                saving || !providers || !selectedModel
                  ? 'bg-surface-container-high text-on-surface-variant/40'
                  : 'bg-gradient-to-r from-primary to-primary-dim text-on-primary shadow-[0_0_20px_rgba(0,255,255,0.3)] hover:scale-105 hover:shadow-[0_0_30px_rgba(0,255,255,0.5)] active:scale-95'
              }`}
            >
              {saving ? 'Saving...' : 'Save'}
            </button>
          </div>
        </ModalBackdrop>
      )}
    </AnimatePresence>
  )
}
