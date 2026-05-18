import { useEffect, useState } from 'react'
import { settingsService, BannerSettings } from '@/services/settingsService'
import styles from './Banner.module.css'

export default function Banner() {
  const [banner, setBanner] = useState<BannerSettings | null>(null)
  const [dismissed, setDismissed] = useState(false)

  useEffect(() => {
    settingsService.getBanner().then(setBanner).catch(() => {})
  }, [])

  if (!banner || !banner.enabled || !banner.message || dismissed) return null

  return (
    <div className={`${styles.banner} ${styles[banner.type]}`} role="alert">
      <span className={styles.message}>{banner.message}</span>
      <button className={styles.close} onClick={() => setDismissed(true)} aria-label="Dismiss">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
          <line x1="18" y1="6" x2="6" y2="18" /><line x1="6" y1="6" x2="18" y2="18" />
        </svg>
      </button>
    </div>
  )
}
