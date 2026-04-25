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

    setLogs([])

    es.current = new EventSource(
      `/api/tasks/${taskId}/logs?stream=1&token=${encodeURIComponent(token)}`
    )

    es.current.onmessage = (e) => {
      try {
        const data = JSON.parse(e.data) as Record<string, unknown>

        if (data.type === 'done') {
          es.current?.close()
          es.current = null
          return
        }

        if (data.type !== 'log' || !data.level || !data.message) return

        const entry: LogEntry = {
          timestamp: (data.logged_at as string) ?? new Date().toISOString(),
          level: data.level as LogLevel,
          message: data.message as string,
        }
        setLogs((prev) => [...prev.slice(-499), entry])
      } catch {
        // skip malformed frames
      }
    }

    es.current.onerror = () => {
      es.current?.close()
      es.current = null
    }

    return () => {
      es.current?.close()
      es.current = null
    }
  }, [taskId, enabled, token])

  return logs
}
