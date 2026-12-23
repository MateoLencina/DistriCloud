import { Component, OnInit, inject, signal } from '@angular/core';
import { RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { AuthService } from './core/auth/auth.service';
import { SystemApiService } from './core/services/system-api.service';

@Component({
  selector: 'app-root',
  imports: [RouterOutlet, RouterLink, RouterLinkActive],
  templateUrl: './app.html',
  styleUrl: './app.css',
})
export class App implements OnInit {
  readonly auth = inject(AuthService);
  private readonly systemApi = inject(SystemApiService);

  readonly brandName = 'DistriCloud';
  readonly apiConnected = signal<boolean>(false);

  ngOnInit(): void {
    this.systemApi.getOverview().subscribe({
      next: () => this.apiConnected.set(true),
      error: () => this.apiConnected.set(false),
    });
  }

  onLogout(): void {
    this.auth.logout(true);
  }
}
