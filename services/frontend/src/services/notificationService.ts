import api from './api'

export interface Notification {
  id: string
  type: string
  title: string
  message: string
  is_read: boolean
  created_at: string
  severity: string
}

export interface NotificationStats {
  total_24h: number
  critical: number
  unread: number
  acknowledged_pct: number
}

export const notificationService = {
  list: (params?: { unread_only?: boolean; limit?: number; offset?: number }) =>
    api.get<Notification[]>('/notifications', { params }).then((r) => r.data),

  stats: () =>
    api.get<NotificationStats>('/notifications/stats').then((r) => r.data),

  markRead: (id: string) =>
    api.patch(`/notifications/${id}/read`).then((r) => r.data),

  markAllRead: () =>
    api.patch('/notifications/read-all').then((r) => r.data),
}
