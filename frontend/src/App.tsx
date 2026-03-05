import { useState, useEffect, useCallback } from 'react'
import { useAuth } from './context/AuthContext'
import { LoginForm } from './components/LoginForm'
import { RegisterForm } from './components/RegisterForm'
import { DocumentUpload } from './components/DocumentUpload'
import { DocumentList } from './components/DocumentList'
import { ChatInterface } from './components/ChatInterface'
import type { Document, Conversation, CleanResult } from './types/api'
import client from './api/client'

const ADMIN_EMAIL = 'pochechyev@gmail.com'

type AuthView = 'login' | 'register'
type SidebarTab = 'docs' | 'chats' | 'admin'

function MainApp() {
  const { user, logout } = useAuth()
  const [documents, setDocuments] = useState<Document[]>([])
  const [conversations, setConversations] = useState<Conversation[]>([])
  const [activeConvId, setActiveConvId] = useState<string | null>(null)
  const [sidebarTab, setSidebarTab] = useState<SidebarTab>('docs')
  const [cleanResult, setCleanResult] = useState<CleanResult | null>(null)
  const [cleanError, setCleanError] = useState<string | null>(null)
  const [cleaning, setCleaning] = useState(false)

  const isAdmin = user?.email === ADMIN_EMAIL

  const handleCleanDocuments = async () => {
    if (!confirm('Delete ALL documents for ALL users? This cannot be undone.')) return
    setCleaning(true)
    setCleanResult(null)
    setCleanError(null)
    try {
      const { data } = await client.delete<CleanResult>('/admin/documents')
      setCleanResult(data)
      setDocuments([])
    } catch (e: unknown) {
      const msg = (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail ?? 'Request failed'
      setCleanError(msg)
    } finally {
      setCleaning(false)
    }
  }

  const loadDocuments = useCallback(async () => {
    if (!user) return
    try {
      const { data } = await client.get<Document[]>('/documents/')
      setDocuments(data)
    } catch {
      // ignore
    }
  }, [user])

  const loadConversations = useCallback(async () => {
    if (!user) return
    try {
      const { data } = await client.get<Conversation[]>('/chat/conversations')
      setConversations(data)
    } catch {
      // ignore
    }
  }, [user])

  useEffect(() => {
    loadDocuments()
    loadConversations()
  }, [loadDocuments, loadConversations])

  const handleDocumentUploaded = (doc: Document) => {
    setDocuments((prev) => [doc, ...prev.filter((d) => d.id !== doc.id)])
  }

  const handleConversationCreated = (id: string) => {
    setActiveConvId(id)
    loadConversations()
  }

  return (
    <div className="h-screen flex flex-col bg-gray-50">
      <header className="bg-white border-b border-gray-200 px-6 py-3 flex items-center justify-between shrink-0">
        <div className="flex items-center gap-2">
          <span className="text-blue-600 text-xl">🏥</span>
          <span className="font-semibold text-gray-900">VBC Document Analysis</span>
        </div>
        <button
          onClick={logout}
          className="text-sm text-gray-500 hover:text-gray-700 transition-colors"
        >
          Sign out
        </button>
      </header>

      <div className="flex flex-1 overflow-hidden">
        {/* Sidebar */}
        <aside className="w-72 bg-white border-r border-gray-200 flex flex-col shrink-0">
          <div className="flex border-b border-gray-200">
            <button
              onClick={() => setSidebarTab('docs')}
              className={`flex-1 py-3 text-sm font-medium transition-colors ${
                sidebarTab === 'docs'
                  ? 'text-blue-600 border-b-2 border-blue-600'
                  : 'text-gray-500 hover:text-gray-700'
              }`}
            >
              Documents
            </button>
            <button
              onClick={() => setSidebarTab('chats')}
              className={`flex-1 py-3 text-sm font-medium transition-colors ${
                sidebarTab === 'chats'
                  ? 'text-blue-600 border-b-2 border-blue-600'
                  : 'text-gray-500 hover:text-gray-700'
              }`}
            >
              Conversations
            </button>
            {isAdmin && (
              <button
                onClick={() => setSidebarTab('admin')}
                className={`flex-1 py-3 text-sm font-medium transition-colors ${
                  sidebarTab === 'admin'
                    ? 'text-red-600 border-b-2 border-red-600'
                    : 'text-gray-500 hover:text-gray-700'
                }`}
              >
                Admin
              </button>
            )}
          </div>

          <div className="flex-1 overflow-y-auto">
            {sidebarTab === 'docs' ? (
              <>
                <DocumentUpload onUploaded={handleDocumentUploaded} />
                <DocumentList documents={documents} onDocumentsChange={setDocuments} />
              </>
            ) : sidebarTab === 'chats' ? (
              <div className="divide-y divide-gray-100">
                <button
                  onClick={() => { setActiveConvId(null) }}
                  className="w-full p-4 text-left hover:bg-gray-50 transition-colors"
                >
                  <p className="text-sm text-blue-600 font-medium">+ New conversation</p>
                </button>
                {conversations.length === 0 ? (
                  <p className="p-4 text-sm text-gray-400 text-center">No conversations yet</p>
                ) : (
                  conversations.map((conv) => (
                    <button
                      key={conv.id}
                      onClick={() => setActiveConvId(conv.id)}
                      className={`w-full p-4 text-left hover:bg-gray-50 transition-colors ${
                        activeConvId === conv.id ? 'bg-blue-50' : ''
                      }`}
                    >
                      <p className="text-sm text-gray-700 truncate">
                        {conv.title ?? 'Untitled conversation'}
                      </p>
                      <p className="text-xs text-gray-400 mt-0.5">
                        {new Date(conv.updated_at).toLocaleDateString()}
                      </p>
                    </button>
                  ))
                )}
              </div>
            ) : (
              <div className="p-4 flex flex-col gap-4">
                <div>
                  <p className="text-xs font-semibold text-gray-400 uppercase tracking-wide mb-1">Administration</p>
                  <p className="text-xs text-gray-500">Destructive actions. Use with care.</p>
                </div>

                <div className="border border-red-200 rounded-lg p-3 flex flex-col gap-3 bg-red-50">
                  <div>
                    <p className="text-sm font-medium text-gray-800">Delete all documents</p>
                    <p className="text-xs text-gray-500 mt-0.5">
                      Removes all documents, metadata, files and vectors for every user.
                    </p>
                  </div>
                  <button
                    onClick={handleCleanDocuments}
                    disabled={cleaning}
                    className="w-full py-2 px-3 bg-red-600 hover:bg-red-700 disabled:opacity-50 text-white text-sm font-medium rounded-md transition-colors"
                  >
                    {cleaning ? 'Deleting…' : 'Delete all documents'}
                  </button>
                  {cleanResult && (
                    <div className="text-xs text-green-700 bg-green-50 border border-green-200 rounded p-2">
                      Deleted {cleanResult.deleted_documents} document(s) and {cleanResult.deleted_files} file(s). Qdrant reset.
                    </div>
                  )}
                  {cleanError && (
                    <div className="text-xs text-red-700 bg-white border border-red-200 rounded p-2">
                      {cleanError}
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>
        </aside>

        {/* Main chat area */}
        <main className="flex-1 overflow-hidden">
          <ChatInterface
            activeConversationId={activeConvId}
            onConversationCreated={handleConversationCreated}
          />
        </main>
      </div>
    </div>
  )
}

export default function App() {
  const { user } = useAuth()
  const [authView, setAuthView] = useState<AuthView>('login')

  if (!user) {
    return authView === 'login' ? (
      <LoginForm onSwitchToRegister={() => setAuthView('register')} />
    ) : (
      <RegisterForm onSwitchToLogin={() => setAuthView('login')} />
    )
  }

  return <MainApp />
}
