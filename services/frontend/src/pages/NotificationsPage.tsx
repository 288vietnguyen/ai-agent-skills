import { useEffect, useMemo, useState } from 'react'
import { useNotificationStore } from '@/store/notificationStore'
import { Notification } from '@/services/notificationService'
import styles from './NotificationsPage.module.css'

type Tab = 'all' | 'unread' | 'critical' | 'mentions' | 'resolved'

const SEV_MAP: Record<string, string> = {
  critical: 'critical',
  error: 'error',
  warning: 'warning',
  success: 'success',
  resolved: 'success',
  deploy: 'deploy',
  deployment: 'deploy',
  mention: 'info',
  password_reset_request: 'info',
}

function getSeverity(type?: string | null): string {
  return SEV_MAP[type ?? ''] ?? 'info'
}

function formatRelative(iso: string): string {
  const diff = Date.now() - new Date(iso).getTime()
  const m = Math.floor(diff / 60000)
  if (m < 1) return 'just now'
  if (m < 60) return `${m}m ago`
  const h = Math.floor(m / 60)
  if (h < 24) return `${h}h ago`
  return new Date(iso).toLocaleDateString()
}

function formatDayLabel(iso: string): string {
  const d = new Date(iso)
  const today = new Date()
  const yesterday = new Date(today)
  yesterday.setDate(today.getDate() - 1)

  const isSameDay = (a: Date, b: Date) =>
    a.getFullYear() === b.getFullYear() &&
    a.getMonth() === b.getMonth() &&
    a.getDate() === b.getDate()

  if (isSameDay(d, today)) return `TODAY · ${d.toLocaleDateString('en-US', { month: 'short', day: 'numeric' }).toUpperCase()}`
  if (isSameDay(d, yesterday)) return `YESTERDAY · ${d.toLocaleDateString('en-US', { month: 'short', day: 'numeric' }).toUpperCase()}`
  return d.toLocaleDateString('en-US', { weekday: 'long', month: 'short', day: 'numeric' }).toUpperCase()
}

function dayKey(iso: string): string {
  return new Date(iso).toDateString()
}

// ── SVG Icons ─────────────────────────────────────────────────

function IconBell() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/>
      <path d="M10 21a2 2 0 0 0 4 0"/>
    </svg>
  )
}
function IconAlert() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <path d="M12 9v4"/><path d="M12 17h.01"/>
      <path d="M10.3 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.7 3.86a2 2 0 0 0-3.4 0Z"/>
    </svg>
  )
}
function IconXCircle() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <circle cx="12" cy="12" r="10"/><path d="m15 9-6 6"/><path d="m9 9 6 6"/>
    </svg>
  )
}
function IconInfo() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <circle cx="12" cy="12" r="10"/><path d="M12 16v-4"/><path d="M12 8h.01"/>
    </svg>
  )
}
function IconCheck() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <path d="M20 6 9 17l-5-5"/>
    </svg>
  )
}
function IconRocket() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <path d="M4.5 16.5c-1.5 1.26-2 5-2 5s3.74-.5 5-2a2.12 2.12 0 1 0-3-3Z"/>
      <path d="M12 15c-3-3-3-8 1-12 4 1 7 4 8 8-4 4-9 4-12 1Z"/>
    </svg>
  )
}
function IconMore() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/><circle cx="5" cy="12" r="1"/>
    </svg>
  )
}
function IconSearch() {
  return (
    <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <circle cx="11" cy="11" r="7"/><path d="m21 21-4.3-4.3"/>
    </svg>
  )
}
function IconFilter() {
  return (
    <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M22 3H2l8 9v7l4 2v-9l8-9Z"/>
    </svg>
  )
}

// ── Severity helpers ──────────────────────────────────────────

function SevIcon({ sev }: { sev: string }) {
  const cls = `${styles.sev} ${
    sev === 'critical' ? styles.sevCritical :
    sev === 'error'    ? styles.sevError    :
    sev === 'warning'  ? styles.sevWarning  :
    sev === 'success'  ? styles.sevSuccess  :
    sev === 'deploy'   ? styles.sevDeploy   :
    styles.sevInfo
  }`
  const icon =
    sev === 'critical' || sev === 'warning' ? <IconAlert /> :
    sev === 'error'    ? <IconXCircle /> :
    sev === 'success'  ? <IconCheck />   :
    sev === 'deploy'   ? <IconRocket />  :
    <IconInfo />

  return <div className={cls}>{icon}</div>
}

function SevTag({ sev }: { sev: string }) {
  const cls = `${styles.sevTag} ${
    sev === 'critical' ? styles.tagCritical :
    sev === 'error'    ? styles.tagError    :
    sev === 'warning'  ? styles.tagWarning  :
    sev === 'success'  ? styles.tagSuccess  :
    sev === 'deploy'   ? styles.tagDeploy   :
    styles.tagInfo
  }`
  const label =
    sev === 'success' ? 'Resolved' :
    sev.charAt(0).toUpperCase() + sev.slice(1)
  return <span className={cls}>{label}</span>
}

