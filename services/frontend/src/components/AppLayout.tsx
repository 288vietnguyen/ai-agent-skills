import { useState, useRef, useEffect } from 'react'
import { Outlet, useLocation, useNavigate, Link } from 'react-router-dom'
import Sidebar from './Sidebar'
import { useAuthStore } from '@/store/authStore'
import { usePermissionStore } from '@/store/permissionStore'
import { useNotificationStore } from '@/store/notificationStore'
import { authService } from '@/services/auth'
import styles from './AppLayout.module.css'

const breadcrumbMap: Record<string, string[]> = {
  '/dashboard': ['Main', 'Dashboard'],
  '/tasks': ['Main', 'Task Queue'],
  '/processes': ['Main', 'Process Monitor'],
  '/agents': ['Main', 'Agents'],
  '/notifications': ['Main', 'Notifications'],
  '/settings/general': ['Settings', 'General'],
  '/settings/mcp': ['Settings', 'MCP Servers'],
  '/admin/users': ['Admin', 'User Control'],
  '/admin/roles': ['Admin', 'Role Permission'],
  '/profile':     ['Settings', 'Users', 'Profile'],
}

const pageTitles: Record<string, string> = {
  '/dashboard': 'Dashboard',
  '/tasks': 'Task Queue',
  '/processes': 'Process Monitor',
  '/agents': 'Agents',
  '/notifications': 'Notifications Center',
  '/settings/general': 'General Settings',
  '/settings/mcp': 'MCP Servers',
  '/admin/users': 'User Control',
  '/admin/roles': 'Role Permission',
  '/profile':     'User Information',
}

export default function AppLayout() {
  const { pathname } = useLocation()
  const crumbs = breadcrumbMap[pathname] ?? ['Main']
  const title = pageTitles[pathname] ?? 'DSO MCP Controller'
  const loadPermissions = usePermissionStore((s) => s.load)
  const permissionsLoaded = usePermissionStore((s) => s.loaded)

  useEffect(() => {
    if (!permissionsLoaded) loadPermissions()
  }, [loadPermissions, permissionsLoaded])

  return (
    <div className={styles.root}>
      <Sidebar />

      <div className={styles.main}>
        {/* Topbar */}
        <header className={styles.topbar}>
          <div className={styles.topbarLeft}>
            <p className={styles.breadcrumb}>{crumbs.join('  ›  ')}</p>
            <h1 className={styles.pageTitle}>{title}</h1>
          </div>
          <div className={styles.topbarRight}>
            <NotificationBell />
            <UserMenu />
          </div>
        </header>

        {/* Page content */}
        <main className={styles.content}>
          <Outlet />
        </main>
      </div>
    </div>
  )
}

function UserMenu() {
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  const navigate = useNavigate()
  const { user, logout } = useAuthStore()
  const clearPermissions  = usePermissionStore((s) => s.clear)

  useEffect(() => {
    const handler = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', handler)
    return () => document.removeEventListener('mousedown', handler)
  }, [])

  const handleLogout = async () => {
    await authService.logout()
    clearPermissions()
    logout()
    navigate('/login')
  }

  return (
    <div className={styles.userMenuWrap} ref={ref}>
      <button className={styles.userMenuBtn} onClick={() => setOpen((v) => !v)} title="User settings">
        <span className={styles.userAvatar}>{user?.avatar_initials ?? 'U'}</span>
        <span className={styles.userMenuName}>{user?.full_name ?? 'User'}</span>
        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
          <polyline points="6,9 12,15 18,9" />
        </svg>
      </button>

      {open && (
        <div className={styles.userDropdown}>
          <div className={styles.userDropdownHeader}>
            <span className={styles.userDropdownAvatar}>{user?.avatar_initials ?? 'U'}</span>
            <div>
              <div className={styles.userDropdownName}>{user?.full_name ?? 'User'}</div>
              <div className={styles.userDropdownRole}>{user?.role ?? '—'}</div>
            </div>
          </div>
          <div className={styles.userDropdownDivider} />
          <button className={styles.userDropdownItem} onClick={() => { navigate('/profile'); setOpen(false) }}>
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><circle cx="12" cy="8" r="4"/><path d="M4 20c0-4 3.6-7 8-7s8 3 8 7"/></svg>
            My Profile
          </button>
          <div className={styles.userDropdownDivider} />
          <button className={`${styles.userDropdownItem} ${styles.userDropdownItemDanger}`} onClick={handleLogout}>
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M9 21H5a2 2 0 01-2-2V5a2 2 0 012-2h4"/><polyline points="16,17 21,12 16,7"/><line x1="21" y1="12" x2="9" y2="12"/></svg>
            Sign out
          </button>
        </div>
      )}
    </div>
  )
}

function NotificationBell() {
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  const token = useAuthStore((s) => s.token)
  const { notifications, unreadCount, fetch, markRead, markAllRead, connect, disconnect } =
    useNotificationStore()

  useEffect(() => {
    fetch()
    if (token) connect(token)
    return () => disconnect()
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const handler = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', handler)
    return () => document.removeEventListener('mousedown', handler)
  }, [])

  const handleMarkAllRead = async () => {
    await markAllRead()
  }

  const typeIcon: Record<string, string> = {
    password_reset_request: '🔑',
  }

  return (
    <div className={styles.notifWrap} ref={ref}>
      <button className={styles.notifBtn} title="Notifications" onClick={() => setOpen((v) => !v)}>
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
          <path d="M18 8A6 6 0 006 8c0 7-3 9-3 9h18s-3-2-3-9"/>
          <path d="M13.73 21a2 2 0 01-3.46 0"/>
        </svg>
        {unreadCount > 0 && (
          <span className={styles.notifBadge}>{unreadCount > 99 ? '99+' : unreadCount}</span>
        )}
      </button>

      {open && (
        <div className={styles.notifDropdown}>
          <div className={styles.notifDropdownHeader}>
            <span>Notifications</span>
            {unreadCount > 0 && (
              <button className={styles.notifMarkAll} onClick={handleMarkAllRead}>
                Mark all read
              </button>
            )}
          </div>

          <div className={styles.notifList}>
            {notifications.length === 0 ? (
              <div className={styles.notifEmpty}>No notifications</div>
            ) : (
              notifications.slice(0, 8).map((n) => (
                <div
                  key={n.id}
                  className={`${styles.notifItem} ${!n.is_read ? styles.notifItemUnread : ''}`}
                  onClick={() => { if (!n.is_read) markRead(n.id) }}
                >
                  <span className={styles.notifItemIcon}>{typeIcon[n.type] ?? '🔔'}</span>
                  <div className={styles.notifItemBody}>
                    <div className={styles.notifItemTitle}>{n.title}</div>
                    <div className={styles.notifItemMsg}>{n.message}</div>
                    <div className={styles.notifItemTime}>
                      {new Date(n.created_at).toLocaleString()}
                    </div>
                  </div>
                  {!n.is_read && <span className={styles.notifDot} />}
                </div>
              ))
            )}
          </div>
          <div className={styles.notifFooter}>
            <Link to="/notifications" className={styles.notifViewAll} onClick={() => setOpen(false)}>
              View all notifications →
            </Link>
          </div>
        </div>
      )}
    </div>
  )
}
