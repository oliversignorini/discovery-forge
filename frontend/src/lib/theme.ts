export type Theme = 'light' | 'dark'

const STORAGE_KEY = 'discovery-forge:theme'

/** Light is the default (TASK.md §6) — only switch to dark if the user
 * previously chose it explicitly. Deliberately ignores prefers-color-scheme:
 * the task calls for an explicit default, not one derived from the OS. */
export function getStoredTheme(): Theme {
  try {
    return localStorage.getItem(STORAGE_KEY) === 'dark' ? 'dark' : 'light'
  } catch {
    return 'light'
  }
}

export function applyTheme(theme: Theme) {
  document.documentElement.classList.toggle('dark', theme === 'dark')
  try {
    localStorage.setItem(STORAGE_KEY, theme)
  } catch {
    // localStorage unavailable — the toggle still works for this page load,
    // it just won't persist across visits.
  }
}