// ── Notification Row ──────────────────────────────────────────

function NotifRow({ n, onAck }: { n: Notification; onAck: (id: string) => void }) {
  const sev = getSeverity(n.type)
  return (
    <div
      className={`${styles.row} ${!n.is_read ? styles.rowUnread : ''}`}
      onClick={() => { if (!n.is_read) onAck(n.id) }}
    >
      <div className={`${styles.unreadDot} ${n.is_read ? styles.unreadDotHidden : ''}`} />
      <SevIcon sev={sev} />

      <div className={styles.body}>
        <div className={styles.topLine}>
          <SevTag sev={sev} />
          {n.type && <span className={styles.typePill}>{n.type}</span>}
          <span className={`${styles.rowTitle} ${n.is_read ? styles.rowTitleRead : ''}`}>
            {n.title}
          </span>
        </div>
        {n.message && <div className={styles.rowDesc}>{n.message}</div>}
        <div className={styles.rowMeta}>
          <span>{formatRelative(n.created_at)}</span>
        </div>
      </div>

      <div className={styles.actions} onClick={(e) => e.stopPropagation()}>
        {!n.is_read && (
          <button
            className={`${styles.rowBtn} ${styles.rowBtnAck}`}
            onClick={() => onAck(n.id)}
          >
            <IconCheck /> Acknowledge
          </button>
        )}
      </div>
    </div>
  )
}

// ── Main Page ─────────────────────────────────────────────────

const PAGE_SIZE = 20

