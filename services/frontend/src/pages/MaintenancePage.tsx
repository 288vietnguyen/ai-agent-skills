import { useEffect, useState } from 'react'
import styles from './MaintenancePage.module.css'
import { useAuthStore } from '@/store/authStore'

interface Props {
  message: string
  endTime: string | null
}

function pad(n: number) {
  return String(n).padStart(2, '0')
}

export default function MaintenancePage({ message, endTime }: Props) {
  const [timeLeft, setTimeLeft] = useState<{ h: number; m: number; s: number } | null>(null)
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated())
  const logout = useAuthStore((s) => s.logout)

  useEffect(() => {
    if (!endTime) return
    const end = new Date(endTime).getTime()
    const calc = () => {
      const diff = Math.max(0, Math.floor((end - Date.now()) / 1000))
      setTimeLeft({ h: Math.floor(diff / 3600), m: Math.floor((diff % 3600) / 60), s: diff % 60 })
    }
    calc()
    const id = setInterval(calc, 1000)
    return () => clearInterval(id)
  }, [endTime])

  const displayMessage = message || 'System is currently under scheduled maintenance. Please try again later.'

  return (
    <div className={styles.root}>
      <div className={styles.topbar}>
        <div className={styles.brandRow}>
          <div className={styles.logo}>DSO</div>
          <div>
            <div className={styles.brandName}>DSO MCP Controller</div>
            <div className={styles.brandSub}>CONTROL CENTER</div>
          </div>
        </div>
        <div className={styles.topbarRight}>
          <span className={styles.pill}>
            <span className={styles.led} />
            Maintenance in progress
          </span>
        </div>
      </div>

      <main className={styles.mainContent}>
        <section className={styles.card} role="status" aria-live="polite">
          <div className={styles.cardTop}>
            <div className={styles.viz} aria-hidden="true">
              <div className={styles.gearStack}>
                <span className={`${styles.gear} ${styles.gearBig}`}>
                  <svg viewBox="0 0 24 24" width="76" height="76" fill="currentColor">
                    <path d="M19.4 13a7.5 7.5 0 0 0 0-2l2-1.5-2-3.4-2.4.8a7.5 7.5 0 0 0-1.7-1l-.4-2.5h-3.8l-.4 2.5a7.5 7.5 0 0 0-1.7 1l-2.4-.8-2 3.4L4.6 11a7.5 7.5 0 0 0 0 2l-2 1.5 2 3.4 2.4-.8c.5.4 1.1.7 1.7 1l.4 2.5h3.8l.4-2.5c.6-.3 1.2-.6 1.7-1l2.4.8 2-3.4Zm-7.4 1.5a2.5 2.5 0 1 1 0-5 2.5 2.5 0 0 1 0 5Z" />
                  </svg>
                </span>
                <span className={`${styles.gear} ${styles.gearSmall}`}>
                  <svg viewBox="0 0 24 24" width="54" height="54" fill="currentColor">
                    <path d="M19.4 13a7.5 7.5 0 0 0 0-2l2-1.5-2-3.4-2.4.8a7.5 7.5 0 0 0-1.7-1l-.4-2.5h-3.8l-.4 2.5a7.5 7.5 0 0 0-1.7 1l-2.4-.8-2 3.4L4.6 11a7.5 7.5 0 0 0 0 2l-2 1.5 2 3.4 2.4-.8c.5.4 1.1.7 1.7 1l.4 2.5h3.8l.4-2.5c.6-.3 1.2-.6 1.7-1l2.4.8 2-3.4Zm-7.4 1.5a2.5 2.5 0 1 1 0-5 2.5 2.5 0 0 1 0 5Z" />
                  </svg>
                </span>
              </div>
            </div>

            <div className={styles.body}>
              <span className={styles.eyebrow}>
                <span className={styles.eyebrowDot} />
                Scheduled Maintenance
              </span>
              <h1 className={styles.heading}>
                System is on <span className={styles.accent}>Maintenance Mode</span>
              </h1>
              <p className={styles.lede}>{displayMessage}</p>

              <div className={styles.etaGrid}>
                <div className={styles.eta}>
                  <div className={styles.etaKey}>Estimated time remaining</div>
                  <div className={styles.etaVal}>
                    {timeLeft !== null ? (
                      <span className={styles.countdown}>
                        <b className={styles.countdownNum}>{pad(timeLeft.h)}</b>
                        <span className={styles.countdownUnit}>h</span>
                        <b className={styles.countdownNum}>{pad(timeLeft.m)}</b>
                        <span className={styles.countdownUnit}>m</span>
                        <b className={styles.countdownNum}>{pad(timeLeft.s)}</b>
                        <span className={styles.countdownUnit}>s</span>
                      </span>
                    ) : (
                      <span className={styles.etaMuted}>—</span>
                    )}
                  </div>
                </div>
                <div className={styles.eta}>
                  <div className={styles.etaKey}>End time (UTC)</div>
                  <div className={styles.etaVal}>
                    {endTime
                      ? new Date(endTime).toUTCString().replace(' GMT', ' UTC')
                      : <span className={styles.etaMuted}>Not scheduled</span>
                    }
                  </div>
                </div>
              </div>

              <div className={styles.actions}>
                <button
                  className={styles.btnPrimary}
                  onClick={() => window.location.reload()}
                >
                  <svg viewBox="0 0 24 24">
                    <path d="M21 12a9 9 0 1 1-3-6.7L21 8" />
                    <path d="M21 3v5h-5" />
                  </svg>
                  Try again
                </button>
                {isAuthenticated ? (
                  <button
                    className={styles.btnGhost}
                    onClick={() => { logout(); window.location.href = '/' }}
                  >
                    <svg viewBox="0 0 24 24"><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><polyline points="16 17 21 12 16 7"/><line x1="21" y1="12" x2="9" y2="12"/></svg>
                    Log out
                  </button>
                ) : (
                  <a href="/login" className={styles.btnGhost}>
                    <svg viewBox="0 0 24 24"><path d="M15 3h4a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-4"/><polyline points="10 17 15 12 10 7"/><line x1="15" y1="12" x2="3" y2="12"/></svg>
                    Operator? Log in
                  </a>
                )}
              </div>
            </div>
          </div>
        </section>
      </main>

      <footer className={styles.pageFoot}>
        <span>© 2026 DSO MCP Controller</span>
      </footer>
    </div>
  )
}
