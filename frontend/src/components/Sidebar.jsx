import { motion } from 'framer-motion'
import { useCassetteEngine } from '../hooks/useCassetteEngine'
import MemoryCard from './MemoryCard'

export default function Sidebar({ isOpen, onClose, onCreateTape }) {
  const { tapes, togglingIds, ingestingTapes, searchConfig, actions } = useCassetteEngine()
  const omniActive = searchConfig.omniMode

  return (
    <>
      {/* Mobile overlay */}
      {isOpen && (
        <div
          className="fixed inset-0 bg-black/60 z-30 lg:hidden backdrop-blur-sm"
          onClick={onClose}
        />
      )}

      <aside
        className={`fixed lg:static inset-y-0 left-0 h-full w-[280px] bg-charcoal flex flex-col shadow-[4px_0_15px_rgba(0,0,0,0.5)] z-40 transition-transform duration-300 ease-in-out ${
          isOpen ? 'translate-x-0' : '-translate-x-full lg:translate-x-0'
        }`}
      >
        {/* Header */}
        <div className="px-6 py-8 flex flex-col gap-1">
          <div className="flex justify-between items-center">
            <h2 className="font-headline font-bold text-lg tracking-widest text-on-surface">
              Memory Modules
            </h2>
            <button
              onClick={onClose}
              className="lg:hidden text-on-surface-variant hover:text-white transition-colors"
            >
              <span className="material-symbols-outlined">close</span>
            </button>
          </div>
          <p className="font-headline text-[10px] text-secondary tracking-tighter opacity-80 uppercase">
            VINTAGE_HARDWARE_V1
          </p>
        </div>

        {/* Omni-Search toggle */}
        <div className="px-4 pb-2">
          <button
            onClick={() => actions.setSearchConfig((prev) => ({ ...prev, omniMode: !prev.omniMode }))}
            className={`w-full flex items-center justify-between p-3 rounded-xl border transition-all duration-300 ${
              omniActive
                ? 'border-primary/40 bg-primary/5 shadow-[0_0_20px_rgba(0,255,255,0.1)]'
                : 'border-white/5 bg-surface-container hover:border-white/15'
            }`}
          >
            <div className="flex items-center gap-2">
              <span className={`material-symbols-outlined text-[18px] transition-colors duration-300 ${omniActive ? 'text-primary' : 'text-on-surface-variant/50'}`}>
                travel_explore
              </span>
              <span className="text-[10px] font-headline font-bold uppercase tracking-widest">
                Omni-Search
              </span>
            </div>
            <div className={`w-8 h-4 rounded-full flex items-center px-1 transition-colors duration-300 ${omniActive ? 'bg-primary/20' : 'bg-white/5'}`}>
              <motion.div
                animate={{ x: omniActive ? 14 : 0 }}
                transition={{ type: 'spring', stiffness: 500, damping: 30 }}
                className={`w-2.5 h-2.5 rounded-full ${omniActive ? 'bg-primary shadow-[0_0_5px_#00ffff]' : 'bg-white/20'}`}
              />
            </div>
          </button>
          {omniActive && (
            <p className="text-[8px] font-headline text-primary/40 uppercase tracking-widest mt-1 px-1">
              Searching across all tapes
            </p>
          )}
        </div>

        {/* Card list */}
        <nav className={`flex-1 px-4 overflow-y-auto flex flex-col gap-4 py-2 custom-scrollbar transition-opacity duration-300 ${omniActive ? 'opacity-30 pointer-events-none' : ''}`}>
          {tapes.map((tape) => (
            <MemoryCard
              key={tape.id}
              id={tape.id}
              title={tape.name}
              subtext={tape.description}
              isLoaded={tape.isLoaded}
              isToggling={togglingIds.has(tape.id)}
              onToggle={actions.toggleModule}
            />
          ))}

          {/* Ingesting tape placeholders */}
          {ingestingTapes
            .filter((name) => !tapes.some((t) => t.id === name))
            .map((name) => (
              <div
                key={`ingesting-${name}`}
                className="p-4 rounded-2xl border border-secondary/20 bg-surface-container-low animate-pulse flex flex-col gap-3"
              >
                <div className="flex justify-between items-start">
                  <div className="flex flex-col">
                    <span className="font-headline font-bold text-[12px] tracking-wider uppercase text-secondary/70">
                      {name.replace(/-/g, ' ')}
                    </span>
                    <span className="text-[10px] text-on-surface-variant/40">
                      Ingesting...
                    </span>
                  </div>
                  <div className="w-4 h-4 border-2 border-secondary/30 border-t-secondary rounded-full animate-spin" />
                </div>
                <div className="flex justify-between px-2">
                  <div className="cassette-reel w-8 h-8 rounded-full flex items-center justify-center animate-spin">
                    <div className="w-1 h-1 bg-white/10 rounded-full" />
                  </div>
                  <div className="cassette-reel w-8 h-8 rounded-full flex items-center justify-center animate-spin">
                    <div className="w-1 h-1 bg-white/10 rounded-full" />
                  </div>
                </div>
                <div className="h-1 w-full rounded-full bg-secondary/30 overflow-hidden">
                  <div className="h-full w-1/3 bg-secondary rounded-full animate-[shimmer_1.5s_ease-in-out_infinite]" />
                </div>
              </div>
            ))}
        </nav>

        {/* Create tape button */}
        <div className="px-4 py-3">
          <button
            onClick={onCreateTape}
            className="w-full flex items-center justify-center gap-2 px-4 py-3 rounded-xl border border-dashed border-secondary/30 text-secondary/70 hover:border-secondary/60 hover:text-secondary hover:bg-secondary/5 hover:shadow-[0_0_20px_rgba(255,0,255,0.08)] transition-all duration-300 group"
          >
            <span className="material-symbols-outlined text-[18px] transition-transform duration-300 group-hover:rotate-90">
              add
            </span>
            <span className="text-[10px] font-headline font-bold uppercase tracking-widest">
              Create Tape
            </span>
          </button>
        </div>

        {/* User badge */}
        <div className="p-6 mt-auto">
          <div className="flex items-center gap-3 p-3 bg-surface-container rounded-xl transition-all duration-300 ease-in-out hover:bg-surface-container-high cursor-pointer">
            <div className="w-10 h-10 rounded-lg bg-gradient-to-br from-primary to-secondary p-px">
              <div className="w-full h-full bg-charcoal rounded-[7px] flex items-center justify-center">
                <span className="material-symbols-outlined text-[18px] text-on-surface">
                  person
                </span>
              </div>
            </div>
            <div className="flex flex-col overflow-hidden">
              <span className="text-xs font-bold truncate">SYS_ADMIN_01</span>
              <span className="text-[9px] text-primary animate-pulse">UPTIME: 99.9%</span>
            </div>
          </div>
        </div>
      </aside>
    </>
  )
}
