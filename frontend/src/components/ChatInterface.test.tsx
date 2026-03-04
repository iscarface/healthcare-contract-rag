import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { ChatInterface } from './ChatInterface'

vi.stubGlobal('fetch', vi.fn())
vi.stubGlobal('crypto', {
  ...globalThis.crypto,
  randomUUID: vi.fn(() => 'test-uuid' as `${string}-${string}-${string}-${string}-${string}`),
})

const defaultProps = {
  activeConversationId: null,
  onConversationCreated: vi.fn(),
}

describe('ChatInterface', () => {
  beforeEach(() => {
    vi.mocked(fetch).mockReset()
    ;(vi.mocked(globalThis.crypto.randomUUID) as ReturnType<typeof vi.fn>).mockReturnValue(
      'test-uuid' as `${string}-${string}-${string}-${string}-${string}`
    )
    localStorage.setItem('token', 'test-token')
  })

  it('shows empty state when no messages', () => {
    render(<ChatInterface {...defaultProps} />)
    expect(screen.getByText(/Ask about your contracts/i)).toBeInTheDocument()
  })

  it('renders message input and send button', () => {
    render(<ChatInterface {...defaultProps} />)
    expect(screen.getByPlaceholderText(/ask a question/i)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /send/i })).toBeInTheDocument()
  })

  it('send button is disabled when input is empty', () => {
    render(<ChatInterface {...defaultProps} />)
    expect(screen.getByRole('button', { name: /send/i })).toBeDisabled()
  })

  it('send button enables when user types', async () => {
    render(<ChatInterface {...defaultProps} />)
    await userEvent.type(screen.getByPlaceholderText(/ask a question/i), 'Hello')
    expect(screen.getByRole('button', { name: /send/i })).not.toBeDisabled()
  })

  it('renders user message after sending', async () => {
    const mockResponse = new Response(
      new ReadableStream({
        start(controller) {
          controller.enqueue(new TextEncoder().encode(
            'data: {"type":"conversation_id","conversation_id":"conv-1"}\n\n' +
            'data: {"type":"token","content":"Hello"}\n\n' +
            'data: {"type":"done","sources":[]}\n\n'
          ))
          controller.close()
        },
      }),
      { status: 200, headers: { 'Content-Type': 'text/event-stream' } }
    )
    vi.mocked(fetch).mockResolvedValueOnce(mockResponse)

    render(<ChatInterface {...defaultProps} />)
    const input = screen.getByPlaceholderText(/ask a question/i)
    await userEvent.type(input, 'What is the contract about?')
    fireEvent.click(screen.getByRole('button', { name: /send/i }))

    await waitFor(() => {
      expect(screen.getByText('What is the contract about?')).toBeInTheDocument()
    })
  })

  it('shows error message when request fails', async () => {
    vi.mocked(fetch).mockRejectedValueOnce(new Error('Network error'))

    render(<ChatInterface {...defaultProps} />)
    const input = screen.getByPlaceholderText(/ask a question/i)
    await userEvent.type(input, 'Hello')
    fireEvent.click(screen.getByRole('button', { name: /send/i }))

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/Failed to send/i)
    })
  })
})
