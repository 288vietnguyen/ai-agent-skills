import { useEffect, useState, useCallback } from 'react'
import { toast } from 'react-toastify'
import { userService, User } from '@/services/userService'
import { roleService, Role } from '@/services/roleService'
import { useAuthStore } from '@/store/authStore'
import { usePermissionStore } from '@/store/permissionStore'
import styles from './UserControlPage.module.css'

// ── Avatar colour palette ──────────────────────────────────────────────────
const AVATAR_PALETTE: [string, string][] = [
  ['#DBEAFE', '#1D4ED8'], ['#D1FAE5', '#065F46'], ['#FEF3C7', '#92400E'],
  ['#FCE7F3', '#9D174D'], ['#F3E8FF', '#7C3AED'], ['#FEE2E2', '#DC2626'],
  ['#E0F2FE', '#0369A1'], ['#ECFCCB', '#3F6212'],
]
function avatarColor(initials: string): [string, string] {
  let h = 0
  for (const c of initials) h = c.charCodeAt(0) + h * 31
  return AVATAR_PALETTE[Math.abs(h) % AVATAR_PALETTE.length]
}

// ── Role badge colour ──────────────────────────────────────────────────────
function roleBadge(name?: string | null, hex?: string | null): { bg: string; color: string } {
  const n = (name ?? '').toLowerCase()
  if (n.includes('super') || n.includes('admin')) return { bg: '#EDE9FE', color: '#6D28D9' }
  if (n.includes('supervisor'))                   return { bg: '#DBEAFE', color: '#1D4ED8' }
  if (n.includes('operator'))                     return { bg: '#FEF3C7', color: '#92400E' }
  if (n.includes('viewer'))                       return { bg: '#F3F4F6', color: '#374151' }
  if (hex) return { bg: `${hex}20`, color: hex }
  return { bg: '#F3F4F6', color: '#374151' }
}

// ── Status config ──────────────────────────────────────────────────────────
const STATUS_CFG: Record<string, { bg: string; dot: string; color: string; label: string }> = {
  active:      { bg: '#ECFDF5', dot: '#10B981', color: '#047857', label: 'Active' },
  blocked:     { bg: '#FEE2E2', dot: '#EF4444', color: '#DC2626', label: 'Blocked' },
  pending:     { bg: '#FFFBEB', dot: '#F59E0B', color: '#92400E', label: 'Pending' },
  deactivated: { bg: '#F1F5F9', dot: '#94A3B8', color: '#475569', label: 'Deactivated' },
}

// ── Last-login formatter ───────────────────────────────────────────────────
function fmtLogin(iso?: string | null): string {
  if (!iso) return 'Never'
  const d = new Date(iso)
  const days = Math.floor((Date.now() - d.getTime()) / 86_400_000)
  if (days === 0) return `Today ${d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}`
  if (days === 1) return `Yesterday ${d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}`
  if (days < 7)  return `${days} days ago`
  return d.toLocaleDateString([], { month: 'short', day: 'numeric' })
}


