import React from 'react'
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { ToastContainer } from 'react-toastify'
import 'react-toastify/dist/ReactToastify.css'
import ProtectedRoute from '@/components/ProtectedRoute'
import { usePermissionStore } from '@/store/permissionStore'
import AppLayout from '@/components/AppLayout'
import LoginPage from '@/pages/LoginPage'
import DashboardPage from '@/pages/DashboardPage'
import TaskQueuePage from '@/pages/TaskQueuePage'
import TaskDetailPage from '@/pages/TaskDetailPage'
import CreateTaskPage from '@/pages/CreateTaskPage'
import ProcessMonitorPage from '@/pages/ProcessMonitorPage'
import AgentsPage from '@/pages/AgentsPage'
import MCPServersPage from '@/pages/MCPServersPage'
import GeneralSettingsPage from '@/pages/GeneralSettingsPage'
import UserControlPage from '@/pages/UserControlPage'
import RolePermissionPage from '@/pages/RolePermissionPage'
import UserInfoPage from '@/pages/UserInfoPage'
import NotificationsPage from '@/pages/NotificationsPage'
import NotFoundPage from '@/pages/NotFoundPage'

function PermissionRoute({ component, type, children }: { component: string; type: string; children: React.ReactNode }) {
  const has = usePermissionStore((s) => s.has)
  const loaded = usePermissionStore((s) => s.loaded)
  if (!loaded) return null
  return has(component, type) ? <>{children}</> : <Navigate to="/dashboard" replace />
}

export default function App() {
  return (
    <BrowserRouter>
      <ToastContainer position="top-right" autoClose={3000} hideProgressBar={false} closeOnClick pauseOnHover />
      <Routes>
        <Route path="/login" element={<LoginPage />} />

        <Route element={<ProtectedRoute />}>
          <Route element={<AppLayout />}>
            <Route index element={<Navigate to="/dashboard" replace />} />
            <Route path="/dashboard"       element={<DashboardPage />} />
            <Route path="/tasks"           element={<TaskQueuePage />} />
            <Route path="/tasks/create"    element={<PermissionRoute component="task_queue" type="create"><CreateTaskPage /></PermissionRoute>} />
            <Route path="/tasks/:id"       element={<TaskDetailPage />} />
            <Route path="/processes"       element={<ProcessMonitorPage />} />
            <Route path="/notifications"   element={<PermissionRoute component="notifications" type="view"><NotificationsPage /></PermissionRoute>} />
            <Route path="/agents"          element={<AgentsPage />} />
            <Route path="/settings/general" element={<PermissionRoute component="general_settings" type="view"><GeneralSettingsPage /></PermissionRoute>} />
            <Route path="/settings/mcp"    element={<PermissionRoute component="mcp_servers"      type="view"><MCPServersPage /></PermissionRoute>} />
            <Route path="/admin/users"     element={<PermissionRoute component="user_control"     type="view"><UserControlPage /></PermissionRoute>} />
            <Route path="/admin/roles"     element={<PermissionRoute component="role_permission"  type="view"><RolePermissionPage /></PermissionRoute>} />
            <Route path="/profile"         element={<UserInfoPage />} />
          </Route>
        </Route>

        <Route path="*" element={<NotFoundPage />} />
      </Routes>
    </BrowserRouter>
  )
}
