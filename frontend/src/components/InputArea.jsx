import { useState } from 'react'
import { useCassetteEngine } from '../hooks/useCassetteEngine'

export default function InputArea({ disabled = false }) {
  const { isInferring, actions } = useCassetteEngine()
  const [inputValue, setInputValue] = useState('')

  const isLocked = isInferring || disabled

  const handleSend = () => {
    if (inputValue.trim() && !isLocked) {
      actions.sendMessage(inputValue)
      setInputValue('')
    }
  }

  return (
    <div className="absolute bottom-0 left-0 right-0 p-4 md:p-8 bg-gradient-to-t from-onyx via-onyx/95 to-transparent z-20">
      <div className="max-w-4xl mx-auto flex items-center gap-2 md:gap-4 bg-surface-container-lowest p-1.5 md:p-2 rounded-full border border-white/5 shadow-[0_-10px_40px_rgba(0,0,0,0.4)] focus-within:shadow-[0_0_20px_rgba(0,255,255,0.3)] focus-within:ring-1 focus-within:ring-primary/50 transition-all duration-300 ease-in-out">
        <button className="w-10 h-10 md:w-12 md:h-12 flex items-center justify-center text-on-surface-variant hover:text-primary transition-all duration-300 ease-in-out">
          <span className="material-symbols-outlined">attach_file</span>
        </button>
        <input
          className="flex-1 bg-transparent border-none focus:ring-0 focus:outline-none text-sm font-body placeholder-on-surface-variant/40 transition-all duration-300"
          onChange={(e) => setInputValue(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && handleSend()}
          placeholder={disabled ? 'Configure a provider to begin...' : isInferring ? 'Synthesizing response...' : 'Issue a system command...'}
          disabled={isLocked}
          type="text"
          value={inputValue}
        />
        <button
          className={`px-4 py-2 md:px-6 md:py-2 rounded-full font-headline font-bold text-[10px] md:text-xs uppercase tracking-widest transition-all duration-300 ease-in-out cursor-pointer ${
            isLocked
              ? 'bg-surface-container-high text-on-surface-variant/40'
              : 'bg-gradient-to-r from-primary to-primary-dim text-on-primary shadow-[0_0_20px_rgba(0,255,255,0.3)] hover:scale-105 hover:shadow-[0_0_30px_rgba(0,255,255,0.5)] active:scale-95'
          }`}
          onClick={handleSend}
          disabled={isLocked}
        >
          {isInferring ? 'Wait' : 'Send'}
        </button>
      </div>
      <div className="mt-4 flex justify-center gap-4 md:gap-8 overflow-hidden">
        <div className="flex items-center gap-2">
          <div className="w-1.5 h-1.5 rounded-full bg-primary shadow-[0_0_5px_#00FFFF]" />
          <span className="text-[9px] font-headline text-on-surface-variant/60 uppercase tracking-widest whitespace-nowrap">
            Buffer_Clean
          </span>
        </div>
        <div className="flex items-center gap-2">
          <div className="w-1.5 h-1.5 rounded-full bg-secondary shadow-[0_0_5px_#FF00FF]" />
          <span className="text-[9px] font-headline text-on-surface-variant/60 uppercase tracking-widest whitespace-nowrap">
            Neural_Ready
          </span>
        </div>
      </div>
    </div>
  )
}