// ── Component ──────────────────────────────────────────────────────────────
export default function UserControlPage() {
  const currentUserId = useAuthStore((s) => s.user?.id)
  const hasPermission = usePermissionStore((s) => s.has)
  const canView   = hasPermission('user_control', 'view')
  const canUpdate = hasPermission('user_control', 'update')
  const canAdmin  = hasPermission('user_control', 'admin')
  const [users,        setUsers]        = useState<User[]>([])
  const [roles,        setRoles]        = useState<Role[]>([])
  const [search,       setSearch]       = useState('')
  const [roleFilter,   setRoleFilter]   = useState('all')
  const [statusFilter, setStatusFilter] = useState('all')
  const [loading,      setLoading]      = useState(true)
  const [showAdd,      setShowAdd]      = useState(false)
  const [editUser,     setEditUser]     = useState<User | null>(null)
  const [resetUser, setResetUser] = useState<User | null>(null)

  const load = useCallback(() => {
    setLoading(true)
    Promise.all([
      userService.list({
        search:  search  || undefined,
        role_id: roleFilter   !== 'all' ? roleFilter   : undefined,
        status:  statusFilter !== 'all' ? statusFilter : undefined,
      }),
      roleService.list(),
    ])
      .then(([u, r]) => { setUsers(u); setRoles(r) })
      .catch(() => {})
      .finally(() => setLoading(false))
  }, [search, roleFilter, statusFilter])

  useEffect(() => { load() }, [load])

  const handleBlock = async (user: User) => {
    const next = user.status === 'blocked' ? 'active' : 'blocked'
    try {
      await userService.update(user.id, { status: next })
      setUsers((p) => p.map((u) => u.id === user.id ? { ...u, status: next } : u))
      toast.success(next === 'blocked' ? `${user.full_name} has been blocked.` : `${user.full_name} has been unblocked.`)
    } catch {
      toast.error('Failed to update user status.')
    }
  }

  const handleDelete = async (id: string) => {
    if (!confirm('Permanently delete this user? This cannot be undone.')) return
    try {
      await userService.delete(id)
      setUsers((p) => p.filter((u) => u.id !== id))
      toast.success('User deleted successfully.')
    } catch {
      toast.error('Failed to delete user.')
    }
  }

  if (!canView) {
    return (
      <div className={styles.root}>
        <div className={styles.stateCell} style={{ padding: '60px 0', textAlign: 'center' }}>
          <p style={{ fontSize: 15, color: 'var(--color-text-muted)' }}>
            You do not have permission to access User Control.
          </p>
        </div>
      </div>
    )
  }

  return (
    <div className={styles.root}>
      {/* ── Page header ── */}
      <div className={styles.pageHeader}>
        <div>
          <p className={styles.breadcrumb}>Admin  ›  User Control</p>
          <h1 className={styles.pageTitle}>User Control</h1>
        </div>
        {canAdmin && <button className={styles.addBtn} onClick={() => setShowAdd(true)}>+ Add User</button>}
      </div>

      {/* ── Filter bar ── */}
      <div className={styles.filterBar}>
        <input
          className={styles.searchInput}
          placeholder="🔍  Search users..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <select className={styles.filterSelect} value={roleFilter} onChange={(e) => setRoleFilter(e.target.value)}>
          <option value="all">Role: All</option>
          {roles.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
        </select>
        <select className={styles.filterSelect} value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
          <option value="all">Status: All</option>
          <option value="active">Active</option>
          <option value="pending">Pending</option>
          <option value="blocked">Blocked</option>
          <option value="deactivated">Deactivated</option>
        </select>
        <span className={styles.totalCount}>{users.length} users total</span>
      </div>

      {/* ── Table card ── */}
      <div className={styles.tableCard}>
        <table className={styles.table}>
          <thead>
            <tr>
              <th>User</th>
              <th>Email</th>
              <th>Role</th>
              <th>Status</th>
              <th>Last Login</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {loading && (
              <tr><td colSpan={6} className={styles.stateCell}>Loading…</td></tr>
            )}
            {!loading && users.map((user) => {
              const isBlocked  = user.status === 'blocked'
              const isYou      = user.id === currentUserId
              const [abg, atx] = avatarColor(user.avatar_initials)
              const rb         = roleBadge(user.role_name, user.role_color)
              const sc         = STATUS_CFG[user.status] ?? STATUS_CFG.deactivated
              return (
                <tr
                  key={user.id}
                  className={`${styles.row} ${isBlocked ? styles.rowBlocked : ''}`}
                >
                  {/* USER */}
                  <td>
                    <div className={styles.userCell}>
                      <span
                        className={`${styles.avatar} ${isYou ? styles.avatarYou : ''}`}
                        style={{ background: abg, color: atx }}
                      >
                        {user.avatar_initials}
                      </span>
                      <div>
                        <div className={styles.fullName}>
                          {user.full_name}
                          {isYou && <span className={styles.youTag}>· you</span>}
                        </div>
                        <div className={styles.userCode}>ID: {user.user_code}</div>
                      </div>
                    </div>
                  </td>

                  {/* EMAIL */}
                  <td className={styles.emailCell}>{user.email}</td>

                  {/* ROLE */}
                  <td>
                    <span className={styles.roleBadge} style={{ background: rb.bg, color: rb.color }}>
                      {user.role_name ?? '—'}
                    </span>
                  </td>

                  {/* STATUS */}
                  <td>
                    <span className={styles.statusBadge} style={{ background: sc.bg, color: sc.color }}>
                      <span className={styles.statusDot} style={{ background: sc.dot }} />
                      {sc.label}
                    </span>
                  </td>

                  {/* LAST LOGIN */}
                  <td className={styles.loginCell}>{fmtLogin(user.last_login_at)}</td>

                  {/* ACTIONS */}
                  <td>
                    <div className={styles.actions}>
                      {canAdmin && (
                        <button
                          className={styles.iconBtn}
                          title="Reset password"
                          onClick={() => setResetUser(user)}
                        >🔑</button>
                      )}
                      {canUpdate &&  (
                        <button
                          className={styles.iconBtn}
                          style={{ color: isBlocked ? '#DC2626' : '#94A3B8', fontSize: 14 }}
                          onClick={() => handleBlock(user)}
                          title={isBlocked ? 'Unblock user' : 'Block user'}
                          disabled={user.status === 'deactivated' || user.username === 'admin' || isYou}
                        >⊘</button>
                      )}
                      {canUpdate && (
                        <button
                          className={styles.editBtn}
                          onClick={() => setEditUser(user)}
                          disabled={user.username === 'admin' || isYou}
                          title={user.username === 'admin' ? 'Cannot edit default admin' : isYou ? 'Cannot edit your own account' : undefined}
                        >Edit</button>
                      )}
                      {canAdmin && (
                        <button
                          className={styles.deleteBtn}
                          onClick={() => handleDelete(user.id)}
                          disabled={user.username === 'admin' || isYou}
                          title={user.username === 'admin' ? 'Cannot delete default admin' : isYou ? 'Cannot delete your own account' : undefined}
                        >Delete</button>
                      )}
                    </div>
                  </td>
                </tr>
              )
            })}
            {!loading && users.length === 0 && (
              <tr><td colSpan={6} className={styles.stateCell}>No users found.</td></tr>
            )}
          </tbody>
        </table>
      </div>

      {/* ── Add User modal ── */}
      {showAdd && (
        <AddUserModal
          roles={roles}
          onClose={() => setShowAdd(false)}
          onCreated={(u) => {
            setShowAdd(false)
            toast.success(`User "${u.full_name}" created successfully.`)
            load()
          }}
        />
      )}

      {/* ── Reset Password modal ── */}
      {resetUser && (
        <ResetPasswordModal
          user={resetUser}
          onClose={() => setResetUser(null)}
          onSuccess={() => {
            setResetUser(null)
            toast.success('Password reset successfully.')
          }}
        />
      )}

      {/* ── Edit User modal ── */}
      {editUser && (
        <EditUserModal
          user={editUser}
          roles={roles}
          onClose={() => setEditUser(null)}
          onUpdated={(u) => {
            setEditUser(null)
            toast.success(`"${u.full_name}" updated successfully.`)
            load()
          }}
        />
      )}
    </div>
  )
}



// ── Reset Password Modal ──────────────────────────────────────────────────

function ResetPasswordModal({ user, onClose, onSuccess }: { user: User; onClose: () => void; onSuccess: () => void }) {
  const [newPassword,     setNewPassword]     = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [showNew,         setShowNew]         = useState(false)
  const [showConfirm,     setShowConfirm]     = useState(false)
  const [saving,          setSaving]          = useState(false)
  const [error,           setError]           = useState('')

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    if (newPassword.length < 8) { setError('Password must be at least 8 characters.'); return }
    if (newPassword !== confirmPassword) { setError('Passwords do not match.'); return }
    setSaving(true)
    try {
      await userService.resetPassword(user.id, newPassword)
      onSuccess()
    } catch {
      setError('Failed to reset password. Please try again.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className={styles.modalOverlay} onClick={onClose}>
      <div className={styles.modal} onClick={(e) => e.stopPropagation()}>
        <div className={styles.modalHeader}>
          <span className={styles.modalTitle}>Reset Password</span>
          <button className={styles.closeBtn} onClick={onClose}>✕</button>
        </div>
        <form className={styles.modalBody} onSubmit={handleSubmit}>
          <p className={styles.resetSubtitle}>
            Setting a new password for <strong>{user.full_name}</strong> ({user.username}).
            The user will need to log in with the new password.
          </p>
          <div className={styles.modalGrid}>
            <div className={styles.fieldGroup}>
              <label className={styles.fieldLabel}>New Password *</label>
              <div className={styles.passwordWrap}>
                <input
                  className={styles.modalInput}
                  type={showNew ? 'text' : 'password'}
                  placeholder="Min 8 characters"
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  required
                />
                <button type="button" className={styles.eyeBtn} onClick={() => setShowNew((v) => !v)}>
                  {showNew ? '🙈' : '👁'}
                </button>
              </div>
            </div>
            <div className={styles.fieldGroup}>
              <label className={styles.fieldLabel}>Confirm Password *</label>
              <div className={styles.passwordWrap}>
                <input
                  className={styles.modalInput}
                  type={showConfirm ? 'text' : 'password'}
                  placeholder="Re-enter password"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  required
                />
                <button type="button" className={styles.eyeBtn} onClick={() => setShowConfirm((v) => !v)}>
                  {showConfirm ? '🙈' : '👁'}
                </button>
              </div>
            </div>
          </div>
          {error && <p className={styles.resetError}>{error}</p>}
          <div className={styles.modalFooter}>
            <button type="button" className={styles.cancelBtn} onClick={onClose}>Cancel</button>
            <button type="submit" className={styles.submitBtn} disabled={saving}>
              {saving ? 'Resetting…' : 'Reset Password'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

// ── Edit User Modal ───────────────────────────────────────────────────────

function EditUserModal({ user, roles, onClose, onUpdated }: {
  user: User
  roles: Role[]
  onClose: () => void
  onUpdated: (u: User) => void
}) {
  const [form, setForm] = useState({
    full_name:      user.full_name,
    email:          user.email,
    role_id:        user.role_id ?? '',
    status:         user.status,
    timezone:       user.timezone,
    is_2fa_enabled: user.is_2fa_enabled,
  })
  const [saving, setSaving] = useState(false)
  const set = (f: string) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
    setForm((p) => ({ ...p, [f]: e.target.value }))

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setSaving(true)
    try {
      const updated = await userService.update(user.id, {
        full_name:      form.full_name,
        email:          form.email,
        role_id:        form.role_id || null,
        status:         form.status,
        timezone:       form.timezone,
        is_2fa_enabled: form.is_2fa_enabled,
      })
      onUpdated(updated)
    } catch { toast.error('Failed to update user. Please try again.') }
    finally { setSaving(false) }
  }

  return (
    <div className={styles.modalOverlay} onClick={onClose}>
      <div className={styles.modal} onClick={(e) => e.stopPropagation()}>
        <div className={styles.modalHeader}>
          <span className={styles.modalTitle}>Edit User</span>
          <button className={styles.closeBtn} onClick={onClose}>✕</button>
        </div>
        <form className={styles.modalBody} onSubmit={handleSubmit}>
          <div className={styles.modalGrid}>
            <div className={styles.fieldGroup}>
              <label className={styles.fieldLabel}>Username</label>
              <input className={styles.modalInput} value={user.username} disabled style={{ opacity: 0.5 }} />
            </div>
            <div className={styles.fieldGroup}>
              <label className={styles.fieldLabel}>Full Name *</label>
              <input className={styles.modalInput} placeholder="Full name" value={form.full_name} onChange={set('full_name')} required />
            </div>
            <div className={styles.fieldGroup}>
              <label className={styles.fieldLabel}>Email *</label>
              <input className={styles.modalInput} type="email" placeholder="user@example.com" value={form.email} onChange={set('email')} required />
            </div>
            <div className={styles.fieldGroup}>
              <label className={styles.fieldLabel}>Role</label>
              <select className={styles.modalInput} value={form.role_id} onChange={set('role_id')}>
                <option value="">No role</option>
                {roles.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
              </select>
            </div>
            <div className={styles.fieldGroup}>
              <label className={styles.fieldLabel}>Status</label>
              <select className={styles.modalInput} value={form.status} onChange={set('status')}>
                <option value="active">Active</option>
                <option value="pending">Pending</option>
                <option value="blocked">Blocked</option>
                <option value="deactivated">Deactivated</option>
              </select>
            </div>
            <div className={styles.fieldGroup}>
              <label className={styles.fieldLabel}>Timezone</label>
              <select className={styles.modalInput} value={form.timezone} onChange={set('timezone')}>
                <option value="UTC">UTC</option>
                <option value="America/New_York">America/New_York</option>
                <option value="America/Los_Angeles">America/Los_Angeles</option>
                <option value="America/Chicago">America/Chicago</option>
                <option value="Europe/London">Europe/London</option>
                <option value="Europe/Paris">Europe/Paris</option>
                <option value="Asia/Tokyo">Asia/Tokyo</option>
                <option value="Asia/Singapore">Asia/Singapore</option>
                <option value="Asia/Ho_Chi_Minh">Asia/Ho_Chi_Minh</option>
                <option value="Australia/Sydney">Australia/Sydney</option>
              </select>
            </div>
            <div className={styles.fieldGroup} style={{ flexDirection: 'row', alignItems: 'center', gap: 10 }}>
              <label className={styles.fieldLabel} style={{ marginBottom: 0 }}>2FA Enabled</label>
              <input
                type="checkbox"
                checked={form.is_2fa_enabled}
                onChange={(e) => setForm((p) => ({ ...p, is_2fa_enabled: e.target.checked }))}
                style={{ width: 16, height: 16, cursor: 'pointer' }}
              />
            </div>
          </div>
          <div className={styles.modalFooter}>
            <button type="button" className={styles.cancelBtn} onClick={onClose}>Cancel</button>
            <button type="submit" className={styles.submitBtn} disabled={saving}>
              {saving ? 'Saving…' : 'Save Changes'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

// ── Add User Modal ────────────────────────────────────────────────────────

function AddUserModal({ roles, onClose, onCreated }: {
  roles: Role[]
  onClose: () => void
  onCreated: (u: User) => void
}) {
  const [form, setForm] = useState({ username: '', full_name: '', email: '', password: '', role_id: '', status: 'active' })
  const [saving, setSaving] = useState(false)
  const set = (f: string) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
    setForm((p) => ({ ...p, [f]: e.target.value }))

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setSaving(true)
    try {
      const u = await userService.create({ ...form, role_id: form.role_id || undefined })
      onCreated(u)
    } catch { toast.error('Failed to create user. Please try again.') }
    finally { setSaving(false) }
  }

  return (
    <div className={styles.modalOverlay} onClick={onClose}>
      <div className={styles.modal} onClick={(e) => e.stopPropagation()}>
        <div className={styles.modalHeader}>
          <span className={styles.modalTitle}>Add User</span>
          <button className={styles.closeBtn} onClick={onClose}>✕</button>
        </div>
        <form className={styles.modalBody} onSubmit={handleSubmit}>
          <div className={styles.modalGrid}>
            <div className={styles.fieldGroup}>
              <label className={styles.fieldLabel}>Username *</label>
              <input className={styles.modalInput} placeholder="username" value={form.username} onChange={set('username')} required />
            </div>
            <div className={styles.fieldGroup}>
              <label className={styles.fieldLabel}>Full Name *</label>
              <input className={styles.modalInput} placeholder="Full name" value={form.full_name} onChange={set('full_name')} required />
            </div>
            <div className={styles.fieldGroup}>
              <label className={styles.fieldLabel}>Email *</label>
              <input className={styles.modalInput} type="email" placeholder="user@example.com" value={form.email} onChange={set('email')} required />
            </div>
            <div className={styles.fieldGroup}>
              <label className={styles.fieldLabel}>Password *</label>
              <input className={styles.modalInput} type="password" placeholder="Password" value={form.password} onChange={set('password')} required />
            </div>
            <div className={styles.fieldGroup}>
              <label className={styles.fieldLabel}>Role</label>
              <select className={styles.modalInput} value={form.role_id} onChange={set('role_id')}>
                <option value="">No role</option>
                {roles.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
              </select>
            </div>
            <div className={styles.fieldGroup}>
              <label className={styles.fieldLabel}>Status</label>
              <select className={styles.modalInput} value={form.status} onChange={set('status')}>
                <option value="active">Active</option>
                <option value="pending">Pending</option>
              </select>
            </div>
          </div>
          <div className={styles.modalFooter}>
            <button type="button" className={styles.cancelBtn} onClick={onClose}>Cancel</button>
            <button type="submit" className={styles.submitBtn} disabled={saving}>
              {saving ? 'Creating…' : 'Create User'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
