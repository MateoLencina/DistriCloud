import { HttpClient } from '@angular/common/http';
import { Injectable, computed, inject, signal } from '@angular/core';
import { Router } from '@angular/router';
import { Observable, tap } from 'rxjs';
import { environment } from '../../../environments/environment';
import {
  CreateUserRequest,
  LoginRequest,
  TokenResponse,
  UserProfile,
  UserRole,
} from './auth.models';

const TOKEN_STORAGE_KEY = 'districloud_access_token';
const USER_STORAGE_KEY = 'districloud_user';

@Injectable({ providedIn: 'root' })
export class AuthService {
  private readonly http = inject(HttpClient);
  private readonly router = inject(Router);
  private readonly baseUrl = `${environment.apiBaseUrl}/auth`;

  private readonly tokenSignal = signal<string | null>(this.readStoredToken());
  private readonly userSignal = signal<UserProfile | null>(this.readStoredUser());

  readonly currentUser = this.userSignal.asReadonly();
  readonly accessToken = this.tokenSignal.asReadonly();
  readonly isAuthenticated = computed(() => Boolean(this.tokenSignal() && this.userSignal()));
  readonly isAdmin = computed(() => this.userSignal()?.role === 'ADMIN');

  login(payload: LoginRequest): Observable<TokenResponse> {
    return this.http.post<TokenResponse>(`${this.baseUrl}/login`, payload).pipe(
      tap((response) => {
        localStorage.setItem(TOKEN_STORAGE_KEY, response.access_token);
        localStorage.setItem(USER_STORAGE_KEY, JSON.stringify(response.user));
        this.tokenSignal.set(response.access_token);
        this.userSignal.set(response.user);
      }),
    );
  }

  fetchMe(): Observable<UserProfile> {
    return this.http.get<UserProfile>(`${this.baseUrl}/me`).pipe(
      tap((profile) => {
        localStorage.setItem(USER_STORAGE_KEY, JSON.stringify(profile));
        this.userSignal.set(profile);
      }),
    );
  }

  listUsers(): Observable<UserProfile[]> {
    return this.http.get<UserProfile[]>(`${this.baseUrl}/users`);
  }

  createUser(payload: CreateUserRequest): Observable<UserProfile> {
    return this.http.post<UserProfile>(`${this.baseUrl}/users`, payload);
  }

  updateOwnProfile(fullName: string): Observable<UserProfile> {
    return this.http.put<UserProfile>(`${this.baseUrl}/me`, { full_name: fullName }).pipe(
      tap((profile) => {
        localStorage.setItem(USER_STORAGE_KEY, JSON.stringify(profile));
        this.userSignal.set(profile);
      }),
    );
  }

  changeOwnPassword(currentPassword: string, newPassword: string): Observable<UserProfile> {
    return this.http.put<UserProfile>(`${this.baseUrl}/me/password`, {
      current_password: currentPassword,
      new_password: newPassword,
    });
  }

  adminUpdateUser(
    userId: string,
    payload: { full_name?: string; role?: UserRole; is_active?: boolean },
  ): Observable<UserProfile> {
    return this.http.patch<UserProfile>(`${this.baseUrl}/users/${userId}`, payload);
  }

  logout(redirectToLogin = true): void {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
    localStorage.removeItem(USER_STORAGE_KEY);
    this.tokenSignal.set(null);
    this.userSignal.set(null);
    if (redirectToLogin) {
      void this.router.navigate(['/login']);
    }
  }

  private readStoredToken(): string | null {
    return localStorage.getItem(TOKEN_STORAGE_KEY);
  }

  private readStoredUser(): UserProfile | null {
    const raw = localStorage.getItem(USER_STORAGE_KEY);
    if (!raw) {
      return null;
    }
    try {
      return JSON.parse(raw) as UserProfile;
    } catch {
      localStorage.removeItem(USER_STORAGE_KEY);
      return null;
    }
  }
}
