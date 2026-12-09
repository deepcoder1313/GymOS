import { create } from 'zustand'

const UI_KEY = 'gymos.ui'

type UiState = {
  collapsed: boolean
  mobileOpen: boolean
  toggleCollapsed: () => void
  setCollapsed: (collapsed: boolean) => void
  setMobileOpen: (open: boolean) => void
}

function readCollapsed() {
  if (typeof localStorage === 'undefined') return false
  try {
    const raw = localStorage.getItem(UI_KEY)
    if (!raw) return false
    const parsed = JSON.parse(raw) as { collapsed?: boolean }
    return Boolean(parsed.collapsed)
  } catch {
    return false
  }
}

export const useUiStore = create<UiState>((set) => ({
  collapsed: readCollapsed(),
  mobileOpen: false,
  toggleCollapsed: () =>
    set((state) => {
      const collapsed = !state.collapsed
      localStorage.setItem(UI_KEY, JSON.stringify({ collapsed }))
      return { collapsed }
    }),
  setCollapsed: (collapsed) => {
    localStorage.setItem(UI_KEY, JSON.stringify({ collapsed }))
    set({ collapsed })
  },
  setMobileOpen: (mobileOpen) => set({ mobileOpen }),
}))
