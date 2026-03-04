import { useState, useRef, useEffect, type FormEvent, type KeyboardEvent } from 'react'
import type { Message, SourceReference, SSEEvent } from '../types/api'

interface Props {
  activeConversationId: string | null
  onConversationCreated: (id: string) => void
}

interface DisplayMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  sources?: SourceReference[]
  streaming?: boolean
}

export function ChatInterface({ activeConversationId, onConversationCreated }: Props) {
  const [messages, setMessages] = useState<DisplayMessage[]>([])
  const [input, setInput] = useState('')
  const [sending, setSending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [currentConvId, setCurrentConvId] = useState<string | null>(activeConversationId)
  const bottomRef = useRef<HTMLDivElement>(null)
  const streamingRef = useRef(false)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  useEffect(() => {
    setCurrentConvId(activeConversationId)
    if (activeConversationId && !streamingRef.current) {
      loadHistory(activeConversationId)
    } else if (!activeConversationId) {
      setMessages([])
    }
  }, [activeConversationId])

  const loadHistory = async (convId: string) => {
    try {
      const token = localStorage.getItem('token')
      const res = await fetch(`/api/chat/${convId}/history`, {
        headers: { Authorization: `Bearer ${token}` },
      })
      if (res.ok) {
        const data = await res.json()
        const msgs: DisplayMessage[] = (data.messages as Message[]).map((m) => ({
          id: m.id,
          role: m.role,
          content: m.content,
          sources: m.sources ?? undefined,
        }))
        setMessages(msgs)
      }
    } catch {
      // ignore
    }
  }

  const sendMessage = async () => {
    if (!input.trim() || sending) return
    const text = input.trim()
    setInput('')
    setError(null)
    setSending(true)
    streamingRef.current = true

    const userMsg: DisplayMessage = {
      id: crypto.randomUUID(),
      role: 'user',
      content: text,
    }
    const assistantMsgId = crypto.randomUUID()
    const assistantMsg: DisplayMessage = {
      id: assistantMsgId,
      role: 'assistant',
      content: '',
      streaming: true,
    }
    setMessages((prev) => [...prev, userMsg, assistantMsg])

    try {
      const token = localStorage.getItem('token')
      const res = await fetch('/api/chat', {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${token}`,
          'Content-Type': 'application/json',
          Accept: 'text/event-stream',
        },
        body: JSON.stringify({ message: text, conversation_id: currentConvId }),
      })

      if (!res.ok) {
        throw new Error(`HTTP ${res.status}`)
      }

      const reader = res.body?.getReader()
      const decoder = new TextDecoder()
      let buffer = ''
      let finalSources: SourceReference[] = []

      while (reader) {
        const { done, value } = await reader.read()
        if (done) break

        buffer += decoder.decode(value, { stream: true })
        const lines = buffer.split('\n')
        buffer = lines.pop() ?? ''

        for (const line of lines) {
          if (!line.startsWith('data:')) continue
          const jsonStr = line.slice(5).trim()
          if (!jsonStr) continue

          try {
            const event: SSEEvent = JSON.parse(jsonStr)
            if (event.type === 'conversation_id' && event.conversation_id) {
              setCurrentConvId(event.conversation_id)
              onConversationCreated(event.conversation_id)
            } else if (event.type === 'token' && event.content) {
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === assistantMsgId
                    ? { ...m, content: m.content + event.content }
                    : m
                )
              )
            } else if (event.type === 'done') {
              finalSources = event.sources ?? []
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === assistantMsgId
                    ? { ...m, streaming: false, sources: finalSources }
                    : m
                )
              )
            } else if (event.type === 'error') {
              setError(event.message ?? 'An error occurred')
              setMessages((prev) => prev.filter((m) => m.id !== assistantMsgId))
            }
          } catch {
            // skip malformed lines
          }
        }
      }
    } catch (err) {
      setError('Failed to send message. Please try again.')
      setMessages((prev) => prev.filter((m) => m.id !== assistantMsgId))
    } finally {
      streamingRef.current = false
      setSending(false)
    }
  }

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      sendMessage()
    }
  }

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault()
    sendMessage()
  }

  return (
    <div className="flex flex-col h-full">
      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {messages.length === 0 && (
          <div className="flex flex-col items-center justify-center h-full text-center text-gray-400 py-16">
            <div className="text-5xl mb-4">💬</div>
            <p className="text-lg font-medium text-gray-600">Ask about your contracts</p>
            <p className="text-sm mt-1">Upload PDFs first, then ask questions about them</p>
          </div>
        )}

        {messages.map((msg) => (
          <div
            key={msg.id}
            className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}
          >
            <div
              className={`max-w-[80%] rounded-2xl px-4 py-3 text-sm ${
                msg.role === 'user'
                  ? 'bg-blue-600 text-white'
                  : 'bg-white border border-gray-200 text-gray-800 shadow-sm'
              }`}
            >
              <p className="whitespace-pre-wrap leading-relaxed">
                {msg.content}
                {msg.streaming && (
                  <span className="inline-block w-1.5 h-4 bg-gray-400 ml-0.5 animate-pulse rounded-sm" />
                )}
              </p>

              {msg.sources && msg.sources.length > 0 && (
                <div className="mt-3 pt-3 border-t border-gray-100 space-y-1.5">
                  <p className="text-xs text-gray-400 font-medium">Sources</p>
                  {msg.sources.map((src, i) => (
                    <div key={i} className="text-xs bg-gray-50 rounded-lg p-2">
                      <p className="font-medium text-gray-600 mb-1">{src.filename}</p>
                      <p className="text-gray-500 line-clamp-2">{src.excerpt}</p>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        ))}

        <div ref={bottomRef} />
      </div>

      {error && (
        <div role="alert" className="mx-4 mb-2 p-3 bg-red-50 border border-red-200 text-red-700 rounded-lg text-sm">
          {error}
          <button onClick={() => setError(null)} className="ml-2 text-red-500 hover:text-red-700">✕</button>
        </div>
      )}

      <form onSubmit={handleSubmit} className="p-4 border-t border-gray-200">
        <div className="flex gap-2">
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Ask a question about your contracts... (Enter to send)"
            rows={1}
            disabled={sending}
            className="flex-1 resize-none px-3 py-2 border border-gray-300 rounded-xl focus:outline-none focus:ring-2 focus:ring-blue-500 text-sm disabled:opacity-50"
            style={{ minHeight: '40px', maxHeight: '120px' }}
          />
          <button
            type="submit"
            disabled={!input.trim() || sending}
            className="px-4 py-2 bg-blue-600 text-white rounded-xl hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors text-sm font-medium shrink-0"
          >
            {sending ? '...' : 'Send'}
          </button>
        </div>
      </form>
    </div>
  )
}
