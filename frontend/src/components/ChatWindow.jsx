import { useEffect, useRef } from 'react'
import { useCassetteEngine } from '../hooks/useCassetteEngine'
import ChatMessage from './ChatMessage'

export default function ChatWindow() {
  const { chat, isInferring } = useCassetteEngine()
  const chatEndRef = useRef(null)

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [chat, isInferring])

  return (
    <div className="flex-1 overflow-y-auto px-4 md:px-8 py-6 flex flex-col gap-6 md:gap-8 pb-48 custom-scrollbar">
      {chat.map((msg) => (
        <ChatMessage key={msg.id} {...msg} />
      ))}
      {isInferring && <ChatMessage role="thinking" />}
      <div ref={chatEndRef} />
    </div>
  )
}
