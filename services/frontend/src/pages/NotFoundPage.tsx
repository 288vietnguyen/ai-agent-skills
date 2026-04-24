import { Link } from 'react-router-dom'
import styles from './NotFoundPage.module.css'

export default function NotFoundPage() {
  return (
    <div className={styles.root}>
      <div className={styles.code}>404</div>
      <h1>Page Not Found</h1>
      <p>The page you're looking for doesn't exist or has been moved.</p>
      <Link to="/dashboard" className={styles.homeBtn}>Go to Dashboard</Link>
    </div>
  )
}
