import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { FiscalComponent } from './fiscal.component';

describe('FiscalComponent', () => {
  let httpMock: HttpTestingController;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [FiscalComponent],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();

    httpMock = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    httpMock.verify();
  });

  it('loads disabled default profile, enables ARCA Simulation mode and tests connection', () => {
    const fixture = TestBed.createComponent(FiscalComponent);
    const component = fixture.componentInstance;
    fixture.detectChanges();

    httpMock.expectOne('http://localhost:8000/api/v1/fiscal-profile').flush({
      id: 'fp1',
      is_fiscal_enabled: false,
      business_name: null,
      cuit: null,
      tax_condition: 'MONOTRIBUTO',
      point_of_sale: 1,
      gross_income_number: null,
      fiscal_address: null,
      activity_start_date: null,
      arca_environment: 'DISABLED',
      has_certificate: false,
      has_private_key: false,
      wsaa_token_valid: false,
      updated_at: '2026-12-27T12:00:00Z',
    });

    expect(component.isFiscalEnabled).toBe(false);
    expect(component.arcaEnvironment).toBe('DISABLED');

    component.isFiscalEnabled = true;
    component.businessName = 'DistriCloud Mayorista';
    component.cuit = '20123456786';
    component.taxCondition = 'RESPONSABLE_INSCRIPTO';
    component.arcaEnvironment = 'SIMULATION';
    component.onSave();

    const putReq = httpMock.expectOne('http://localhost:8000/api/v1/fiscal-profile');
    expect(putReq.request.method).toBe('PUT');
    expect(putReq.request.body.arca_environment).toBe('SIMULATION');
    putReq.flush({
      id: 'fp1',
      is_fiscal_enabled: true,
      business_name: 'DistriCloud Mayorista',
      cuit: '20-12345678-6',
      tax_condition: 'RESPONSABLE_INSCRIPTO',
      point_of_sale: 1,
      gross_income_number: null,
      fiscal_address: null,
      activity_start_date: null,
      arca_environment: 'SIMULATION',
      has_certificate: false,
      has_private_key: false,
      wsaa_token_valid: false,
      updated_at: '2026-12-27T12:05:00Z',
    });

    expect(component.cuit).toBe('20-12345678-6');

    component.onTestConnection();
    const testReq = httpMock.expectOne(
      'http://localhost:8000/api/v1/fiscal-profile/test-connection',
    );
    expect(testReq.request.method).toBe('POST');
    testReq.flush({
      ok: true,
      environment: 'SIMULATION',
      message: 'Conexión simulada activa.',
      token_expires_at: '2026-12-28T00:00:00Z',
    });
    expect(component.feedback()?.isError).toBe(false);
  });
});
