import { Injectable, computed, signal } from '@angular/core';

export type ThemeMode = 'light' | 'dark' | 'system';

const THEME_STORAGE_KEY = 'districloud_theme_mode';

@Injectable({ providedIn: 'root' })
export class ThemeService {
  private readonly mediaQuery =
    typeof window !== 'undefined' && typeof window.matchMedia === 'function'
      ? window.matchMedia('(prefers-color-scheme: dark)')
      : null;

  private readonly systemPrefersDark = signal<boolean>(this.mediaQuery?.matches ?? false);
  readonly mode = signal<ThemeMode>(this.readStoredMode());

  readonly effectiveTheme = computed<'light' | 'dark'>(() => {
    const current = this.mode();
    if (current === 'system') {
      return this.systemPrefersDark() ? 'dark' : 'light';
    }
    return current;
  });

  readonly isDark = computed(() => this.effectiveTheme() === 'dark');

  constructor() {
    this.applyDomTheme(this.effectiveTheme());
    this.mediaQuery?.addEventListener?.('change', (ev) => {
      this.systemPrefersDark.set(ev.matches);
      if (this.mode() === 'system') {
        this.applyDomTheme(this.effectiveTheme());
      }
    });
  }

  setMode(nextMode: ThemeMode): void {
    this.mode.set(nextMode);
    localStorage.setItem(THEME_STORAGE_KEY, nextMode);
    this.applyDomTheme(this.effectiveTheme());
  }

  toggleLightDark(): void {
    const next: ThemeMode = this.effectiveTheme() === 'dark' ? 'light' : 'dark';
    this.setMode(next);
  }

  private applyDomTheme(theme: 'light' | 'dark'): void {
    if (typeof document !== 'undefined') {
      document.documentElement.setAttribute('data-theme', theme);
    }
  }

  private readStoredMode(): ThemeMode {
    const raw = localStorage.getItem(THEME_STORAGE_KEY);
    if (raw === 'light' || raw === 'dark' || raw === 'system') {
      return raw;
    }
    return 'light';
  }
}
