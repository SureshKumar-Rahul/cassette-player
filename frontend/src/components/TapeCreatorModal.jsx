import { useCallback, useRef, useState } from 'react'
import { AnimatePresence } from 'framer-motion'
import { uploadToTape } from '../api/client'
import { useToast } from '../hooks/useToast'
import { useCassetteEngine } from '../hooks/useCassetteEngine'
import ModalBackdrop from './ModalBackdrop'

const ACCEPTED = '.txt,.pdf,.md'

export default function TapeCreatorModal({ isOpen, onClose }) {
  const toast = useToast()
  const { actions } = useCassetteEngine()
  const fileInputRef = useRef(null)

  const [tapeName, setTapeName] = useState('')
  const [files, setFiles] = useState([])
  const [isDragging, setIsDragging] = useState(false)
  const [submitting, setSubmitting] = useState(false)

  const reset = useCallback(() => {
    setTapeName('')
    setFiles([])
    setIsDragging(false)
    setSubmitting(false)
  }, [])

  const addFiles = useCallback((newFiles) => {
    const valid = Array.from(newFiles).filter((f) =>
      ['.txt', '.pdf', '.md'].some((ext) => f.name.toLowerCase().endsWith(ext)),
    )
    if (valid.length < newFiles.length) {
      toast.error('Only .txt, .pdf, and .md files are accepted')
    }
    setFiles((prev) => {
      const existing = new Set(prev.map((f) => f.name))
      return [...prev, ...valid.filter((f) => !existing.has(f.name))]
    })
  }, [toast])

  const removeFile = useCallback((name) => {
    setFiles((prev) => prev.filter((f) => f.name !== name))
  }, [])

  const handleDrop = useCallback(
    (e) => {
      e.preventDefault()
      setIsDragging(false)
      addFiles(e.dataTransfer.files)
    },
    [addFiles],
  )

  const handleSubmit = useCallback(async () => {
    const name = tapeName.trim().replace(/\s+/g, '-').toLowerCase()
    if (!name) {
      toast.error('Tape name is required')
      return
    }
    if (files.length === 0) {
      toast.error('Add at least one file')
      return
    }
    setSubmitting(true)
    try {
      await uploadToTape(name, files)
      toast.success(`Tape "${name}" submitted — ingesting in background`)
      actions.startIngestionPolling(name)
      reset()
      onClose()
    } catch {
      toast.error('Upload failed')
      setSubmitting(false)
    }
  }, [tapeName, files, toast, actions, reset, onClose])

  const handleClose = useCallback(() => {
    reset()
    onClose()
  }, [reset, onClose])

  return (
    <AnimatePresence>
      {isOpen && (
        <ModalBackdrop onClose={handleClose}>
          <div className="p-6 border-b border-white/5">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="font-headline font-bold text-lg tracking-widest text-on-surface uppercase">
                  New Tape
                </h2>
                <p className="font-headline text-[10px] text-secondary tracking-tighter opacity-80 uppercase mt-1">
                  RECORD_NEW_CASSETTE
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
            {/* Tape name */}
            <div>
              <label className="text-[10px] font-headline text-on-surface-variant/60 uppercase tracking-widest mb-2 block">
                Tape Name
              </label>
              <input
                type="text"
                value={tapeName}
                onChange={(e) => setTapeName(e.target.value)}
                placeholder="my-research-tape"
                className="w-full bg-surface-container-lowest border border-white/5 rounded-xl px-4 py-3 text-sm font-body text-on-surface placeholder-on-surface-variant/30 focus:outline-none focus:border-primary/40 focus:shadow-[0_0_10px_rgba(0,255,255,0.1)] transition-all duration-200"
              />
            </div>

            {/* Drop zone */}
            <div>
              <label className="text-[10px] font-headline text-on-surface-variant/60 uppercase tracking-widest mb-2 block">
                Documents
              </label>
              <div
                onDragOver={(e) => {
                  e.preventDefault()
                  setIsDragging(true)
                }}
                onDragLeave={() => setIsDragging(false)}
                onDrop={handleDrop}
                onClick={() => fileInputRef.current?.click()}
                className={`relative border-2 border-dashed rounded-xl p-8 flex flex-col items-center justify-center gap-3 cursor-pointer transition-all duration-300 ${
                  isDragging
                    ? 'border-primary/60 bg-primary/5 shadow-[0_0_30px_rgba(0,255,255,0.1)]'
                    : 'border-white/10 bg-surface-container-lowest hover:border-white/20'
                }`}
              >
                <span
                  className={`material-symbols-outlined text-3xl transition-colors duration-300 ${
                    isDragging ? 'text-primary' : 'text-on-surface-variant/30'
                  }`}
                >
                  upload_file
                </span>
                <p className="text-xs text-on-surface-variant/50 text-center font-body">
                  Drop <span className="text-primary/70">.txt</span>,{' '}
                  <span className="text-primary/70">.pdf</span>,{' '}
                  <span className="text-primary/70">.md</span> files here or click to browse
                </p>
                <input
                  ref={fileInputRef}
                  type="file"
                  accept={ACCEPTED}
                  multiple
                  onChange={(e) => addFiles(e.target.files)}
                  className="hidden"
                />
              </div>
            </div>

            {/* File list */}
            {files.length > 0 && (
              <div className="space-y-1.5 max-h-32 overflow-y-auto custom-scrollbar">
                {files.map((f) => (
                  <div
                    key={f.name}
                    className="flex items-center justify-between bg-surface-container rounded-lg px-3 py-2 group"
                  >
                    <div className="flex items-center gap-2 min-w-0">
                      <span className="material-symbols-outlined text-sm text-primary/50">
                        description
                      </span>
                      <span className="text-xs text-on-surface/70 truncate">{f.name}</span>
                      <span className="text-[9px] text-on-surface-variant/30 shrink-0">
                        {(f.size / 1024).toFixed(0)}KB
                      </span>
                    </div>
                    <button
                      onClick={(e) => {
                        e.stopPropagation()
                        removeFile(f.name)
                      }}
                      className="text-on-surface-variant/30 hover:text-error transition-colors opacity-0 group-hover:opacity-100"
                    >
                      <span className="material-symbols-outlined text-sm">close</span>
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="p-6 border-t border-white/5 flex justify-between items-center">
            <span className="text-[9px] font-headline text-on-surface-variant/40 uppercase tracking-wider">
              {files.length} file{files.length !== 1 ? 's' : ''} selected
            </span>
            <div className="flex gap-3">
              <button
                onClick={handleClose}
                className="px-5 py-2 rounded-full text-[10px] font-headline font-bold uppercase tracking-widest text-on-surface-variant hover:text-white transition-colors"
              >
                Cancel
              </button>
              <button
                onClick={handleSubmit}
                disabled={submitting}
                className={`px-6 py-2 rounded-full text-[10px] font-headline font-bold uppercase tracking-widest transition-all duration-300 ${
                  submitting
                    ? 'bg-surface-container-high text-on-surface-variant/40'
                    : 'bg-gradient-to-r from-secondary to-secondary-dim text-on-secondary shadow-[0_0_20px_rgba(255,0,255,0.3)] hover:scale-105 hover:shadow-[0_0_30px_rgba(255,0,255,0.5)] active:scale-95'
                }`}
              >
                {submitting ? 'Recording...' : 'Record'}
              </button>
            </div>
          </div>
        </ModalBackdrop>
      )}
    </AnimatePresence>
  )
}
