import { useEffect, useState, useCallback } from 'react'
import client from '../api/client'
import type { Document, ProcessingStatus } from '../types/api'

interface Props {
  documents: Document[]
  onDocumentsChange: (docs: Document[]) => void
}

const STATUS_COLORS: Record<ProcessingStatus, string> = {
  pending: 'bg-yellow-100 text-yellow-700',
  processing: 'bg-blue-100 text-blue-700',
  completed: 'bg-green-100 text-green-700',
  failed: 'bg-red-100 text-red-700',
}

const STATUS_LABELS: Record<ProcessingStatus, string> = {
  pending: 'Pending',
  processing: 'Processing...',
  completed: 'Ready',
  failed: 'Failed',
}

export function DocumentList({ documents, onDocumentsChange }: Props) {
  const [polling, setPolling] = useState<Set<string>>(new Set())

  const pollStatus = useCallback(async (docId: string) => {
    try {
      const { data } = await client.get(`/documents/${docId}/status`)
      onDocumentsChange(
        documents.map((d) =>
          d.id === docId
            ? { ...d, status: data.status, error_message: data.error_message, processed_at: data.processed_at }
            : d
        )
      )
      if (data.status === 'processing' || data.status === 'pending') {
        return true
      }
    } catch {
      // ignore polling errors
    }
    return false
  }, [documents, onDocumentsChange])

  useEffect(() => {
    const processingDocs = documents.filter(
      (d) => d.status === 'processing' || d.status === 'pending'
    )
    if (processingDocs.length === 0) return

    const intervals = processingDocs.map((doc) => {
      if (polling.has(doc.id)) return null
      setPolling((prev) => new Set(prev).add(doc.id))

      const interval = setInterval(async () => {
        const stillProcessing = await pollStatus(doc.id)
        if (!stillProcessing) {
          clearInterval(interval)
          setPolling((prev) => {
            const next = new Set(prev)
            next.delete(doc.id)
            return next
          })
        }
      }, 3000)

      return interval
    })

    return () => intervals.forEach((i) => i && clearInterval(i))
  }, [documents, pollStatus, polling])

  if (documents.length === 0) {
    return (
      <div className="p-4 text-center text-gray-400 text-sm">
        No documents yet. Upload a PDF to get started.
      </div>
    )
  }

  return (
    <div className="divide-y divide-gray-100">
      {documents.map((doc) => (
        <div key={doc.id} className="p-4 hover:bg-gray-50 transition-colors">
          <div className="flex items-start justify-between gap-2">
            <div className="flex-1 min-w-0">
              <p className="text-sm font-medium text-gray-800 truncate">{doc.filename}</p>
              {doc.metadata_record?.title && (
                <p className="text-xs text-gray-500 truncate mt-0.5">{doc.metadata_record.title}</p>
              )}
              <div className="flex flex-wrap gap-1 mt-1.5">
                {doc.metadata_record?.disease_area && (
                  <span className="text-xs bg-purple-50 text-purple-700 px-2 py-0.5 rounded-full">
                    {doc.metadata_record.disease_area}
                  </span>
                )}
                {doc.metadata_record?.country && (
                  <span className="text-xs bg-gray-100 text-gray-600 px-2 py-0.5 rounded-full">
                    {doc.metadata_record.country}
                  </span>
                )}
              </div>
              {doc.error_message && (
                <p className="text-xs text-red-500 mt-1 truncate" title={doc.error_message}>
                  {doc.error_message}
                </p>
              )}
            </div>
            <span className={`text-xs px-2 py-1 rounded-full font-medium shrink-0 ${STATUS_COLORS[doc.status]}`}>
              {STATUS_LABELS[doc.status]}
              {(doc.status === 'processing' || doc.status === 'pending') && polling.has(doc.id) && (
                <span className="ml-1 inline-block w-1.5 h-1.5 bg-blue-500 rounded-full animate-pulse" />
              )}
            </span>
          </div>
        </div>
      ))}
    </div>
  )
}
