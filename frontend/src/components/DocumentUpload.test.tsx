import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { DocumentUpload } from './DocumentUpload'

vi.mock('../api/client', () => ({
  default: {
    post: vi.fn(),
  },
}))

import client from '../api/client'
const mockPost = vi.mocked(client.post)

const mockPdfFile = new File(['%PDF-1.4 test content'], 'contract.pdf', {
  type: 'application/pdf',
})
const mockTextFile = new File(['plain text'], 'document.txt', { type: 'text/plain' })

describe('DocumentUpload', () => {
  const onUploaded = vi.fn()

  beforeEach(() => {
    mockPost.mockReset()
    onUploaded.mockReset()
  })

  it('renders upload area', () => {
    render(<DocumentUpload onUploaded={onUploaded} />)
    expect(screen.getByRole('button', { name: /upload pdf/i })).toBeInTheDocument()
    expect(screen.getByText(/PDF files only/i)).toBeInTheDocument()
  })

  it('rejects non-PDF files', async () => {
    render(<DocumentUpload onUploaded={onUploaded} />)
    const input = screen.getByTestId('file-input')
    fireEvent.change(input, { target: { files: [mockTextFile] } })
    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/Only PDF/i)
    })
    expect(mockPost).not.toHaveBeenCalled()
  })

  it('rejects empty files', async () => {
    const emptyFile = new File([], 'empty.pdf', { type: 'application/pdf' })
    render(<DocumentUpload onUploaded={onUploaded} />)
    const input = screen.getByTestId('file-input')
    fireEvent.change(input, { target: { files: [emptyFile] } })
    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/empty/i)
    })
  })

  it('uploads valid PDF and calls onUploaded', async () => {
    const docResponse = {
      id: '1',
      filename: 'contract.pdf',
      document_type: 'unknown',
      status: 'pending',
      error_message: null,
      uploaded_at: new Date().toISOString(),
      processed_at: null,
      metadata_record: null,
    }
    mockPost.mockResolvedValueOnce({ data: docResponse })

    render(<DocumentUpload onUploaded={onUploaded} />)
    const input = screen.getByTestId('file-input')
    fireEvent.change(input, { target: { files: [mockPdfFile] } })

    await waitFor(() => {
      expect(mockPost).toHaveBeenCalledWith(
        '/documents/upload',
        expect.any(FormData),
        expect.objectContaining({ headers: expect.objectContaining({ 'Content-Type': 'multipart/form-data' }) })
      )
    })
    await waitFor(() => {
      expect(onUploaded).toHaveBeenCalledWith(docResponse)
    })
  })

  it('shows error on upload failure', async () => {
    mockPost.mockRejectedValueOnce({
      response: { data: { detail: 'Document already exists' } },
    })
    render(<DocumentUpload onUploaded={onUploaded} />)
    const input = screen.getByTestId('file-input')
    fireEvent.change(input, { target: { files: [mockPdfFile] } })
    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent('Document already exists')
    })
    expect(onUploaded).not.toHaveBeenCalled()
  })
})
