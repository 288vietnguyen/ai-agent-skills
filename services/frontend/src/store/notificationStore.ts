import { create } from 'zustand'
import { notificationService, Notification, NotificationStats } from '@/services/notificationService'

interface NotificationState {
  notifications: Notification[]
  unreadCount: number
  stats: NotificationStats | null
  ws: WebSocket | null
  fetch: () => Promise<void>
  fetchStats: () => Promise<void>
  markRead: (id: string) => Promise<void>
  markAllRead: () => Promise<void>
  addNotification: (n: Notification) => void
  connect: (token: string) => void
  disconnect: () => void
}

export const useNotificationStore = create<NotificationState>((set, get) => ({
  notifications: [],
  unreadCount: 0,
  stats: null,
  ws: null,

  fetch: async () => {
    try {
      const data = await notificationService.list({ limit: 100 })
      set({ notifications: data, unreadCount: data.filter((n) => !n.is_read).length })
    } catch {
      // silently ignore fetch errors
    }
  },

  fetchStats: async () => {
    try {
      const stats = await notificationService.stats()
      set({ stats })
    } catch {
      // silently ignore
    }
  },

  markRead: async (id: string) => {
    await notificationService.markRead(id)
    set((s) => {
      const notifications = s.notifications.map((n) =>
        n.id === id ? { ...n, is_read: true } : n
      )
      const unreadCount = notifications.filter((n) => !n.is_read).length
      return {
        notifications,
        unreadCount,
        stats: s.stats ? { ...s.stats, unread: unreadCount } : null,
      }
    })
  },

  markAllRead: async () => {
    await notificationService.markAllRead()
    set((s) => ({
      notifications: s.notifications.map((n) => ({ ...n, is_read: true })),
      unreadCount: 0,
      stats: s.stats ? { ...s.stats, unread: 0 } : null,
    }))
  },

  addNotification: (n: Notification) => {
    set((s) => ({
      notifications: [n, ...s.notifications],
      unreadCount: s.unreadCount + 1,
      stats: s.stats ? { ...s.stats, unread: s.stats.unread + 1 } : null,
    }))
  },

  connect: (token: string) => {
    if (get().ws) return
    const protocol = window.location.protocol === 'https:' ? 'wss' : 'ws'
    const socket = new WebSocket(`${protocol}://${window.location.host}/ws/notifications?token=${token}`)
    socket.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data) as Notification
        get().addNotification(data)
      } catch { /* ignore malformed */ }
    }
    socket.onclose = () => set({ ws: null })
    set({ ws: socket })
  },

  disconnect: () => {
    get().ws?.close()
    set({ ws: null })
  },
}))
