import { useEffect, useRef, useState } from 'react'
import { useAuthStore } from '@/store/authStore'
import type { TaskStatus } from '@/services/taskService'

export interface TaskWsEvent {
  type: string
  // status_changed
  status?: TaskStatus
  progress_pct?: number
  steps_completed?: number
  // step_update
  step_id?: string
  step_order?: number
  name?: string
  step_status?: string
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
        const data = JSON.parse(e.data) as Record<string, unknown>
        if (data.type === 'step_update') {
          setEvent({
            type: 'step_update',
            step_id: data.step_id as string,
            step_order: data.step_order as number,
            name: data.name as string,
            step_status: data.status as string,
          })
        } else if (data.type === 'status_changed') {
          setEvent({
            type: 'status_changed',
            status: data.status as TaskStatus,
            progress_pct: data.progress_pct as number,
            steps_completed: data.steps_completed as number,
          })
        }
      } catch {
        // ignore malformed frames
      }
    }

    return () => ws.current?.close()
  }, [taskId, token])

  return event
}
