import { useEffect, useRef, useState } from 'react'
import { useAuthStore } from '@/store/authStore'

export type LogLevel = 'INFO' | 'WARN' | 'ERROR' | 'STEP' | 'LIVE'

export interface LogEntry {
  timestamp: string
  level: LogLevel
  message: string
}

export function useTaskLogs(taskId: string, enabled: boolean) {
  const token = useAuthStore.getState().token
  const [logs, setLogs] = useState<LogEntry[]>([])
  const es = useRef<EventSource | null>(null)

  useEffect(() => {
    if (!taskId || !enabled || !token) return

    es.current = new EventSource(
      `/api/tasks/${taskId}/logs?stream=1&token=${token}`
    )

    es.current.onmessage = (e) => {
      try {
        const entry = JSON.parse(e.data) as LogEntry
        setLogs((prev) => [...prev.slice(-499), entry])
      } catch {
        // skip
      }
    }

    return () => {
      es.current?.close()
      es.current = null
    }
  }, [taskId, enabled, token])

  return logs
}
