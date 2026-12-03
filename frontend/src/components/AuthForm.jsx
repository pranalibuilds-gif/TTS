import { useState } from 'react'
import { ApiError } from '../api/client'
import { useAuth } from '../context/useAuth'

export default function AuthForm() {
  const { login, register } = useAuth()
  const [mode, setMode] = useState('login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function handleSubmit(event) {
    event.preventDefault()
    setError('')
    setBusy(true)
    try {
      if (mode === 'register') await register(email.trim(), password)
      else await login(email.trim(), password)
    } catch (requestError) {
      setError(
        requestError instanceof ApiError
          ? requestError.message
          : 'Something went wrong. Please try again.',
      )
    } finally {
      setBusy(false)
    }
  }

  function changeMode(nextMode) {
    setMode(nextMode)
    setError('')
  }

  return (
    <section className="auth-card" aria-labelledby="auth-title">
      <div className="auth-tabs" role="tablist" aria-label="Account action">
        <button
          className={mode === 'login' ? 'auth-tab active' : 'auth-tab'}
          onClick={() => changeMode('login')}
          role="tab"
          aria-selected={mode === 'login'}
          type="button"
        >
          Sign in
        </button>
        <button
          className={mode === 'register' ? 'auth-tab active' : 'auth-tab'}
          onClick={() => changeMode('register')}
          role="tab"
          aria-selected={mode === 'register'}
          type="button"
        >
          Create account
        </button>
      </div>
      <div className="auth-copy">
        <span className="eyebrow">YOUR PERSONAL READING STUDIO</span>
        <h1 id="auth-title">{mode === 'login' ? 'Welcome back.' : 'Make room for sound.'}</h1>
        <p>
          {mode === 'login'
            ? 'Sign in to pick up where your words left off.'
            : 'Create an account to save and replay your speech.'}
        </p>
      </div>
      <form className="auth-form" onSubmit={handleSubmit}>
        <label htmlFor="email">Email address</label>
        <input
          autoComplete="email"
          id="email"
          name="email"
          onChange={(event) => setEmail(event.target.value)}
          placeholder="you@example.com"
          required
          type="email"
          value={email}
        />
        <label htmlFor="password">Password</label>
        <input
          autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
          id="password"
          minLength={mode === 'register' ? 8 : undefined}
          name="password"
          onChange={(event) => setPassword(event.target.value)}
          placeholder={mode === 'register' ? 'At least 8 characters' : 'Your password'}
          required
          type="password"
          value={password}
        />
        {error && (
          <p className="form-error" role="alert">
            {error}
          </p>
        )}
        <button className="button button-primary auth-submit" disabled={busy} type="submit">
          {busy ? 'Please wait…' : mode === 'login' ? 'Sign in' : 'Create account'}
          {!busy && <span aria-hidden="true">→</span>}
        </button>
      </form>
      <p className="privacy-note">
        <span aria-hidden="true">◈</span> Your session stays in memory and ends when you close or
        reload this tab.
      </p>
    </section>
  )
}
