import { useCallback, useEffect, useRef, useState } from 'react'

const ACTIVITY_EVENTS = [
  'mousemove', 'mousedown', 'keydown', 'touchstart', 'scroll', 'click',
] as const

interface Options {
  /** Total inactivity ms before forced logout. Default: 15 min */
  timeoutMs?: number
  /** How many ms before expiry to show the warning. Default: 2 min */
  warnBeforeMs?: number
  onExpire: () => void
}

export function useSessionTimeout({
  timeoutMs = 15 * 60 * 1000,
  warnBeforeMs = 2 * 60 * 1000,
  onExpire,
}: Options) {
  const [showWarning, setShowWarning] = useState(false)
  const [remaining, setRemaining] = useState(0)

  const expireTimer    = useRef<ReturnType<typeof setTimeout>>()
  const warnTimer      = useRef<ReturnType<typeof setTimeout>>()
  const countdownTimer = useRef<ReturnType<typeof setInterval>>()
  const isWarning      = useRef(false)
  const onExpireRef    = useRef(onExpire)

  useEffect(() => { onExpireRef.current = onExpire }, [onExpire])

  const clearAll = () => {
    clearTimeout(expireTimer.current)
    clearTimeout(warnTimer.current)
    clearInterval(countdownTimer.current)
  }

  const startCountdown = useCallback((seconds: number) => {
    setRemaining(seconds)
    countdownTimer.current = setInterval(() => {
      setRemaining((r) => {
        if (r <= 1) { clearInterval(countdownTimer.current); return 0 }
        return r - 1
      })
    }, 1000)
  }, [])

  const reset = useCallback(() => {
    clearAll()
    isWarning.current = false
    setShowWarning(false)
    setRemaining(0)

    const idleMs = timeoutMs - warnBeforeMs

    warnTimer.current = setTimeout(() => {
      isWarning.current = true
      setShowWarning(true)
      startCountdown(Math.floor(warnBeforeMs / 1000))
    }, idleMs)

    expireTimer.current = setTimeout(() => {
      clearAll()
      isWarning.current = false
      setShowWarning(false)
      onExpireRef.current()
    }, timeoutMs)
  }, [timeoutMs, warnBeforeMs, startCountdown])

  // Activity listener — only resets while warning is not yet shown
  useEffect(() => {
    const handler = () => {
      if (!isWarning.current) reset()
    }
    ACTIVITY_EVENTS.forEach((e) => window.addEventListener(e, handler, { passive: true }))
    reset()
    return () => {
      ACTIVITY_EVENTS.forEach((e) => window.removeEventListener(e, handler))
      clearAll()
    }
  }, [reset])

  return { showWarning, remaining, reset }
}
