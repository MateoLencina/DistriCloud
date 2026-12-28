import { HttpErrorResponse } from '@angular/common/http';
import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { UserProfile, UserRole } from '../../core/auth/auth.models';
import { AuthService } from '../../core/auth/auth.service';
import { compareText, createTableSorter } from '../../shared/table-sort';

@Component({
  selector: 'app-users',
  imports: [ReactiveFormsModule],
  template: `
    <div class="users-layout">
      <section class="card">
        <h2>Integrantes del Negocio</h2>
        <p class="hint">
          Cada integrante accede desde su computadora o ciudad con su propio usuario para mantener
          trazabilidad de ventas, compras y movimientos de caja.
        </p>

        <table class="erp-table">
          <thead>
            <tr>
              <th class="th-sortable" [attr.aria-sort]="userSorter.ariaSort('full_name')">
                <button
                  type="button"
                  class="sort-btn"
                  [class.active]="userSorter.isActive('full_name')"
                  (click)="userSorter.toggle('full_name')"
                >
                  <span>Nombre</span>
                  <span class="sort-arrow">{{ userSorter.icon('full_name') }}</span>
                </button>
              </th>
              <th class="th-sortable" [attr.aria-sort]="userSorter.ariaSort('email')">
                <button
                  type="button"
                  class="sort-btn"
                  [class.active]="userSorter.isActive('email')"
                  (click)="userSorter.toggle('email')"
                >
                  <span>Email</span>
                  <span class="sort-arrow">{{ userSorter.icon('email') }}</span>
                </button>
              </th>
              <th class="th-sortable" [attr.aria-sort]="userSorter.ariaSort('role')">
                <button
                  type="button"
                  class="sort-btn"
                  [class.active]="userSorter.isActive('role')"
                  (click)="userSorter.toggle('role')"
                >
                  <span>Rol</span>
                  <span class="sort-arrow">{{ userSorter.icon('role') }}</span>
                </button>
              </th>
              <th class="th-sortable" [attr.aria-sort]="userSorter.ariaSort('status')">
                <button
                  type="button"
                  class="sort-btn"
                  [class.active]="userSorter.isActive('status')"
                  (click)="userSorter.toggle('status')"
                >
                  <span>Estado</span>
                  <span class="sort-arrow">{{ userSorter.icon('status') }}</span>
                </button>
              </th>
            </tr>
          </thead>
          <tbody>
            @for (u of sortedUsers(); track u.id) {
              <tr>
                <td>{{ u.full_name }}</td>
                <td>{{ u.email }}</td>
                <td>
                  <span class="role-badge" [class.admin]="u.role === 'ADMIN'">
                    {{ u.role === 'ADMIN' ? 'Administrador' : 'Socio' }}
                  </span>
                </td>
                <td>{{ u.is_active ? 'Activo' : 'Inactivo' }}</td>
              </tr>
            }
          </tbody>
        </table>
      </section>

      <section class="card">
        <h2>Registrar Nuevo Integrante</h2>

        @if (feedbackMessage()) {
          <div class="feedback" [class.error]="isError()">
            {{ feedbackMessage() }}
          </div>
        }

        <form [formGroup]="userForm" (ngSubmit)="onCreateUser()" novalidate>
          <div class="field">
            <label for="full_name">Nombre y apellido</label>
            <input id="full_name" type="text" formControlName="full_name" placeholder="Ej. Juan Pérez" />
          </div>

          <div class="field">
            <label for="user_email">Correo electrónico</label>
            <input id="user_email" type="email" formControlName="email" placeholder="socio@districloud.com" />
          </div>

          <div class="field">
            <label for="user_password">Contraseña inicial (mín. 8 caracteres)</label>
            <input id="user_password" type="password" formControlName="password" />
          </div>

          <div class="field">
            <label for="role">Rol</label>
            <select id="role" formControlName="role">
              <option value="PARTNER">Socio (Operación diaria)</option>
              <option value="ADMIN">Administrador (Acceso completo)</option>
            </select>
          </div>

          <button type="submit" class="btn-save" [disabled]="userForm.invalid || isSaving()">
            {{ isSaving() ? 'Guardando...' : 'Crear usuario' }}
          </button>
        </form>
      </section>
    </div>
  `,
  styles: `
    .users-layout {
      display: grid;
      grid-template-columns: 1.5fr 1fr;
      gap: 1.5rem;
    }

    @media (max-width: 860px) {
      .users-layout {
        grid-template-columns: 1fr;
      }
    }

    .card {
      background: var(--dc-surface);
      border: 1px solid var(--dc-border);
      border-radius: 10px;
      padding: 1.4rem;
    }

    .card h2 {
      margin: 0 0 0.4rem;
      font-size: 1.15rem;
    }

    .hint {
      margin: 0 0 1rem;
      font-size: 0.88rem;
      color: var(--dc-muted);
    }

    .erp-table {
      width: 100%;
      border-collapse: collapse;
      font-size: 0.9rem;
    }

    .erp-table th,
    .erp-table td {
      text-align: left;
      padding: 0.65rem 0.5rem;
      border-bottom: 1px solid var(--dc-border);
    }

    .role-badge {
      font-size: 0.75rem;
      padding: 0.2rem 0.5rem;
      border-radius: 999px;
      background: #e2e8f0;
      font-weight: 600;
    }

    .role-badge.admin {
      background: #ede9fe;
      color: #5b21b6;
    }

    .feedback {
      padding: 0.65rem 0.8rem;
      border-radius: 8px;
      font-size: 0.86rem;
      margin-bottom: 1rem;
      background: #ecfdf5;
      color: #065f46;
      border: 1px solid #a7f3d0;
    }

    .feedback.error {
      background: #fef2f2;
      color: #b91c1c;
      border-color: #fecaca;
    }

    .field {
      display: flex;
      flex-direction: column;
      gap: 0.35rem;
      margin-bottom: 0.9rem;
    }

    .field label {
      font-size: 0.85rem;
      font-weight: 600;
    }

    .field input,
    .field select {
      padding: 0.55rem 0.7rem;
      border: 1px solid var(--dc-border);
      border-radius: 7px;
      font-size: 0.9rem;
    }

    .btn-save {
      width: 100%;
      padding: 0.65rem 1rem;
      background: var(--dc-accent);
      color: #ffffff;
      border: none;
      border-radius: 8px;
      font-weight: 600;
      cursor: pointer;
    }

    .btn-save:disabled {
      opacity: 0.6;
      cursor: not-allowed;
    }
  `,
})
export class UsersComponent implements OnInit {
  private readonly authService = inject(AuthService);
  private readonly fb = inject(FormBuilder);

