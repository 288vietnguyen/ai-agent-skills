import { useEffect, useRef, useState } from 'react'
import { useAuthStore } from '@/store/authStore'
import type { TaskStatus } from '@/services/taskService'

export interface TaskWsEvent {
  type: 'status' | 'step' | 'progress'
  status?: TaskStatus
  step_order?: number
  step_status?: string
  progress_pct?: number
  steps_completed?: number
}

export function useTaskWebSocket(taskId: string) {
  const token = useAuthStore.getState().token
  const [event, setEvent] = useState<TaskWsEvent | null>(null)
  const ws = useRef<WebSocket | null>(null)

  useEffect(() => {
    if (!taskId || !token) return

    const proto = window.location.protocol === 'https:' ? 'wss' : 'ws'
    ws.current = new WebSocket(`${proto}://${window.location.host}/ws/tasks/${taskId}?token=${token}`)

    ws.current.onmessage = (e) => {
      try {
        setEvent(JSON.parse(e.data) as TaskWsEvent)
      } catch {
        // ignore malformed frames
      }
    }

    return () => ws.current?.close()
  }, [taskId, token])

  return event
}
