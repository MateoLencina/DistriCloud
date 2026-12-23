import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { App } from './app';
import { routes } from './app.routes';

describe('App (DistriCloud ERP Shell)', () => {
  let httpMock: HttpTestingController;

  beforeEach(async () => {
    localStorage.clear();
    localStorage.setItem('districloud_access_token', 'test-token');
    localStorage.setItem(
      'districloud_user',
      JSON.stringify({
        id: '11111111-1111-1111-1111-111111111111',
        full_name: 'Mateo Lencina',
        email: 'admin@districloud.com',
        role: 'ADMIN',
        is_active: true,
        created_at: '2026-12-23T12:00:00Z',
      }),
    );

    await TestBed.configureTestingModule({
      imports: [App],
      providers: [provideRouter(routes), provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();

    httpMock = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    httpMock.verify();
    localStorage.clear();
  });

  it('renders authenticated topbar with user info and API connection status', () => {
    const fixture = TestBed.createComponent(App);
    fixture.detectChanges();

    const req = httpMock.expectOne('http://localhost:8000/api/v1/system/overview');
    req.flush({
      app_name: 'DistriCloud API',
      version: '0.1.0',
      environment: 'test',
      cloud_ready: true,
      modules: [],
    });

    fixture.detectChanges();
    const compiled = fixture.nativeElement as HTMLElement;

    expect(compiled.textContent).toContain('DistriCloud');
    expect(compiled.textContent).toContain('Mateo Lencina (ADMIN)');
    expect(compiled.textContent).toContain('Integrantes');
    expect(fixture.componentInstance.apiConnected()).toBe(true);
  });
});
