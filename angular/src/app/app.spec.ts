import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { App } from './app';

describe('App (DistriCloud ERP Shell)', () => {
  let httpMock: HttpTestingController;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [App],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();

    httpMock = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    httpMock.verify();
  });

  it('should create the app and distinguish Purchase Orders from Sale Orders', () => {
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

    expect(compiled.querySelector('h1')?.textContent).toContain('DistriCloud');
    expect(compiled.textContent).toContain('Pedidos de Compra');
    expect(compiled.textContent).toContain('Pedidos de Venta');
    expect(fixture.componentInstance.apiConnected()).toBe(true);
  });
});
