import { useState, useRef, type DragEvent, type ChangeEvent } from 'react'
import client from '../api/client'
import type { Document } from '../types/api'

interface Props {
  onUploaded: (doc: Document) => void
}

interface FileStatus {
  name: string
  status: 'pending' | 'uploading' | 'success' | 'error'
  error?: string
}

const MAX_SIZE_MB = 10

export function DocumentUpload({ onUploaded }: Props) {
  const [dragging, setDragging] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [fileStatuses, setFileStatuses] = useState<FileStatus[]>([])
  const inputRef = useRef<HTMLInputElement>(null)

  const validateFile = (file: File): string | null => {
    if (!file.name.toLowerCase().endsWith('.pdf')) {
      return 'Only PDF files are accepted'
    }
    if (file.size === 0) {
      return 'File is empty'
    }
    if (file.size > MAX_SIZE_MB * 1024 * 1024) {
      return `File exceeds ${MAX_SIZE_MB}MB limit`
    }
    return null
  }

  const uploadFiles = async (files: File[]) => {
    const validFiles: File[] = []
    const statuses: FileStatus[] = []

    for (const file of files) {
      const validationError = validateFile(file)
      if (validationError) {
        statuses.push({ name: file.name, status: 'error', error: validationError })
      } else {
        statuses.push({ name: file.name, status: 'pending' })
        validFiles.push(file)
      }
    }

    setFileStatuses(statuses)
    if (validFiles.length === 0) return

    setError(null)
    setUploading(true)

    if (validFiles.length === 1) {
      // Single file upload — use existing endpoint
      const file = validFiles[0]
      setFileStatuses(prev => prev.map(s => s.name === file.name ? { ...s, status: 'uploading' } : s))
      const formData = new FormData()
      formData.append('file', file)
      try {
        const { data } = await client.post<Document>('/documents/upload', formData, {
          headers: { 'Content-Type': 'multipart/form-data' },
        })
        setFileStatuses(prev => prev.map(s => s.name === file.name ? { ...s, status: 'success' } : s))
        onUploaded(data)
      } catch (err: unknown) {
        const msg =
          (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
          'Upload failed'
        setFileStatuses(prev => prev.map(s => s.name === file.name ? { ...s, status: 'error', error: msg } : s))
      }
    } else {
      // Batch upload
      setFileStatuses(prev => prev.map(s => s.status === 'pending' ? { ...s, status: 'uploading' } : s))
      const formData = new FormData()
      for (const file of validFiles) {
        formData.append('files', file)
      }
      try {
        const { data } = await client.post<{ results: Array<{ filename: string; success: boolean; document?: Document; error?: string }> }>(
          '/documents/upload-batch', formData, { headers: { 'Content-Type': 'multipart/form-data' } }
        )
        setFileStatuses(prev => prev.map(s => {
          const result = data.results.find(r => r.filename === s.name)
          if (!result) return s
          if (result.success && result.document) {
            onUploaded(result.document)
            return { ...s, status: 'success' }
          }
          return { ...s, status: 'error', error: result.error || 'Upload failed' }
        }))
      } catch (err: unknown) {
        const msg =
          (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
          'Batch upload failed'
        setError(msg)
        setFileStatuses(prev => prev.map(s => s.status === 'uploading' ? { ...s, status: 'error', error: msg } : s))
      }
    }

    setUploading(false)
  }

  const onDrop = (e: DragEvent) => {
    e.preventDefault()
    setDragging(false)
    const files = Array.from(e.dataTransfer.files)
    if (files.length > 0) uploadFiles(files)
  }

  const onChange = (e: ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files || [])
    if (files.length > 0) uploadFiles(files)
    e.target.value = ''
  }

  return (
    <div className="p-4">
      <div
        onDragOver={(e) => { e.preventDefault(); setDragging(true) }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
        onClick={() => inputRef.current?.click()}
        className={`
          border-2 border-dashed rounded-xl p-8 text-center cursor-pointer transition-colors
          ${dragging ? 'border-blue-400 bg-blue-50' : 'border-gray-300 hover:border-blue-400 hover:bg-gray-50'}
          ${uploading ? 'opacity-50 cursor-not-allowed pointer-events-none' : ''}
        `}
        role="button"
        aria-label="Upload PDF documents"
      >
        <input
          ref={inputRef}
          type="file"
          accept=".pdf"
          multiple
          onChange={onChange}
          className="hidden"
          data-testid="file-input"
        />
        {uploading ? (
          <div className="flex flex-col items-center gap-2">
            <div className="w-8 h-8 border-2 border-blue-500 border-t-transparent rounded-full animate-spin" />
            <p className="text-sm text-gray-600">Uploading...</p>
          </div>
        ) : (
          <>
            <div className="text-4xl mb-3">📄</div>
            <p className="text-sm font-medium text-gray-700">
              Drop PDFs here or <span className="text-blue-600">browse</span>
            </p>
            <p className="text-xs text-gray-400 mt-1">PDF files only, up to {MAX_SIZE_MB}MB each</p>
          </>
        )}
      </div>

      {fileStatuses.length > 0 && (
        <div className="mt-3 space-y-1">
          {fileStatuses.map((fs, i) => (
            <div key={i} className={`flex items-center gap-2 text-sm px-3 py-1.5 rounded-lg ${
              fs.status === 'success' ? 'bg-green-50 text-green-700' :
              fs.status === 'error' ? 'bg-red-50 text-red-700' :
              fs.status === 'uploading' ? 'bg-blue-50 text-blue-700' :
              'bg-gray-50 text-gray-600'
            }`}>
              <span className="truncate flex-1">{fs.name}</span>
              {fs.status === 'uploading' && <span className="shrink-0">uploading...</span>}
              {fs.status === 'success' && <span className="shrink-0">uploaded</span>}
              {fs.status === 'error' && <span className="shrink-0">{fs.error}</span>}
            </div>
          ))}
        </div>
      )}

      {error && (
        <div role="alert" className="mt-3 p-3 bg-red-50 border border-red-200 text-red-700 rounded-lg text-sm">
          {error}
        </div>
      )}
    </div>
  )
}
