import { useState } from 'react'
import { NavLink, useLocation, useNavigate } from 'react-router-dom'
import { useAuthStore } from '@/store/authStore'
import { usePermissionStore } from '@/store/permissionStore'
import { useNotificationStore } from '@/store/notificationStore'
import { authService } from '@/services/auth'
import styles from './Sidebar.module.css'

interface NavItem {
  label: string
  path: string
  perm?: [string, string]
}

const mainNavBase: NavItem[] = [
  { label: 'Dashboard',       path: '/dashboard' },
  { label: 'Task Queue',      path: '/tasks' },
  { label: 'Process Monitor', path: '/processes' },
  { label: 'Notifications',   path: '/notifications', perm: ['notifications', 'view'] as [string, string] },
  { label: 'Agents',          path: '/agents' },
]

const settingsNav: NavItem[] = [
  { label: 'General',     path: '/settings/general', perm: ['general_settings', 'view'] },
  { label: 'MCP Servers', path: '/settings/mcp',     perm: ['mcp_servers',      'view'] },
]

const adminNav: NavItem[] = [
  { label: 'Users', path: '/admin/users', perm: ['user_control',    'view'] },
  { label: 'Roles', path: '/admin/roles', perm: ['role_permission', 'view'] },
]

export default function Sidebar() {
  const navigate = useNavigate()
  const { user, logout } = useAuthStore()
  const has = usePermissionStore((s) => s.has)
  const unreadCount = useNotificationStore((s) => s.unreadCount)

  const visibleMain     = mainNavBase.filter((i)  => !i.perm || has(i.perm[0], i.perm[1]))
  const visibleSettings = settingsNav.filter((i) => !i.perm || has(i.perm[0], i.perm[1]))
  const visibleAdmin    = adminNav.filter((i)    => !i.perm || has(i.perm[0], i.perm[1]))

  const handleLogout = async () => {
    await authService.logout()
    logout()
  }

  return (
    <aside className={styles.sidebar}>
      {/* Brand */}
      <div className={styles.brand}>
        <div className={styles.logoBox}>MC</div>
        <div>
          <div className={styles.brandName}>DevSecOps</div>
          <div className={styles.brandSub}>MCP CONTROLLER</div>
        </div>
      </div>

      <nav className={styles.nav}>
        {/* Main */}
        <span className={styles.sectionLabel}>MAIN</span>
        {visibleMain.map((item) => (
          <NavLink key={item.path} to={item.path} className={navClass}>
            {item.label}
            {item.path === '/notifications' && unreadCount > 0 && (
              <span className={styles.navBadge}>{unreadCount > 99 ? '99+' : unreadCount}</span>
            )}
          </NavLink>
        ))}

        <div className={styles.divider} />

        {/* Settings — only shown if user has access to at least one item */}
        {visibleSettings.length > 0 && (
          <>
            <span className={styles.sectionLabel}>SETTINGS</span>
            {visibleSettings.map((item) => (
              <NavLink key={item.path} to={item.path} className={navClass}>
                {item.label}
              </NavLink>
            ))}
          </>
        )}

        {/* Admin collapsible — only shown if user has access to at least one item */}
        {visibleAdmin.length > 0 && (
          visibleAdmin.map((item) => (
            <NavLink key={item.path} to={item.path} className={navClass}>
              {item.label}
            </NavLink>
          ))
        )}
      </nav>

      {/* User footer */}
      <div className={styles.userFooter}>
        <button className={styles.avatar} onClick={() => navigate('/profile')} title="My profile">
          {user?.avatar_initials ?? 'U'}
        </button>
        <div className={styles.userInfo} style={{ cursor: 'pointer' }} onClick={() => navigate('/profile')}>
          <span className={styles.userName}>{user?.full_name ?? 'User'}</span>
          <span className={styles.userRole}>{user?.role ?? '—'}</span>
        </div>
        <button className={styles.logoutBtn} onClick={handleLogout} title="Sign out">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <path d="M9 21H5a2 2 0 01-2-2V5a2 2 0 012-2h4"/>
            <polyline points="16,17 21,12 16,7"/>
            <line x1="21" y1="12" x2="9" y2="12"/>
          </svg>
        </button>
      </div>
    </aside>
  )
}

function navClass({ isActive }: { isActive: boolean }) {
  return isActive ? `${styles.navItem} ${styles.navItemActive}` : styles.navItem
}
