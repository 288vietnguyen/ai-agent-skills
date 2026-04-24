import { create } from 'zustand'
import api from '@/services/api'

interface PermissionState {
  permissions: Set<string>
  loaded: boolean
  load: () => Promise<void>
  clear: () => void
  has: (component: string, type: string) => boolean
}

export const usePermissionStore = create<PermissionState>((set, get) => ({
  permissions: new Set(),
  loaded: false,

  load: async () => {
    try {
      const { data } = await api.get<string[]>('/users/me/permissions')
      set({ permissions: new Set(data), loaded: true })
    } catch {
      set({ permissions: new Set(), loaded: true })
    }
  },

  clear: () => set({ permissions: new Set(), loaded: false }),

  has: (component, type) => get().permissions.has(`${component}:${type}`),
}))
