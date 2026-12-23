import { HttpClient, provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { authInterceptor } from './auth.interceptor';
import { AuthService } from './auth.service';

describe('AuthService & authInterceptor', () => {
  let authService: AuthService;
  let http: HttpClient;
  let httpMock: HttpTestingController;

  beforeEach(() => {
    localStorage.clear();
    TestBed.configureTestingModule({
      providers: [
        provideRouter([]),
        provideHttpClient(withInterceptors([authInterceptor])),
        provideHttpClientTesting(),
      ],
    });

    authService = TestBed.inject(AuthService);
    http = TestBed.inject(HttpClient);
    httpMock = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    httpMock.verify();
    localStorage.clear();
  });

  it('stores JWT token on login, exposes signals, and attaches Bearer header via interceptor', () => {
    expect(authService.isAuthenticated()).toBe(false);

    authService.login({ email: 'admin@districloud.com', password: 'AdminPassword123!' }).subscribe();

    const loginReq = httpMock.expectOne('http://localhost:8000/api/v1/auth/login');
    expect(loginReq.request.method).toBe('POST');
    loginReq.flush({
      access_token: 'jwt-test-token',
      token_type: 'bearer',
      user: {
        id: '11111111-1111-1111-1111-111111111111',
        full_name: 'Mateo Admin',
        email: 'admin@districloud.com',
        role: 'ADMIN',
        is_active: true,
        created_at: '2026-12-23T12:00:00Z',
      },
    });

    expect(authService.isAuthenticated()).toBe(true);
    expect(authService.isAdmin()).toBe(true);
    expect(authService.currentUser()?.full_name).toBe('Mateo Admin');

    // Toda peticion subsiguiente lleva Authorization: Bearer automaticamente
    http.get('http://localhost:8000/api/v1/auth/me').subscribe();
    const meReq = httpMock.expectOne('http://localhost:8000/api/v1/auth/me');
    expect(meReq.request.headers.get('Authorization')).toBe('Bearer jwt-test-token');
    meReq.flush(authService.currentUser());

    authService.logout(false);
    expect(authService.isAuthenticated()).toBe(false);
    expect(authService.accessToken()).toBeNull();
  });
});
