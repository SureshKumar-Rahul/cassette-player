import { useEffect, useState } from 'react'
import { ToastProvider } from './hooks/useToast'
import { CassetteEngineProvider, useCassetteEngine } from './hooks/useCassetteEngine'
import Sidebar from './components/Sidebar'
import Header from './components/Header'
import ChatWindow from './components/ChatWindow'
import InputArea from './components/InputArea'
import SettingsModal from './components/SettingsModal'
import TapeCreatorModal from './components/TapeCreatorModal'

function AppShell() {
  const [isSidebarOpen, setIsSidebarOpen] = useState(false)
  const [isSettingsOpen, setIsSettingsOpen] = useState(false)
  const [isTapeCreatorOpen, setIsTapeCreatorOpen] = useState(false)

  const { status, actions } = useCassetteEngine()

  // Onboarding: auto-open settings if backend reports Offline (no provider configured)
  const needsOnboarding = status?.isOnline && status?.status === 'Offline'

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
    <ToastProvider>
      <CassetteEngineProvider>
        <AppShell />
      </CassetteEngineProvider>
    </ToastProvider>
  )
}
