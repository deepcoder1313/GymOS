import {
  Activity, BadgeDollarSign, Bell, Building2, ChevronLeft, ChevronRight, ClipboardList,
  Dumbbell, LayoutDashboard, Menu, Receipt, Users, UserRoundCog, X, LogOut,
} from 'lucide-react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { Button } from '@/components/ui/button'
import { can, roleLabel, type Ability } from '@/lib/permissions'
import { queryClient } from '@/lib/query-client'
import { useAuthStore } from '@/stores/auth-store'
import { useUiStore } from '@/stores/ui-store'
import { cn } from '@/lib/utils'

type NavItem = { title: string; path: string; permission?: Ability | readonly Ability[]; icon: typeof LayoutDashboard }

const gymNavigation: NavItem[] = [
  { title: 'Overview', path: '/app', icon: LayoutDashboard },
  { title: 'Members', path: '/app/members', permission: 'members:read', icon: Users },
  { title: 'Plans', path: '/app/plans', permission: 'plans:read', icon: Dumbbell },
  { title: 'Memberships', path: '/app/memberships', permission: 'memberships:read', icon: ClipboardList },
  { title: 'Attendance', path: '/app/attendance', permission: ['attendance:read', 'attendance:manage'], icon: Activity },
  { title: 'Payments', path: '/app/payments', permission: 'payments:read', icon: BadgeDollarSign },
  { title: 'Expenses', path: '/app/expenses', permission: 'expenses:read', icon: Receipt },
  { title: 'Notifications', path: '/app/notifications', icon: Bell },
  { title: 'Financial reports', path: '/app/reports', permission: 'reports:financial_unrestricted', icon: Building2 },
  { title: 'Staff', path: '/app/staff', permission: 'staff:read', icon: UserRoundCog },
  { title: 'Audit log', path: '/app/audit', permission: 'audit_logs:read', icon: ClipboardList },
]

const pageNames: Record<string, string> = {
  app: 'Overview', members: 'Members', plans: 'Plans', memberships: 'Memberships', attendance: 'Attendance',
  payments: 'Payments', expenses: 'Expenses', reports: 'Financial reports', staff: 'Staff', audit: 'Audit log',
  platform: 'Platform', gyms: 'Gyms', notifications: 'Notifications',
}

function Sidebar({ platform }: { platform: boolean }) {
  const profile = useAuthStore((state) => state.profile)
  const collapsed = useUiStore((state) => state.collapsed)
  const mobileOpen = useUiStore((state) => state.mobileOpen)
  const setMobileOpen = useUiStore((state) => state.setMobileOpen)
  const toggleCollapsed = useUiStore((state) => state.toggleCollapsed)
  const items = platform
    ? [{ title: 'Gyms', path: '/platform/gyms', icon: Building2 }]
    : gymNavigation.filter((item) => {
        if (!item.permission) return true
        if (!profile?.role) return false
        const required = Array.isArray(item.permission) ? item.permission : [item.permission]
        return required.some((ability) => can(profile.role, ability))
      })

  return (
    <>
      {mobileOpen ? <button aria-label="Close navigation" className="fixed inset-0 z-40 bg-zinc-950/50 lg:hidden" onClick={() => setMobileOpen(false)} /> : null}
      <aside className={cn(
        'fixed inset-y-0 left-0 z-50 flex w-64 flex-col bg-[#111318] text-white transition-all duration-200 lg:sticky lg:top-0 lg:h-screen lg:translate-x-0',
        collapsed && 'lg:w-[76px]', mobileOpen ? 'translate-x-0' : '-translate-x-full',
      )}>
        <div className="flex h-[72px] items-center justify-between border-b border-white/8 px-5">
          <NavLink to={platform ? '/platform/gyms' : '/app'} className="flex min-w-0 items-center gap-3" onClick={() => setMobileOpen(false)}>
            <span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-emerald-500 text-sm font-black text-white">G</span>
            <span className={cn('truncate text-lg font-semibold tracking-tight', collapsed && 'lg:hidden')}>GymOS</span>
          </NavLink>
          <button className="rounded-lg p-2 text-zinc-400 hover:bg-white/10 hover:text-white lg:hidden" onClick={() => setMobileOpen(false)} aria-label="Close menu"><X size={18} /></button>
        </div>
        <div className={cn('px-5 pt-6', collapsed && 'lg:px-3')}>
          <p className={cn('text-[10px] font-semibold tracking-[0.18em] text-zinc-500', collapsed && 'lg:hidden')}>{platform ? 'PLATFORM' : 'GYM WORKSPACE'}</p>
        </div>
        <nav className="mt-3 flex-1 space-y-1 overflow-y-auto px-3" aria-label="Primary navigation">
          {items.map(({ title, path, icon: Icon }) => (
            <NavLink key={path} to={path} end={path === '/app'} title={collapsed ? title : undefined}
              onClick={() => setMobileOpen(false)}
              className={({ isActive }) => cn('flex h-10 items-center gap-3 rounded-lg px-3 text-sm transition-colors', isActive ? 'bg-emerald-500 text-white shadow-sm' : 'text-zinc-400 hover:bg-white/6 hover:text-white', collapsed && 'lg:justify-center lg:px-0')}>
              <Icon className="h-[18px] w-[18px] shrink-0" aria-hidden="true" />
              <span className={cn('truncate', collapsed && 'lg:hidden')}>{title}</span>
            </NavLink>
          ))}
        </nav>
        <div className="border-t border-white/8 p-3">
          <div className={cn('flex items-center gap-3 rounded-lg px-2 py-2', collapsed && 'lg:justify-center')}>
            <span className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-zinc-700 text-xs font-semibold uppercase">{profile?.fullName.slice(0, 2) || 'GY'}</span>
            <div className={cn('min-w-0 flex-1', collapsed && 'lg:hidden')}>
              <p className="truncate text-sm font-medium text-zinc-100">{profile?.fullName}</p>
              <p className="truncate text-xs text-zinc-500">{roleLabel(profile?.role, profile?.isSuperAdmin)}</p>
            </div>
          </div>
          <button className="mt-2 hidden w-full items-center justify-center rounded-lg p-2 text-zinc-500 hover:bg-white/8 hover:text-white lg:flex" aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'} onClick={toggleCollapsed}>
            {collapsed ? <ChevronRight size={17} /> : <ChevronLeft size={17} />}
          </button>
        </div>
      </aside>
    </>
  )
}