  readonly users = signal<UserProfile[]>([]);
  readonly isSaving = signal(false);
  readonly feedbackMessage = signal<string | null>(null);
  readonly isError = signal(false);

  readonly userSorter = createTableSorter<UserProfile, 'full_name' | 'email' | 'role' | 'status'>({
    full_name: (a, b, f) => compareText(a.full_name, b.full_name) * f,
    email: (a, b, f) => compareText(a.email, b.email) * f,
    role: (a, b, f) => compareText(a.role, b.role) * f,
    status: (a, b, f) => compareText(a.is_active ? 'Activo' : 'Inactivo', b.is_active ? 'Activo' : 'Inactivo') * f,
  });
  readonly sortedUsers = computed(() => this.userSorter.sort(this.users()));

  readonly userForm = this.fb.nonNullable.group({
    full_name: ['', [Validators.required, Validators.minLength(2)]],
    email: ['', [Validators.required, Validators.email]],
    password: ['', [Validators.required, Validators.minLength(8)]],
    role: ['PARTNER' as UserRole, [Validators.required]],
  });

  ngOnInit(): void {
    this.loadUsers();
  }

  loadUsers(): void {
    this.authService.listUsers().subscribe({
      next: (list) => this.users.set(list),
    });
  }

  onCreateUser(): void {
    if (this.userForm.invalid || this.isSaving()) {
      return;
    }

    this.isSaving.set(true);
    this.feedbackMessage.set(null);

    this.authService.createUser(this.userForm.getRawValue()).subscribe({
      next: (created) => {
        this.isSaving.set(false);
        this.isError.set(false);
        this.feedbackMessage.set(`Usuario '${created.email}' creado correctamente.`);
        this.userForm.reset({ full_name: '', email: '', password: '', role: 'PARTNER' });
        this.loadUsers();
      },
      error: (err: unknown) => {
        this.isSaving.set(false);
        this.isError.set(true);
        if (err instanceof HttpErrorResponse && err.status === 409) {
          this.feedbackMessage.set('Ya existe un usuario registrado con ese correo electrónico.');
        } else {
          this.feedbackMessage.set('No se pudo crear el usuario. Verificá los datos ingresados.');
        }
      },
    });
  }
}
