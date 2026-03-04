export interface TokenResponse {
  access_token: string
  token_type: string
}

export interface ContractMetadata {
  title: string | null
  parties: string | null
  country: string | null
  disease_area: string | null
  financial_summary: string | null
  duration: string | null
  special_provisions: string[] | null
}

export type DocumentType = 'contract' | 'report' | 'invoice' | 'unknown'
export type ProcessingStatus = 'pending' | 'processing' | 'completed' | 'failed'

export interface Document {
  id: string
  filename: string
  document_type: DocumentType
  status: ProcessingStatus
  error_message: string | null
  uploaded_at: string
  processed_at: string | null
  metadata_record: ContractMetadata | null
}

export interface DocumentStatusResponse {
  id: string
  status: ProcessingStatus
  error_message: string | null
  processed_at: string | null
}

export type MessageRole = 'user' | 'assistant'

export interface SourceReference {
  document_id: string
  filename: string
  excerpt: string
}

export interface Message {
  id: string
  role: MessageRole
  content: string
  sources: SourceReference[] | null
  created_at: string
}

export interface Conversation {
  id: string
  title: string | null
  created_at: string
  updated_at: string
}

export interface ConversationHistoryResponse {
  conversation_id: string
  messages: Message[]
}

export interface CleanResult {
  deleted_documents: number
  deleted_files: number
  qdrant_collection_reset: boolean
}

export interface SSEEvent {
  type: 'conversation_id' | 'token' | 'done' | 'error'
  content?: string
  conversation_id?: string
  sources?: SourceReference[]
  message?: string
}
