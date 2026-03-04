import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { LoginForm } from './LoginForm'

const mockLogin = vi.fn()
const mockRegister = vi.fn()
const mockLogout = vi.fn()

vi.mock('../context/AuthContext', () => ({
  useAuth: () => ({
    user: null,
    login: mockLogin,
    register: mockRegister,
    logout: mockLogout,
  }),
}))

describe('LoginForm', () => {
  const onSwitch = vi.fn()

  beforeEach(() => {
    mockLogin.mockReset()
    onSwitch.mockReset()
  })

  it('renders email and password fields', () => {
    render(<LoginForm onSwitchToRegister={onSwitch} />)
    expect(screen.getByLabelText(/email/i)).toBeInTheDocument()
    expect(screen.getByLabelText(/password/i)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /sign in/i })).toBeInTheDocument()
  })

  it('shows validation error when fields are empty', async () => {
    render(<LoginForm onSwitchToRegister={onSwitch} />)
    fireEvent.click(screen.getByRole('button', { name: /sign in/i }))
    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/required/i)
    })
    expect(mockLogin).not.toHaveBeenCalled()
  })

  it('calls login with email and password on submit', async () => {
    mockLogin.mockResolvedValueOnce(undefined)
    render(<LoginForm onSwitchToRegister={onSwitch} />)

    await userEvent.type(screen.getByLabelText(/email/i), 'user@example.com')
    await userEvent.type(screen.getByLabelText(/password/i), 'password123')
    fireEvent.click(screen.getByRole('button', { name: /sign in/i }))

    await waitFor(() => {
      expect(mockLogin).toHaveBeenCalledWith('user@example.com', 'password123')
    })
  })

  it('shows error message on login failure', async () => {
    mockLogin.mockRejectedValueOnce({
      response: { data: { detail: 'Invalid credentials' } },
    })
    render(<LoginForm onSwitchToRegister={onSwitch} />)

    await userEvent.type(screen.getByLabelText(/email/i), 'user@example.com')
    await userEvent.type(screen.getByLabelText(/password/i), 'wrongpassword')
    fireEvent.click(screen.getByRole('button', { name: /sign in/i }))

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent('Invalid credentials')
    })
  })

  it('shows loading state while submitting', async () => {
    mockLogin.mockImplementation(() => new Promise(() => {}))
    render(<LoginForm onSwitchToRegister={onSwitch} />)

    await userEvent.type(screen.getByLabelText(/email/i), 'user@example.com')
    await userEvent.type(screen.getByLabelText(/password/i), 'password123')
    fireEvent.click(screen.getByRole('button', { name: /sign in/i }))

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /signing in/i })).toBeDisabled()
    })
  })

  it('calls onSwitchToRegister when register link is clicked', () => {
    render(<LoginForm onSwitchToRegister={onSwitch} />)
    fireEvent.click(screen.getByRole('button', { name: /register/i }))
    expect(onSwitch).toHaveBeenCalledOnce()
  })
})
