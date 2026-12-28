import { Component, DestroyRef, OnInit, computed, inject, signal } from '@angular/core';
import { RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { AuthService } from './core/auth/auth.service';
import { SystemApiService } from './core/services/system-api.service';
import { SettingsApiService } from './core/settings/settings-api.service';
import { ThemeService } from './core/theme/theme.service';

export type ApiConnectionState = 'online' | 'waking' | 'offline';

@Component({
  selector: 'app-root',
  imports: [RouterOutlet, RouterLink, RouterLinkActive],
  templateUrl: './app.html',
  styleUrl: './app.css',
})
export class App implements OnInit {
  readonly auth = inject(AuthService);
  readonly theme = inject(ThemeService);
  readonly settingsApi = inject(SettingsApiService);
  private readonly systemApi = inject(SystemApiService);
  private readonly destroyRef = inject(DestroyRef);

  readonly apiState = signal<ApiConnectionState>('waking');
  readonly apiConnected = computed(() => this.apiState() === 'online');

  private retryTimer: ReturnType<typeof setTimeout> | null = null;
  private retryCount = 0;
  private readonly maxAutoRetries = 12;

  constructor() {
    this.destroyRef.onDestroy(() => this.clearRetryTimer());
  }

  ngOnInit(): void {
    this.checkApiConnection();
  }

  checkApiConnection(): void {
    this.clearRetryTimer();
    if (this.apiState() === 'offline') {
      this.apiState.set('waking');
      this.retryCount = 0;
    }

    this.systemApi.getOverview().subscribe({
      next: () => {
        this.retryCount = 0;
        this.apiState.set('online');
      },
      error: () => {
        if (this.retryCount < this.maxAutoRetries) {
          this.retryCount += 1;
          this.apiState.set('waking');
          this.retryTimer = setTimeout(() => this.checkApiConnection(), 5000);
        } else {
          this.apiState.set('offline');
        }
      },
    });
  }

  onLogout(): void {
    this.auth.logout(true);
  }

  private clearRetryTimer(): void {
    if (this.retryTimer !== null) {
      clearTimeout(this.retryTimer);
      this.retryTimer = null;
    }
  }
}
