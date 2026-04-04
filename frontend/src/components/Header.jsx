import { useCassetteEngine } from '../hooks/useCassetteEngine'

export default function Header({ onMenuToggle, onSettingsOpen }) {
  const { status } = useCassetteEngine()

  const isOnline = status?.isOnline ?? false
  const statusLabel = isOnline && status?.model
    ? `${status.provider}/${status.model}`
    : isOnline ? 'No model configured' : 'Offline'

  return (
    <header className="flex justify-between items-center w-full px-4 md:px-8 py-4 bg-onyx z-10 border-b border-white/5">
      <div className="flex items-center gap-3 md:gap-4">
        <button
          onClick={onMenuToggle}
          className="lg:hidden w-10 h-10 flex items-center justify-center rounded-lg hover:bg-white/5 transition-colors"
        >
          <span className="material-symbols-outlined">menu</span>
        </button>
        <h1 className="text-lg md:text-xl font-headline font-bold tracking-tighter text-primary uppercase">
          Cassette AI
        </h1>
        <div className="hidden md:block h-4 w-px bg-white/10" />
        <div className="hidden sm:flex items-center gap-2">
          <span className="text-[10px] md:text-[11px] font-headline tracking-widest text-on-surface-variant/80 uppercase">
            {statusLabel}
          </span>
          <div
            className={`w-2 h-2 rounded-full transition-colors duration-500 ${
              isOnline
                ? 'bg-green-500 animate-pulse shadow-[0_0_5px_#22c55e]'
                : 'bg-gray-500'
            }`}
          />
          {isOnline && status?.hardware && (
            <span className="text-[9px] font-headline tracking-wider text-on-surface-variant/40 uppercase hidden lg:inline">
              {status.hardware}
            </span>
          )}
        </div>
      </div>
      <div className="flex items-center gap-4 md:gap-6">
        <button className="hover:text-primary transition-all duration-300 ease-in-out transform hover:scale-110">
          <span className="material-symbols-outlined text-[20px]">help</span>
        </button>
        <button
          onClick={onSettingsOpen}
          className="hover:text-primary transition-all duration-300 ease-in-out transform hover:scale-110"
        >
          <span className="material-symbols-outlined text-[20px]">settings</span>
        </button>
      </div>
    </header>
  )
}
