import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { LoginComponent } from './login.component';

describe('LoginComponent', () => {
  let httpMock: HttpTestingController;

  beforeEach(async () => {
    localStorage.clear();
    await TestBed.configureTestingModule({
      imports: [LoginComponent],
      providers: [provideRouter([]), provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();

    httpMock = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    httpMock.verify();
    localStorage.clear();
  });

  it('keeps form invalid until email and >=8 char password are provided, and handles 401', () => {
    const fixture = TestBed.createComponent(LoginComponent);
    const component = fixture.componentInstance;
    fixture.detectChanges();

    expect(component.loginForm.invalid).toBe(true);

    component.loginForm.setValue({
      email: 'admin@districloud.com',
      password: 'wrongpassword',
    });
    expect(component.loginForm.valid).toBe(true);

    component.onSubmit();
    const req = httpMock.expectOne('http://localhost:8000/api/v1/auth/login');
    req.flush({ detail: 'Invalid' }, { status: 401, statusText: 'Unauthorized' });

    fixture.detectChanges();
    expect(component.errorMessage()).toContain('incorrectos');
  });
});
