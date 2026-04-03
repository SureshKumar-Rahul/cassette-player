import { useCallback, useEffect, useState } from 'react'
import { AnimatePresence } from 'framer-motion'
import { fetchProviders, switchProvider } from '../api/client'
import { useToast } from '../hooks/useToast'
import ModalBackdrop from './ModalBackdrop'

export default function SettingsModal({ isOpen, onClose, onSaved }) {
  const toast = useToast()
  const [providers, setProviders] = useState(null)
  const [selectedProvider, setSelectedProvider] = useState('')
  const [selectedModel, setSelectedModel] = useState('')
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    if (!isOpen) return
    fetchProviders()
      .then((data) => {
        setProviders(data)
        setSelectedProvider(data.activeProvider)
        setSelectedModel(data.activeModel)
      })
      .catch(() => toast.error('Failed to load providers'))
  }, [isOpen, toast])

  const currentProviderInfo = providers?.providers.find((p) => p.name === selectedProvider)

  const handleProviderChange = useCallback(
    (name) => {
      setSelectedProvider(name)
      const info = providers?.providers.find((p) => p.name === name)
      setSelectedModel(info?.models[0] || '')
    },
    [providers],
  )

  const handleSave = useCallback(async () => {
    setSaving(true)
    try {
      const result = await switchProvider(selectedProvider, selectedModel || undefined)
      toast.success(`Switched to ${result.provider} / ${result.model}`)
      onSaved?.()
      onClose()
    } catch {
      toast.error('Failed to switch provider')
    } finally {
      setSaving(false)
    }
  }, [selectedProvider, selectedModel, toast, onSaved, onClose])

  return (
    <AnimatePresence>
      {isOpen && (
        <ModalBackdrop onClose={onClose}>
          <div className="p-6 border-b border-white/5">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="font-headline font-bold text-lg tracking-widest text-on-surface uppercase">
                  Engine Config
                </h2>
                <p className="font-headline text-[10px] text-secondary tracking-tighter opacity-80 uppercase mt-1">
                  PROVIDER_SELECT_V1
                </p>
              </div>
              <button
                onClick={onClose}
                className="text-on-surface-variant hover:text-white transition-colors"
              >
                <span className="material-symbols-outlined">close</span>
              </button>
            </div>
          </div>

          <div className="p-6 space-y-5">
            {!providers ? (
              <div className="flex items-center justify-center py-8 gap-3">
                <div className="w-2 h-2 bg-primary rounded-full animate-bounce [animation-delay:-0.3s]" />
                <div className="w-2 h-2 bg-primary rounded-full animate-bounce [animation-delay:-0.15s]" />
                <div className="w-2 h-2 bg-primary rounded-full animate-bounce" />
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

                {/* Model input */}
                <div>
                  <label className="text-[10px] font-headline text-on-surface-variant/60 uppercase tracking-widest mb-2 block">
                    Model
                  </label>
                  <input
                    type="text"
                    value={selectedModel}
                    onChange={(e) => setSelectedModel(e.target.value)}
                    placeholder={currentProviderInfo?.models[0] || 'model name'}
                    className="w-full bg-surface-container-lowest border border-white/5 rounded-xl px-4 py-3 text-sm font-body text-on-surface placeholder-on-surface-variant/30 focus:outline-none focus:border-primary/40 focus:shadow-[0_0_10px_rgba(0,255,255,0.1)] transition-all duration-200"
                  />
                  {currentProviderInfo?.models.length > 0 && (
                    <p className="text-[9px] font-headline text-on-surface-variant/40 mt-1.5 tracking-wider">
                      DEFAULT: {currentProviderInfo.models[0]}
                    </p>
                  )}
                </div>
              </>
            )}
          </div>

          <div className="p-6 border-t border-white/5 flex justify-end gap-3">
            <button
              onClick={onClose}
              className="px-5 py-2 rounded-full text-[10px] font-headline font-bold uppercase tracking-widest text-on-surface-variant hover:text-white transition-colors"
            >
              Cancel
            </button>
            <button
              onClick={handleSave}
              disabled={saving || !providers}
              className={`px-6 py-2 rounded-full text-[10px] font-headline font-bold uppercase tracking-widest transition-all duration-300 ${
                saving || !providers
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