export default function NotificationsPage() {
  const { notifications, unreadCount, stats, fetch, fetchStats, markRead, markAllRead } =
    useNotificationStore()

  const [activeTab, setActiveTab] = useState<Tab>('all')
  const [search, setSearch] = useState('')
  const [sevFilter, setSevFilter] = useState<string>('all')
  const [page, setPage] = useState(1)

  useEffect(() => {
    fetch()
    fetchStats()
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  // ── Filtering ──────────────────────────────────────────────
  const filtered = useMemo(() => {
    return notifications.filter((n) => {
      const sev = getSeverity(n.type)

      if (activeTab === 'unread' && n.is_read) return false
      if (activeTab === 'critical' && sev !== 'critical' && sev !== 'error') return false
      if (activeTab === 'mentions' && n.type !== 'mention' && n.type !== 'password_reset_request') return false
      if (activeTab === 'resolved' && sev !== 'success' ) return false

      if (sevFilter !== 'all' && sev !== sevFilter) return false 

      if (search) {
        const q = search.toLowerCase()
        return (
          (n.title ?? '').toLowerCase().includes(q) ||
          (n.message ?? '').toLowerCase().includes(q) ||
          (n.type ?? '').toLowerCase().includes(q)
        )
      }
      return true
    })
  }, [notifications, activeTab, search, sevFilter])

  // ── Tab counts ──────────────────────────────────────────────
  const tabCounts = useMemo(() => ({
    all:      notifications.length,
    unread:   notifications.filter((n) => !n.is_read).length,
    critical: notifications.filter((n) => {
      const s = getSeverity(n.type); return s === 'critical' || s === 'error'
    }).length,
    mentions: notifications.filter(
      (n) => n.type === 'mention' || n.type === 'password_reset_request'
    ).length,
    resolved: notifications.filter((n) => getSeverity(n.type) === 'success').length,
  }), [notifications])

  // ── Pagination ──────────────────────────────────────────────
  const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE))
  const paginated = filtered.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE)

  // Group by day
  const grouped = useMemo(() => {
    const groups: { day: string; label: string; items: Notification[] }[] = []
    for (const n of paginated) {
      const dk = dayKey(n.created_at)
      const last = groups[groups.length - 1]
      if (last && last.day === dk) {
        last.items.push(n)
      } else {
        groups.push({ day: dk, label: formatDayLabel(n.created_at), items: [n] })
      }
    }
    return groups
  }, [paginated])

  const handleTabChange = (t: Tab) => { setActiveTab(t); setPage(1) }
  const handleSearch = (v: string) => { setSearch(v); setPage(1) }
  const handleSevFilter = (v: string) => { setSevFilter(v); setPage(1) }

  const tabs: { key: Tab; label: string }[] = [
    { key: 'all',      label: 'All'      },
    { key: 'unread',   label: 'Unread'   },
    { key: 'critical', label: 'Critical' },
    { key: 'mentions', label: 'Mentions' },
    { key: 'resolved', label: 'Resolved' },
  ]

  const sevOptions = ['all', 'critical', 'error', 'warning', 'info', 'success', 'deploy']

  return (
    <div className={styles.page}>

      {/* ── KPI Strip ────────────────────────────────────────── */}
      <div className={styles.kpis}>
        <div className={`${styles.kpi} ${styles.kpiBlue}`}>
          <div className={styles.kpiGlyph}><IconBell /></div>
          <div className={styles.kpiLabel}>Total (last 24h)</div>
          <div className={styles.kpiNum}>{stats?.total_24h ?? '—'}</div>
        </div>
        <div className={`${styles.kpi} ${styles.kpiRed}`}>
          <div className={styles.kpiGlyph}><IconAlert /></div>
          <div className={styles.kpiLabel}>Critical</div>
          <div className={styles.kpiNum}>{stats?.critical ?? tabCounts.critical}</div>
        </div>
        <div className={`${styles.kpi} ${styles.kpiAmber}`}>
          <div className={styles.kpiGlyph}><IconBell /></div>
          <div className={styles.kpiLabel}>Unread</div>
          <div className={styles.kpiNum}>{unreadCount}</div>
          <div className={styles.kpiDelta}>{unreadCount > 0 ? `${unreadCount} pending` : 'all clear'}</div>
        </div>
        <div className={`${styles.kpi} ${styles.kpiGreen}`}>
          <div className={styles.kpiGlyph}><IconCheck /></div>
          <div className={styles.kpiLabel}>Acknowledged</div>
          <div className={styles.kpiNum}>{stats?.acknowledged_pct ?? 100}%</div>
        </div>
      </div>

      {/* ── Toolbar ──────────────────────────────────────────── */}
      <div className={styles.toolbar}>
        <div className={styles.searchField}>
          <IconSearch />
          <input
            placeholder="Search notifications, types, messages…"
            value={search}
            onChange={(e) => handleSearch(e.target.value)}
          />
        </div>

        <div
          className={`${styles.filterField} ${sevFilter !== 'all' ? styles.active : ''}`}
          onClick={() => {
            const next = sevOptions[(sevOptions.indexOf(sevFilter) + 1) % sevOptions.length]
            handleSevFilter(next)
          }}
        >
          <IconFilter />
          Severity: {sevFilter === 'all' ? 'All' : sevFilter.charAt(0).toUpperCase() + sevFilter.slice(1)}
          <span className={styles.caret}>▾</span>
        </div>

        <div className={styles.spacer} />

        {unreadCount > 0 && (
          <button className={styles.markAllBtn} onClick={markAllRead}>
            <IconCheck /> Mark all read
          </button>
        )}

        <span className={styles.countLbl}>
          Showing {filtered.length} of {notifications.length}
        </span>
      </div>

      {/* ── Notification List ─────────────────────────────────── */}
      <div className={styles.card}>

        {/* Tabs header */}
        <div className={styles.cardHead}>
          <div className={styles.tabs}>
            {tabs.map(({ key, label }) => (
              <button
                key={key}
                className={`${styles.tab} ${activeTab === key ? styles.tabActive : ''}`}
                onClick={() => handleTabChange(key)}
              >
                {label}
                <span className={styles.tabCount}>{tabCounts[key]}</span>
              </button>
            ))}
          </div>
          <div style={{ flex: 1 }} />
        </div>

        {/* Rows */}
        {grouped.length === 0 ? (
          <div className={styles.empty}>
            <div className={styles.emptyIcon}>🔔</div>
            No notifications
            {(search || sevFilter !== 'all' || activeTab !== 'all') && ' matching your filters'}
          </div>
        ) : (
          grouped.map(({ day, label, items }) => (
            <div key={day}>
              <div className={styles.daySep}>
                {label}
                <span className={styles.daySepCount}>· {items.length} event{items.length !== 1 ? 's' : ''}</span>
              </div>
              {items.map((n) => (
                <NotifRow key={n.id} n={n} onAck={markRead} />
              ))}
            </div>
          ))
        )}

        {/* Pagination */}
        {totalPages > 1 && (
          <div className={styles.listFoot}>
            <span className={styles.countLbl}>
              {filtered.length} notification{filtered.length !== 1 ? 's' : ''}
            </span>
            <div className={styles.pagination}>
              <button
                className={styles.pageBtn}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                disabled={page === 1}
              >
                ‹
              </button>
              {Array.from({ length: Math.min(totalPages, 7) }, (_, i) => {
                const p = i + 1
                return (
                  <button
                    key={p}
                    className={`${styles.pageBtn} ${page === p ? styles.pageBtnActive : ''}`}
                    onClick={() => setPage(p)}
                  >
                    {p}
                  </button>
                )
              })}
              <button
                className={styles.pageBtn}
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                disabled={page === totalPages}
              >
                ›
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
