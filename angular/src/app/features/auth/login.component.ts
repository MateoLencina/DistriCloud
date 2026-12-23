import { HttpErrorResponse } from '@angular/common/http';
import { Component, inject, signal } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { Router } from '@angular/router';
import { AuthService } from '../../core/auth/auth.service';

@Component({
  selector: 'app-login',
  imports: [ReactiveFormsModule],
  template: `
    <div class="login-page">
      <section class="login-card" aria-labelledby="login-heading">
        <div class="login-brand">
          <span class="brand-badge">DC</span>
          <div>
            <h1 id="login-heading">DistriCloud</h1>
            <p>Sistema de Gestión Cloud para Distribuidoras</p>
          </div>
        </div>

        @if (errorMessage()) {
          <div class="alert-error" role="alert">
            {{ errorMessage() }}
          </div>
        }

        <form [formGroup]="loginForm" (ngSubmit)="onSubmit()" novalidate>
          <div class="form-field">
            <label for="email">Correo electrónico</label>
            <input
              id="email"
              type="email"
              formControlName="email"
              placeholder="usuario@districloud.com"
              autocomplete="username"
            />
          </div>

          <div class="form-field">
            <label for="password">Contraseña</label>
            <input
              id="password"
              type="password"
              formControlName="password"
              placeholder="••••••••"
              autocomplete="current-password"
            />
          </div>

          <button
            type="submit"
            class="btn-primary"
            [disabled]="loginForm.invalid || isSubmitting()"
          >
            {{ isSubmitting() ? 'Iniciando sesión...' : 'Ingresar al sistema' }}
          </button>
        </form>
      </section>
    </div>
  `,
  styles: `
    .login-page {
      min-height: 100vh;
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 1.5rem;
      background: linear-gradient(145deg, #f1f5f9 0%, #e2e8f0 100%);
    }

    .login-card {
      width: 100%;
      max-width: 420px;
      background: var(--dc-surface);
      border: 1px solid var(--dc-border);
      border-top: 4px solid var(--dc-topbar-bg);
      border-radius: 12px;
      padding: 2rem;
      box-shadow: 0 10px 25px rgba(15, 23, 42, 0.06);
    }

    .login-brand {
      display: flex;
      align-items: center;
      gap: 0.85rem;
      margin-bottom: 1.5rem;
    }

    .brand-badge {
      background-color: var(--dc-topbar-bg);
      color: #ffffff;
      font-weight: 700;
      font-size: 1rem;
      padding: 0.55rem 0.7rem;
      border-radius: 8px;
    }

    .login-brand h1 {
      margin: 0;
      font-size: 1.35rem;
    }

    .login-brand p {
      margin: 0.15rem 0 0;
      font-size: 0.85rem;
      color: var(--dc-muted);
    }

    .alert-error {
      background-color: #fef2f2;
      border: 1px solid #fecaca;
      color: #b91c1c;
      border-radius: 8px;
      padding: 0.75rem 0.9rem;
      font-size: 0.88rem;
      margin-bottom: 1.15rem;
    }

    .form-field {
      display: flex;
      flex-direction: column;
      gap: 0.4rem;
      margin-bottom: 1.1rem;
    }

    .form-field label {
      font-size: 0.86rem;
      font-weight: 600;
    }

    .form-field input {
      padding: 0.65rem 0.8rem;
      border: 1px solid var(--dc-border);
      border-radius: 8px;
      font-size: 0.95rem;
    }

    .form-field input:focus {
      outline: 2px solid var(--dc-accent);
      border-color: transparent;
    }

    .btn-primary {
      width: 100%;
      margin-top: 0.4rem;
      padding: 0.75rem 1rem;
      background-color: var(--dc-topbar-bg);
      color: #ffffff;
      border: none;
      border-radius: 8px;
      font-size: 0.95rem;
      font-weight: 600;
      cursor: pointer;
    }

    .btn-primary:disabled {
      opacity: 0.6;
      cursor: not-allowed;
    }
  `,
})
export class LoginComponent {
  private readonly fb = inject(FormBuilder);
  private readonly authService = inject(AuthService);
  private readonly router = inject(Router);

  readonly isSubmitting = signal(false);
  readonly errorMessage = signal<string | null>(null);

  readonly loginForm = this.fb.nonNullable.group({
    email: ['', [Validators.required, Validators.email]],
    password: ['', [Validators.required, Validators.minLength(8)]],
  });

  onSubmit(): void {
    if (this.loginForm.invalid || this.isSubmitting()) {
      return;
    }

    this.isSubmitting.set(true);
    this.errorMessage.set(null);

    this.authService.login(this.loginForm.getRawValue()).subscribe({
      next: () => {
        this.isSubmitting.set(false);
        void this.router.navigate(['/']);
      },
      error: (err: unknown) => {
        this.isSubmitting.set(false);
        if (err instanceof HttpErrorResponse && err.status === 401) {
          this.errorMessage.set('Correo electrónico o contraseña incorrectos.');
        } else {
          this.errorMessage.set(
            'No se pudo conectar con el servidor API. Si estaba en reposo, intentá de nuevo en unos segundos.',
          );
        }
      },
    });
  }
}
