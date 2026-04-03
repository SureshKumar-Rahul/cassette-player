export default function DashboardGrid() {
  return (
    <div className="grid grid-cols-2 md:grid-cols-4 grid-rows-auto md:grid-rows-2 gap-3 md:gap-4 mt-4 min-h-[400px] md:h-[300px] shrink-0">
      {/* Spectral waveform — large card (CSS-only visualization) */}
      <div className="col-span-2 row-span-2 bg-charcoal/40 rounded-xl overflow-hidden relative group border border-white/5 transition-all duration-300 ease-in-out hover:border-primary/30">
        <div className="absolute inset-0 flex items-end justify-around px-4 pb-14 gap-[2px] opacity-40 group-hover:opacity-60 transition-opacity duration-700">
          {[35,55,70,90,60,80,95,50,75,85,40,65,90,55,70,45,80,60,95,50,35,70,85,55,65,75,40,90,60,80,45,70].map((h, i) => (
            <div
              key={i}
              className="flex-1 bg-primary/70 rounded-t-sm transition-all duration-500 group-hover:bg-primary"
              style={{ height: `${h}%` }}
            />
          ))}
        </div>
        <div className="absolute inset-0 bg-gradient-to-t from-onyx via-onyx/40 to-transparent transition-opacity duration-300 group-hover:opacity-80" />
        <div className="absolute bottom-4 left-4 transition-transform duration-300 group-hover:translate-x-1">
          <span className="font-headline text-[10px] text-primary block">SIGNAL_PREVIEW</span>
          <span className="text-sm font-bold">Spectral Waveform v.09</span>
        </div>
      </div>

      {/* Equalizer card */}
      <div className="col-span-2 bg-surface-container-high rounded-xl p-4 flex flex-col justify-between border border-white/5 transition-all duration-300 ease-in-out hover:border-white/20">
        <span className="material-symbols-outlined text-secondary transition-transform duration-300 hover:scale-110">
          equalizer
        </span>
        <div className="h-12 w-full flex items-end gap-1 px-1">
          <div className="flex-1 bg-primary opacity-20 h-[20%]" />
          <div className="flex-1 bg-primary opacity-40 h-[60%]" />
          <div className="flex-1 bg-primary opacity-60 h-[90%]" />
          <div className="flex-1 bg-primary opacity-80 h-[40%]" />
          <div className="flex-1 bg-primary h-[75%]" />
        </div>
        <span className="text-[10px] text-on-surface-variant uppercase tracking-wider">
          BPM_STABILITY_LOCKED
        </span>
      </div>

      {/* Tempo */}
      <div className="col-span-1 bg-surface-container-high rounded-xl p-4 flex flex-col items-center justify-center gap-2 border border-white/5 transition-all duration-300 ease-in-out hover:border-primary/30 hover:shadow-[0_0_15px_rgba(0,255,255,0.05)]">
        <span className="text-xl font-headline font-bold text-primary">120</span>
        <span className="text-[10px] text-on-surface-variant uppercase tracking-widest">Tempo</span>
      </div>

      {/* Vocoder */}
      <div className="col-span-1 bg-secondary/5 rounded-xl p-4 flex flex-col items-center justify-center gap-2 border border-secondary/10 transition-all duration-300 ease-in-out hover:bg-secondary/10 hover:border-secondary/30">
        <span className="material-symbols-outlined text-secondary transition-transform duration-300 hover:scale-110">
          record_voice_over
        </span>
        <span className="text-[10px] text-on-surface-variant uppercase tracking-widest">Vocoder</span>
      </div>
    </div>
  )
}
