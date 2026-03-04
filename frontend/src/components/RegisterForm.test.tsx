import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { RegisterForm } from './RegisterForm'

const mockRegister = vi.fn()

vi.mock('../context/AuthContext', () => ({
  useAuth: () => ({
    user: null,
    login: vi.fn(),
    register: mockRegister,
    logout: vi.fn(),
  }),
}))

describe('RegisterForm', () => {
  const onSwitch = vi.fn()

  beforeEach(() => {
    mockRegister.mockReset()
    onSwitch.mockReset()
  })

  it('renders all fields', () => {
    render(<RegisterForm onSwitchToLogin={onSwitch} />)
    expect(screen.getByLabelText(/^email/i)).toBeInTheDocument()
    expect(screen.getByLabelText(/^password/i)).toBeInTheDocument()
    expect(screen.getByLabelText(/confirm/i)).toBeInTheDocument()
  })

  it('shows error when fields are empty', async () => {
    render(<RegisterForm onSwitchToLogin={onSwitch} />)
    fireEvent.click(screen.getByRole('button', { name: /create account/i }))
    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/required/i)
    })
  })

  it('shows error when passwords do not match', async () => {
    render(<RegisterForm onSwitchToLogin={onSwitch} />)
    await userEvent.type(screen.getByLabelText(/^email/i), 'user@example.com')
    await userEvent.type(screen.getByLabelText(/^password/i), 'password123')
    await userEvent.type(screen.getByLabelText(/confirm/i), 'different123')
    fireEvent.click(screen.getByRole('button', { name: /create account/i }))
    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/do not match/i)
    })
    expect(mockRegister).not.toHaveBeenCalled()
  })

  it('shows error when password is too short', async () => {
    render(<RegisterForm onSwitchToLogin={onSwitch} />)
    await userEvent.type(screen.getByLabelText(/^email/i), 'user@example.com')
    await userEvent.type(screen.getByLabelText(/^password/i), 'short')
    await userEvent.type(screen.getByLabelText(/confirm/i), 'short')
    fireEvent.click(screen.getByRole('button', { name: /create account/i }))
    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/8 characters/i)
    })
  })

  it('calls register with email and password on valid submit', async () => {
    mockRegister.mockResolvedValueOnce(undefined)
    render(<RegisterForm onSwitchToLogin={onSwitch} />)
    await userEvent.type(screen.getByLabelText(/^email/i), 'user@example.com')
    await userEvent.type(screen.getByLabelText(/^password/i), 'password123')
    await userEvent.type(screen.getByLabelText(/confirm/i), 'password123')
    fireEvent.click(screen.getByRole('button', { name: /create account/i }))
    await waitFor(() => {
      expect(mockRegister).toHaveBeenCalledWith('user@example.com', 'password123')
    })
  })

  it('shows API error message on failure', async () => {
    mockRegister.mockRejectedValueOnce({
      response: { data: { detail: 'Email already registered' } },
    })
    render(<RegisterForm onSwitchToLogin={onSwitch} />)
    await userEvent.type(screen.getByLabelText(/^email/i), 'existing@example.com')
    await userEvent.type(screen.getByLabelText(/^password/i), 'password123')
    await userEvent.type(screen.getByLabelText(/confirm/i), 'password123')
    fireEvent.click(screen.getByRole('button', { name: /create account/i }))
    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent('Email already registered')
    })
  })

  it('switches to login view', () => {
    render(<RegisterForm onSwitchToLogin={onSwitch} />)
    fireEvent.click(screen.getByRole('button', { name: /sign in/i }))
    expect(onSwitch).toHaveBeenCalledOnce()
  })
})
