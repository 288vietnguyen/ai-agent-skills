import { useState, FormEvent, useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { authService } from '@/services/auth'
import { useAuthStore } from '@/store/authStore'
import Banner from '@/components/Banner'
import styles from './LoginPage.module.css'
import { toast } from 'react-toastify'

export default function LoginPage() {
  const navigate = useNavigate()
  const { setToken, setUser, isAuthenticated } = useAuthStore()

  useEffect(() => {
    if (isAuthenticated()) navigate('/dashboard', { replace: true })
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const [username, setUsername] = useState('admin')
  const [password, setPassword] = useState('password')
  const [totpCode, setTotpCode] = useState('')
  const [showTotp, setShowTotp] = useState(false)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  // Forgot password modal
  const [showForgot, setShowForgot] = useState(false)
  const [forgotInput, setForgotInput] = useState('')
  const [forgotLoading, setForgotLoading] = useState(false)
  const [forgotSent, setForgotSent] = useState(false)
  const [forgotError, setForgotError] = useState('')

  const handleForgotSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!forgotInput.trim()) { setForgotError('Please enter your username or email.'); return }
    setForgotLoading(true)
    setForgotError('')
    try {
      await authService.requestPasswordReset(forgotInput.trim())
      setForgotSent(true)
    } catch {
      setForgotError('Failed to send request. Please try again.')
    } finally {
      setForgotLoading(false)
    }
  }

  const closeForgot = () => {
    setShowForgot(false)
    setForgotInput('')
    setForgotSent(false)
    setForgotError('')
  }

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    setLoading(true)

    try {
      const data = await authService.login({
        username,
        password,
        ...(showTotp && totpCode ? { totp_code: totpCode } : {}),
      })
      setToken(data.access_token)
      setUser(data.user)
      toast.success('Signed in successfully')
      navigate('/dashboard')
    } catch (err: unknown) {
      const status = (err as { response?: { status: number } })?.response?.status
      if (status === 422 && !showTotp) {
        setShowTotp(true)
        setError('2FA required. Enter your authenticator code.')
        toast.info('2FA required. Enter your authenticator code.')
      } else {
        const msg = (!status)
          ? 'Backend not reachable. Please check your connection and try again.'
          : 'Invalid credentials. Please try again.'
        setError(msg)
        toast.error(msg)
      }
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className={styles.root}>
      <Banner />

      <div className={styles.panels}>
      {/* Left panel — dark gradient */}
      <div className={styles.leftPanel}>
        <div className={styles.dotGrid} />
        <div className={styles.blob1} />
        <div className={styles.blob2} />

        <div className={styles.brandBlock}>
          <div className={styles.logoBox}>
            <span>MC</span>
          </div>
          <div>
            <div className={styles.brandName}>DSO</div>
            <div className={styles.brandSub}>MCP CONTROLLER</div>
          </div>
        </div>

        <div className={styles.heroText}>
          <h1>Supervisor AI<br />Command Center</h1>
          <p>Orchestrate agents, monitor tasks, and manage your<br />entire MCP infrastructure from one place.</p>
        </div>

        <div className={styles.accentBar} />

      </div>

      {/* Right panel — form */}
      <div className={styles.rightPanel}>
        <div className={styles.formCard}>
          <div className={styles.formHeader}>
            <h2>Welcome back</h2>
            <p>Sign in to your DSO account</p>
          </div>

          <form className={styles.form} onSubmit={handleSubmit} noValidate>
            <div className={styles.field}>
              <label htmlFor="username">Username</label>
              <input
                id="username"
                type="text"
                autoComplete="username"
                placeholder="Enter your username"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                required
                disabled={loading}
              />
            </div>

            <div className={styles.field}>
              <label htmlFor="password">
                Password
                <a
                  href="#"
                  className={styles.forgotLink}
                  onClick={(e) => { e.preventDefault(); setShowForgot(true) }}
                >
                  Forgot password?
                </a>
              </label>
              <input
                id="password"
                type="password"
                autoComplete="current-password"
                placeholder="Enter your password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                disabled={loading}
              />
            </div>

            {showTotp && (
              <div className={styles.field}>
                <label htmlFor="totp">Authenticator Code</label>
                <input
                  id="totp"
                  type="text"
                  inputMode="numeric"
                  placeholder="000000"
                  maxLength={6}
                  value={totpCode}
                  onChange={(e) => setTotpCode(e.target.value.replace(/\D/g, ''))}
                  disabled={loading}
                  autoFocus
                />
              </div>
            )}

            {error && <div className={styles.errorBox}>{error}</div>}

            <button type="submit" className={styles.submitBtn} disabled={loading}>
              {loading ? 'Signing in…' : 'Sign In'}
            </button>

            <div className={styles.ssoRow}>
              <span className={styles.ssoDivider}><span>or continue with</span></span>
              <div className={styles.ssoButtons}>
                <button type="button" className={styles.ssoBtn}>
                  <SsoIcon type="gitlab" /> GitLab SSO
                </button>
                <button type="button" className={styles.ssoBtn}>
                  <SsoIcon type="microsoft" /> Microsoft
                </button>
              </div>
            </div>
          </form>

          <p className={styles.footer}>
            DSO MCP Controller &copy; {new Date().getFullYear()} &middot; v1.0.0
          </p>
        </div>
      </div>
      </div>{/* end .panels */}

      {/* ── Forgot Password Modal ── */}
      {showForgot && (
        <div className={styles.modalOverlay} onClick={closeForgot}>
          <div className={styles.modalCard} onClick={(e) => e.stopPropagation()}>
            <div className={styles.modalHeader}>
              <h3>Reset Password</h3>
              <button className={styles.modalClose} onClick={closeForgot} aria-label="Close">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                  <line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/>
                </svg>
              </button>
            </div>

            {forgotSent ? (
              <div className={styles.forgotSuccess}>
                <svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="#16a34a" strokeWidth="2">
                  <circle cx="12" cy="12" r="10"/><polyline points="9,12 12,15 16,9"/>
                </svg>
                <p>Your request has been sent to an administrator. They will reset your password shortly.</p>
                <button className={styles.closeBtn} onClick={closeForgot}>Close</button>
              </div>
            ) : (
              <form onSubmit={handleForgotSubmit}>
                <p className={styles.forgotDesc}>
                  Enter your username or email address. Your request will be sent to an administrator.
                </p>
                <div className={styles.field}>
                  <label htmlFor="forgotInput">Username or Email</label>
                  <input
                    id="forgotInput"
                    type="text"
                    placeholder="Enter username or email"
                    value={forgotInput}
                    onChange={(e) => setForgotInput(e.target.value)}
                    autoFocus
                    disabled={forgotLoading}
                  />
                </div>
                {forgotError && <div className={styles.errorBox}>{forgotError}</div>}
                <div className={styles.modalActions}>
                  <button type="button" className={styles.cancelBtn} onClick={closeForgot} disabled={forgotLoading}>
                    Cancel
                  </button>
                  <button type="submit" className={styles.submitBtn} disabled={forgotLoading}>
                    {forgotLoading ? 'Sending…' : 'Send Request'}
                  </button>
                </div>
              </form>
            )}
          </div>
        </div>
      )}
    </div>
  )
}

function SsoIcon({ type }: { type: 'gitlab' | 'microsoft' }) {
  if (type === 'gitlab') {
    return (
      <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden>
        <path d="M8 14.4L4.4 8.8H11.6L8 14.4Z" fill="#FC6D26"/>
        <path d="M8 14.4L4.4 8.8H1.6L8 14.4Z" fill="#E24329"/>
        <path d="M1.6 8.8L0.8 6.4L1.6 8.8Z" fill="#FC6D26"/>
        <path d="M8 14.4L11.6 8.8H14.4L8 14.4Z" fill="#E24329"/>
        <path d="M14.4 8.8L15.2 6.4L14.4 8.8Z" fill="#FC6D26"/>
        <path d="M1.6 8.8L0.8 6.4C0.72 6.16 0.8 5.88 1 5.72L4 8.8H1.6Z" fill="#FC6D26"/>
        <path d="M14.4 8.8L15.2 6.4C15.28 6.16 15.2 5.88 15 5.72L12 8.8H14.4Z" fill="#FC6D26"/>
        <path d="M4 8.8L1 5.72L4 1.6L6.4 8.8H4Z" fill="#FC6D26"/>
        <path d="M12 8.8L15 5.72L12 1.6L9.6 8.8H12Z" fill="#FC6D26"/>
        <path d="M6.4 8.8L8 1.6L9.6 8.8H6.4Z" fill="#FCA326"/>
      </svg>
    )
  }
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden>
      <rect x="1" y="1" width="6.5" height="6.5" fill="#F25022"/>
      <rect x="8.5" y="1" width="6.5" height="6.5" fill="#7FBA00"/>
      <rect x="1" y="8.5" width="6.5" height="6.5" fill="#00A4EF"/>
      <rect x="8.5" y="8.5" width="6.5" height="6.5" fill="#FFB900"/>
    </svg>
  )
}
