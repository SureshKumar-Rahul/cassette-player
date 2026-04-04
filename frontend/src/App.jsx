import { Component, useEffect, useState } from 'react'
import { ToastProvider } from './hooks/useToast'
import { CassetteEngineProvider, useCassetteEngine } from './hooks/useCassetteEngine'
import Sidebar from './components/Sidebar'
import Header from './components/Header'
import ChatWindow from './components/ChatWindow'
import InputArea from './components/InputArea'
import SettingsModal from './components/SettingsModal'
import TapeCreatorModal from './components/TapeCreatorModal'

class ErrorBoundary extends Component {
  state = { error: null }

  static getDerivedStateFromError(error) {
    return { error }
  }

  render() {
    if (this.state.error) {
      return (
        <div className="h-screen w-full bg-onyx flex items-center justify-center p-8">
          <div className="max-w-lg w-full flex flex-col items-center gap-6 text-center">
            <h1 className="font-headline font-bold text-2xl tracking-widest text-error uppercase">
              SIGNAL_LOST
            </h1>
            <p className="text-sm text-on-surface-variant/60">
              A fatal error occurred in the rendering pipeline.
            </p>
            <pre className="w-full text-left text-xs text-error/70 bg-surface-container p-4 rounded-xl border border-error/20 overflow-x-auto max-h-40">
              {this.state.error?.message || 'Unknown error'}
            </pre>
            <button
              onClick={() => window.location.reload()}
              className="px-6 py-2 rounded-full text-[10px] font-headline font-bold uppercase tracking-widest bg-gradient-to-r from-secondary to-secondary-dim text-on-secondary shadow-[0_0_20px_rgba(255,0,255,0.3)] hover:scale-105 transition-all duration-300"
            >
              Reboot System
            </button>
          </div>
        </div>
      )
    }
    return this.props.children
  }
}

function AppShell() {
  const [isSidebarOpen, setIsSidebarOpen] = useState(false)
  const [isSettingsOpen, setIsSettingsOpen] = useState(false)
  const [isTapeCreatorOpen, setIsTapeCreatorOpen] = useState(false)

  const { status, actions } = useCassetteEngine()

  // Onboarding: auto-open settings if no LLM provider is configured
  const needsOnboarding = status?.needsSetup === true

  useEffect(() => {
    if (needsOnboarding) {
      setIsSettingsOpen(true)
    }
  }, [needsOnboarding])

  return (
    <div className="flex h-screen w-full relative overflow-hidden">
      <div className="noise-overlay" />

      <Sidebar
        isOpen={isSidebarOpen}
        onClose={() => setIsSidebarOpen(false)}
        onCreateTape={() => setIsTapeCreatorOpen(true)}
      />

      <main className="flex-1 h-screen flex flex-col relative bg-onyx overflow-hidden">
        <Header
          onMenuToggle={() => setIsSidebarOpen(true)}
          onSettingsOpen={() => setIsSettingsOpen(true)}
        />
        <ChatWindow />
        <InputArea disabled={needsOnboarding} />
      </main>

      <SettingsModal
        isOpen={isSettingsOpen}
        onClose={() => !needsOnboarding && setIsSettingsOpen(false)}
        onSaved={() => {
          actions.refreshStatus()
          setIsSettingsOpen(false)
        }}
      />
      <TapeCreatorModal
        isOpen={isTapeCreatorOpen}
        onClose={() => setIsTapeCreatorOpen(false)}
      />
    </div>
  )
}

export default function App() {
  return (
    <ErrorBoundary>
      <ToastProvider>
        <CassetteEngineProvider>
          <AppShell />
        </CassetteEngineProvider>
      </ToastProvider>
    </ErrorBoundary>
  )
}
