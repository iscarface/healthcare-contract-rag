import { describe, it, expect, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import { DocumentList } from './DocumentList'
import type { Document } from '../types/api'

vi.mock('../api/client', () => ({
  default: { get: vi.fn() },
}))

const makeDoc = (overrides: Partial<Document> = {}): Document => ({
  id: '1',
  filename: 'Contract-1.pdf',
  document_type: 'contract',
  status: 'completed',
  error_message: null,
  uploaded_at: new Date().toISOString(),
  processed_at: new Date().toISOString(),
  metadata_record: {
    title: 'Diabetes Management Agreement',
    parties: 'PharmaCorp and HealthSystem',
    country: 'Canada',
    disease_area: 'Type 2 Diabetes',
    financial_summary: 'Base + performance',
    duration: '3 years',
    special_provisions: null,
  },
  ...overrides,
})

describe('DocumentList', () => {
  it('shows empty state message when no documents', () => {
    render(<DocumentList documents={[]} onDocumentsChange={vi.fn()} />)
    expect(screen.getByText(/No documents yet/i)).toBeInTheDocument()
  })

  it('renders document filename', () => {
    render(<DocumentList documents={[makeDoc()]} onDocumentsChange={vi.fn()} />)
    expect(screen.getByText('Contract-1.pdf')).toBeInTheDocument()
  })

  it('renders completed status badge', () => {
    render(<DocumentList documents={[makeDoc({ status: 'completed' })]} onDocumentsChange={vi.fn()} />)
    expect(screen.getByText('Ready')).toBeInTheDocument()
  })

  it('renders failed status badge with error message', () => {
    const doc = makeDoc({ status: 'failed', error_message: 'Failed to load PDF' })
    render(<DocumentList documents={[doc]} onDocumentsChange={vi.fn()} />)
    expect(screen.getByText('Failed')).toBeInTheDocument()
    expect(screen.getByText('Failed to load PDF')).toBeInTheDocument()
  })

  it('renders processing status badge', () => {
    render(<DocumentList documents={[makeDoc({ status: 'processing' })]} onDocumentsChange={vi.fn()} />)
    expect(screen.getByText('Processing...')).toBeInTheDocument()
  })

  it('shows metadata tags for completed documents', () => {
    render(<DocumentList documents={[makeDoc()]} onDocumentsChange={vi.fn()} />)
    expect(screen.getByText('Type 2 Diabetes')).toBeInTheDocument()
    expect(screen.getByText('Canada')).toBeInTheDocument()
  })

  it('renders multiple documents', () => {
    const docs = [
      makeDoc({ id: '1', filename: 'Contract-1.pdf' }),
      makeDoc({ id: '2', filename: 'Contract-2.pdf' }),
    ]
    render(<DocumentList documents={docs} onDocumentsChange={vi.fn()} />)
    expect(screen.getByText('Contract-1.pdf')).toBeInTheDocument()
    expect(screen.getByText('Contract-2.pdf')).toBeInTheDocument()
  })
})