function TopNavigation({ platform }: { platform: boolean }) {
  const profile = useAuthStore((state) => state.profile)
  const setMobileOpen = useUiStore((state) => state.setMobileOpen)
  const clearSession = useAuthStore((state) => state.clearSession)
  const navigate = useNavigate()
  const location = useLocation()
  const logout = () => {
    clearSession()
    queryClient.clear()
    navigate('/login', { replace: true })
  }
  return (
    <header className="sticky top-0 z-30 flex h-[72px] items-center justify-between border-b border-zinc-200/80 bg-white/90 px-4 backdrop-blur sm:px-6 lg:px-8">
      <div className="flex min-w-0 items-center gap-3">
        <button className="rounded-lg p-2 text-zinc-600 hover:bg-zinc-100 lg:hidden" aria-label="Open navigation" onClick={() => setMobileOpen(true)}><Menu size={20} /></button>
        <nav aria-label="Breadcrumb" className="flex min-w-0 items-center gap-2 text-sm">
          <span className="hidden text-zinc-400 sm:inline">{platform ? 'Platform' : 'Workspace'}</span>
          <span className="hidden text-zinc-300 sm:inline">/</span>
          <Breadcrumb currentPath={location.pathname} />
        </nav>
      </div>
      <div className="flex items-center gap-2 sm:gap-3">
        <span className="hidden max-w-48 truncate text-sm text-zinc-500 md:block">{profile?.email}</span>
        <span className="hidden rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-800 sm:inline-flex">{roleLabel(profile?.role, profile?.isSuperAdmin)}</span>
        <span className="mx-1 hidden h-6 border-l border-zinc-200 sm:block" />
        <Button variant="ghost" size="icon" aria-label="Sign out" title="Sign out" onClick={logout}><LogOut size={18} /></Button>
      </div>
    </header>
  )
}

function Breadcrumb({ currentPath }: { currentPath: string }) {
  const parts = currentPath.split('/').filter(Boolean)
  const key = parts.at(-1) ?? 'app'
  const name = pageNames[key] ?? (parts[0] === 'app' && parts[1] === 'members' ? 'Member details' : parts[0] === 'platform' && parts[1] === 'gyms' ? 'Gym details' : 'Workspace')
  return <span className="truncate font-medium text-zinc-900">{name}</span>
}

export function AppShell({ platform = false }: { platform?: boolean }) {
  return (
    <div className="min-h-screen bg-[#f5f6f8] lg:flex">
      <Sidebar platform={platform} />
      <div className="min-w-0 flex-1">
        <TopNavigation platform={platform} />
        <main className="mx-auto w-full max-w-[1440px] px-4 py-6 sm:px-6 sm:py-8 lg:px-8">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
