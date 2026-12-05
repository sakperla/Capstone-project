import { useState } from 'react'
import type { FormEvent } from 'react'
import { Activity, AlertCircle, Eye, EyeOff, LoaderCircle, LockKeyhole } from 'lucide-react'
import { ApiError } from './api'
import { useAuth } from './auth-context'

export default function LoginPage() {
  const { login } = useAuth()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [visible, setVisible] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (loading) return
    setLoading(true)
    setError('')
    try {
      await login(username.trim(), password)
      setPassword('')
    } catch (failure) {
      setPassword('')
      setVisible(false)
      setError(failure instanceof ApiError && (failure.status === 401 || failure.status === 422)
        ? 'Unable to sign in. Check your credentials and try again.'
        : 'Unable to sign in right now. Please try again.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <main className="login-page">
      <div className="login-layout">
        <section className="login-intro" aria-labelledby="login-welcome">
          <div className="login-brand"><span className="login-brand-icon"><Activity size={25} /></span><span>NetPulse<small>NETWORK MONITOR</small></span></div>
          <div className="login-intro-copy"><span className="login-kicker">NETWORK INTELLIGENCE</span><h1 id="login-welcome">A clearer view of your network.</h1><p>Monitor your inventory, device health, and alerts in one place.</p></div>
          <p className="login-footnote"><LockKeyhole size={15} /> Your network workspace</p>
        </section>
        <section className="login-card" aria-labelledby="login-title">
          <div className="login-card-icon"><LockKeyhole size={22} /></div>
          <h2 id="login-title">Welcome back</h2>
          <p>Sign in to access your NetPulse dashboard.</p>
          <form onSubmit={submit} aria-busy={loading}>
            <label htmlFor="login-username">Username</label>
            <input id="login-username" autoComplete="username" value={username} onChange={(event) => setUsername(event.target.value)} required maxLength={128} disabled={loading} />
            <label htmlFor="login-password">Password</label>
            <div className="password-control"><input id="login-password" type={visible ? 'text' : 'password'} autoComplete="current-password" value={password} onChange={(event) => setPassword(event.target.value)} required maxLength={1024} disabled={loading} /><button type="button" onClick={() => setVisible(!visible)} aria-label={visible ? 'Hide password' : 'Show password'} aria-pressed={visible} disabled={loading}>{visible ? <EyeOff size={19} /> : <Eye size={19} />}</button></div>
            {error && <div className="login-error" role="alert"><AlertCircle size={18} /><span>{error}</span></div>}
            <button type="submit" className="login-submit" disabled={loading}>{loading && <LoaderCircle className="spin" size={17} />}{loading ? 'Signing in...' : 'Sign in'}</button>
          </form>
          <p className="login-help">Contact your administrator if you need access.</p>
        </section>
      </div>
    </main>
  )
}
