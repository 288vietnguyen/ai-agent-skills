import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { toast } from 'react-toastify'
import { useAuthStore } from '@/store/authStore'
import { userService, User } from '@/services/userService'
import { tokenService, AccessToken } from '@/services/tokenService'
import styles from './UserInfoPage.module.css'

const ALL_SERVICES = ['Gitlab', 'TFE', 'Atlassian', 'Jenkins', 'Vault'] as const
type Service = typeof ALL_SERVICES[number]

export default function UserInfoPage() {
  const navigate = useNavigate()
  const authUser = useAuthStore((s) => s.user)
  const isSuperAdmin = authUser?.role === 'Super Admin'

  const [user,       setUser]       = useState<User | null>(null)
  const [loading,    setLoading]    = useState(true)
  const [saving,     setSaving]     = useState(false)
  const [tokens,     setTokens]     = useState<AccessToken[]>([])
  const [revealed,   setRevealed]   = useState<Record<string, string>>({})
  const [revealing,  setRevealing]  = useState<Record<string, boolean>>({})

  const [form,  setForm]  = useState({ full_name: '', email: '' })
  const [dirty, setDirty] = useState(false)

  // Token modal
  const [modal, setModal] = useState<{ service: Service | ''; token_value: string; open: boolean }>({
    service: '', token_value: '', open: false,
  })
  const [modalSaving, setModalSaving] = useState(false)

  // Change-password modal
  const [pwModal, setPwModal] = useState(false)
  const [pwForm, setPwForm]   = useState({ current: '', next: '', confirm: '' })
  const [pwError, setPwError] = useState('')
  const [pwSaving, setPwSaving] = useState(false)
  const [pwShow, setPwShow]   = useState({ current: false, next: false, confirm: false })

  useEffect(() => {
    if (!authUser?.id) { setLoading(false); return }
    Promise.all([
      userService.getMe(),
      tokenService.list(),
    ])
      .then(([u, toks]) => {
        setUser(u)
        setForm({ full_name: u.full_name, email: u.email })
        setTokens(toks)
      })
      .catch(() => {})
      .finally(() => setLoading(false))
  }, [authUser?.id])

  const set = (field: string) => (e: React.ChangeEvent<HTMLInputElement>) => {
    setForm((p) => ({ ...p, [field]: e.target.value }))
    setDirty(true)
  }

  const handleSave = async () => {
    if (!user) return
    setSaving(true)
    try {
      const updated = await userService.updateMe({ full_name: form.full_name, email: form.email })
      setUser(updated)
      setDirty(false)
      toast.success('Profile updated successfully.')
    } catch { toast.error('Failed to save changes.') }
    finally { setSaving(false) }
  }

  const handleCancel = () => {
    if (user) setForm({ full_name: user.full_name, email: user.email })
    setDirty(false)
  }

  const handleCopy = (text: string, label = 'Copied to clipboard') =>
    navigator.clipboard.writeText(text).then(() => toast.success(label)).catch(() => toast.error('Failed to copy.'))

  const handleReveal = async (service: string) => {
    if (revealed[service]) {
      setRevealed((p) => { const n = { ...p }; delete n[service]; return n })
      return
    }
    setRevealing((p) => ({ ...p, [service]: true }))
    try {
      const val = await tokenService.reveal(service)
      setRevealed((p) => ({ ...p, [service]: val }))
    } catch { toast.error('Could not reveal token.') }
    finally { setRevealing((p) => ({ ...p, [service]: false })) }
  }

  const handleRemove = async (service: string) => {
    if (!confirm(`Remove ${service} token?`)) return
    try {
      await tokenService.remove(service)
      setTokens((p) => p.filter((t) => t.service !== service))
      setRevealed((p) => { const n = { ...p }; delete n[service]; return n })
      toast.success(`${service} token removed.`)
    } catch { toast.error('Failed to remove token.') }
  }

  const openModal = (service?: Service, existing?: AccessToken) => {
    setModal({ service: service ?? '', token_value: '', open: true })
    if (existing) setModal({ service: service!, token_value: '', open: true })
  }

  const handleModalSave = async () => {
    if (!modal.service || !modal.token_value.trim()) return
    setModalSaving(true)
    try {
      const saved = await tokenService.upsert(modal.service as Service, modal.token_value)
      setTokens((p) => {
        const filtered = p.filter((t) => t.service !== modal.service)
        return [...filtered, saved].sort((a, b) => a.service.localeCompare(b.service))
      })
      setRevealed((p) => { const n = { ...p }; delete n[modal.service]; return n })
      setModal({ service: '', token_value: '', open: false })
      toast.success(`${modal.service} token saved.`)
    } catch { toast.error('Failed to save token.') }
    finally { setModalSaving(false) }
  }

  const handleChangePassword = async () => {
    setPwError('')
    if (!pwForm.current) { setPwError('Current password is required.'); return }
    if (pwForm.next.length < 8) { setPwError('New password must be at least 8 characters.'); return }
    if (pwForm.next !== pwForm.confirm) { setPwError('Passwords do not match.'); return }
    setPwSaving(true)
    try {
      await userService.changeMyPassword(pwForm.current, pwForm.next)
      setPwModal(false)
      setPwForm({ current: '', next: '', confirm: '' })
      toast.success('Password changed successfully.')
    } catch (e: any) {
      const detail = e?.response?.data?.detail
      setPwError(typeof detail === 'string' ? detail : 'Failed to change password.')
    } finally { setPwSaving(false) }
  }

  const usedServices = new Set(tokens.map((t) => t.service))
  const availableServices = ALL_SERVICES.filter((s) => !usedServices.has(s))

  if (loading) return <div className={styles.loading}>Loading…</div>
  if (!user)   return <div className={styles.loading}>User not found.</div>

  const statusCfg = {
    active:  { bg: '#ECFDF5', dot: '#10B981', color: '#065F46', label: 'Active' },
    blocked: { bg: '#FEE2E2', dot: '#EF4444', color: '#DC2626', label: 'Blocked' },
    pending: { bg: '#FFFBEB', dot: '#F59E0B', color: '#92400E', label: 'Pending' },
  }[user.status] ?? { bg: '#F1F5F9', dot: '#94A3B8', color: '#475569', label: user.status }

  return (
    <div className={styles.root}>
      {/* ── Page header ── */}
      <div className={styles.pageHeader}>
        <div>
          <p className={styles.breadcrumb}>Settings  ›  Profile</p>
          <h1 className={styles.pageTitle}>User Information</h1>
        </div>
        <div className={styles.headerActions}>
          {isSuperAdmin && (
            <button className={styles.cancelBtn} onClick={() => { handleCancel(); navigate(-1) }}>Cancel</button>
          )}
          {isSuperAdmin && (
            <button className={styles.saveBtn} onClick={handleSave} disabled={saving || !dirty}>
              {saving ? 'Saving…' : 'Save Changes'}
            </button>
          )}
        </div>
      </div>

      <div className={styles.layout}>
        {/* ── Left profile card ── */}
        <div className={styles.profileCard}>
          <div className={styles.avatarWrap}>
            <div className={styles.avatarCircle}>{user.avatar_initials}</div>
            <button className={styles.avatarEditBtn} title="Change avatar">✎</button>
          </div>

          <div className={styles.profileName}>{user.full_name}</div>
          <div className={styles.profileRole}>{user.role_name ?? '—'}</div>

          <div className={styles.profileBadges}>
            <span className={styles.statusBadge} style={{ background: statusCfg.bg, color: statusCfg.color }}>
              <span className={styles.statusDot} style={{ background: statusCfg.dot }} />
              {statusCfg.label}
            </span>
            {user.is_2fa_enabled && <span className={styles.twofaBadge}>2FA ON</span>}
          </div>

          <div className={styles.profileDivider} />

          <div className={styles.profileMeta}>
            <div className={styles.metaItem}>
              <span className={styles.metaLabel}>MEMBER SINCE</span>
              <span className={styles.metaValue}>{user.member_since ?? '—'}</span>
            </div>
            <div className={styles.metaItem}>
              <span className={styles.metaLabel}>LAST LOGIN</span>
              <span className={styles.metaValue}>{fmtLogin(user.last_login_at)}</span>
            </div>
            <div className={styles.metaItem}>
              <span className={styles.metaLabel}>TIMEZONE</span>
              <span className={styles.metaValue}>{user.timezone || 'UTC'}</span>
            </div>
          </div>

          <div className={styles.profileDivider} />

          <div className={styles.dangerZoneLabel}>Danger Zone</div>
          <button className={styles.resetPasswordBtn} onClick={() => { setPwForm({ current: '', next: '', confirm: '' }); setPwError(''); setPwModal(true) }}>
            Change Password
          </button>
        </div>

        {/* ── Right content ── */}
        <div className={styles.rightCol}>
          {/* Profile Information */}
          <div className={styles.section}>
            <div className={styles.sectionHeader}>
              <span className={styles.sectionTitle}>Profile Information</span>
              <span className={styles.sectionSub}>Basic identity used across the platform</span>
            </div>

            <div className={styles.fields}>
              <div className={styles.field}>
                <label className={styles.fieldLabel}>Full Name</label>
                <div className={styles.inputWrap}>
                  <input
                    className={`${styles.textInput}${!isSuperAdmin ? ` ${styles.textInputReadonly}` : ''}`}
                    value={form.full_name}
                    onChange={set('full_name')}
                    readOnly={!isSuperAdmin}
                  />
                </div>
              </div>

              <div className={styles.field}>
                <label className={styles.fieldLabel}>Email Address</label>
                <div className={styles.inputWrap}>
                  <span className={styles.inputIcon}>✉</span>
                  <input
                    className={`${styles.textInput} ${styles.textInputIcon}${!isSuperAdmin ? ` ${styles.textInputReadonly}` : ''}`}
                    value={form.email}
                    onChange={set('email')}
                    type="email"
                    readOnly={!isSuperAdmin}
                  />
                  {user.email_verified && (
                    <span className={styles.verifiedBadge}>
                      <span className={styles.verifiedDot} />Verified
                    </span>
                  )}
                </div>
              </div>

              <div className={styles.field}>
                <label className={styles.fieldLabel}>User ID</label>
                <div className={styles.inputWrap}>
                  <input className={`${styles.textInput} ${styles.textInputReadonly}`} value={user.user_code} readOnly />
                  <button className={styles.copyBtn} onClick={() => handleCopy(user.user_code, 'User ID copied.')}>Copy</button>
                </div>
              </div>
            </div>
          </div>

          <div className={styles.sectionDivider} />

          {/* Access Tokens */}
          <div className={styles.section}>
            <div className={styles.sectionHeader}>
              <span className={styles.sectionTitle}>Access Tokens</span>
              <span className={styles.sectionSub}>Credentials used by agents to connect external services. Stored encrypted.</span>
            </div>

            <div className={styles.tokenTable}>
              <div className={styles.tokenHead}>
                <span className={styles.tokenColService}>Service</span>
                <span className={styles.tokenColToken}>Token</span>
                <span className={styles.tokenColActions}>Actions</span>
              </div>

              {tokens.length === 0 && (
                <div className={styles.tokenEmpty}>No tokens configured yet.</div>
              )}

              {tokens.map((tok) => {
                const isRevealed = !!revealed[tok.service]
                const isLoading  = !!revealing[tok.service]
                return (
                  <div key={tok.service} className={styles.tokenRow}>
                    <div className={styles.tokenService}>
                      <span className={styles.tokenIcon} style={{ background: tok.iconBg, color: tok.iconColor }}>
                        {tok.initials}
                      </span>
                      <div>
                        <div className={styles.tokenName}>{tok.label}</div>
                        <div className={styles.tokenDesc}>{tok.description}</div>
                      </div>
                    </div>

                    <div className={styles.tokenValue}>
                      <span className={styles.tokenMasked}>
                        {isRevealed ? revealed[tok.service] : tok.masked}
                      </span>
                      <button
                        className={styles.tokenEye}
                        onClick={() => handleReveal(tok.service)}
                        disabled={isLoading}
                        title={isRevealed ? 'Hide' : 'Reveal'}
                      >{isLoading ? '…' : isRevealed ? '🙈' : '👁'}</button>
                    </div>

                    <div className={styles.tokenActions}>
                      <button
                        className={styles.copyTokenBtn}
                        onClick={() => handleCopy(revealed[tok.service] || tok.masked, `${tok.label} token copied.`)}
                      >Copy</button>
                      <button
                        className={styles.rotateBtn}
                        onClick={() => openModal(tok.service as Service, tok)}
                      >↺ Rotate</button>
                      <button
                        className={styles.removeTokenBtn}
                        onClick={() => handleRemove(tok.service)}
                      >✕</button>
                    </div>
                  </div>
                )
              })}

              {availableServices.length > 0 && (
                <div className={styles.addTokenRow}>
                  <button className={styles.addTokenBtn} onClick={() => openModal()}>+ Add Token</button>
                </div>
              )}
            </div>
          </div>

          {/* Security notice */}
          <div className={styles.securityNotice}>
            <div className={styles.noticeTitle}>⚠  Security Notice</div>
            <div className={styles.noticeText}>
              Tokens are encrypted at rest using AES-256. They are never displayed in full after saving.
            </div>
            <div className={styles.noticeText} style={{ color: '#B45309', marginTop: 4 }}>
              Rotate tokens regularly and revoke any that may have been compromised.
            </div>
          </div>
        </div>
      </div>

      {/* ── Change Password Modal ── */}
      {pwModal && (
        <div className={styles.modalOverlay} onClick={() => setPwModal(false)}>
          <div className={styles.modal} onClick={(e) => e.stopPropagation()}>
            <div className={styles.modalTitle}>Change Password</div>

            {pwError && <div className={styles.pwError}>{pwError}</div>}

            {(['current', 'next', 'confirm'] as const).map((key) => (
              <div key={key} className={styles.modalField}>
                <label className={styles.fieldLabel}>
                  {key === 'current' ? 'Current Password' : key === 'next' ? 'New Password' : 'Confirm New Password'}
                </label>
                <div className={styles.pwInputWrap}>
                  <input
                    className={styles.textInput}
                    type={pwShow[key] ? 'text' : 'password'}
                    placeholder={key === 'current' ? 'Enter current password' : key === 'next' ? 'At least 8 characters' : 'Repeat new password'}
                    value={pwForm[key]}
                    onChange={(e) => setPwForm((p) => ({ ...p, [key]: e.target.value }))}
                    autoFocus={key === 'current'}
                    style={{ paddingRight: 36, width: '100%' }}
                  />
                  <button
                    className={styles.pwEyeBtn}
                    type="button"
                    onClick={() => setPwShow((p) => ({ ...p, [key]: !p[key] }))}
                    tabIndex={-1}
                  >{pwShow[key] ? '🙈' : '👁'}</button>
                </div>
              </div>
            ))}

            <div className={styles.modalActions}>
              <button className={styles.cancelBtn} onClick={() => setPwModal(false)}>Cancel</button>
              <button
                className={styles.saveBtn}
                onClick={handleChangePassword}
                disabled={pwSaving}
              >{pwSaving ? 'Saving…' : 'Change Password'}</button>
            </div>
          </div>
        </div>
      )}

      {/* ── Token Modal ── */}
      {modal.open && (
        <div className={styles.modalOverlay} onClick={() => setModal((p) => ({ ...p, open: false }))}>
          <div className={styles.modal} onClick={(e) => e.stopPropagation()}>
            <div className={styles.modalTitle}>
              {usedServices.has(modal.service) ? `Rotate ${modal.service} Token` : 'Add Access Token'}
            </div>

            {!usedServices.has(modal.service) && (
              <div className={styles.modalField}>
                <label className={styles.fieldLabel}>Service</label>
                <select
                  className={styles.modalSelect}
                  value={modal.service}
                  onChange={(e) => setModal((p) => ({ ...p, service: e.target.value as Service }))}
                >
                  <option value="">Select a service…</option>
                  {availableServices.map((s) => (
                    <option key={s} value={s}>{s}</option>
                  ))}
                </select>
              </div>
            )}

            <div className={styles.modalField}>
              <label className={styles.fieldLabel}>Token Value</label>
              <input
                className={styles.textInput}
                type="password"
                placeholder="Paste token here…"
                value={modal.token_value}
                onChange={(e) => setModal((p) => ({ ...p, token_value: e.target.value }))}
                autoFocus
              />
            </div>

            <div className={styles.modalActions}>
              <button className={styles.cancelBtn} onClick={() => setModal((p) => ({ ...p, open: false }))}>
                Cancel
              </button>
              <button
                className={styles.saveBtn}
                onClick={handleModalSave}
                disabled={modalSaving || !modal.service || !modal.token_value.trim()}
              >
                {modalSaving ? 'Saving…' : 'Save Token'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

function fmtLogin(iso?: string | null): string {
  if (!iso) return 'Never'
  const d = new Date(iso)
  const days = Math.floor((Date.now() - d.getTime()) / 86_400_000)
  if (days === 0) return `Today, ${d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}`
  if (days === 1) return `Yesterday, ${d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}`
  if (days < 7)  return `${days} days ago`
  return d.toLocaleDateString([], { month: 'short', day: 'numeric', year: 'numeric' })
}
