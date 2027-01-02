import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { ReportsComponent } from './reports.component';

describe('ReportsComponent', () => {
  let httpMock: HttpTestingController;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [ReportsComponent],
      providers: [provideRouter([]), provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();

    httpMock = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    httpMock.verify();
  });

  it('loads and displays Net Profit, Receivables, Cash Flow, Stock Alerts and Rankings', () => {
    const fixture = TestBed.createComponent(ReportsComponent);
    fixture.detectChanges();

    const req = httpMock.expectOne('http://localhost:8000/api/v1/reports/management');
    req.flush({
      start_date: null,
      end_date: null,
      profit: {
        delivered_orders_count: 3,
        delivered_sales_revenue: '25000.00',
        cost_of_goods_sold: '15000.00',
        gross_profit: '10000.00',
        operating_expenses: '2200.00',
        net_profit: '7800.00',
        expenses_by_category: [{ category_name: 'Combustible', total_amount: '2200.00' }],
      },
      credit_balances: {
        total_receivable_from_customers: '6500.00',
        total_payable_to_suppliers: '4000.00',
        net_credit_position: '2500.00',
        debtor_customers: [
          {
            customer_id: 'c1',
            customer_name: 'Kiosco El Sol',
            pending_orders_count: 1,
            pending_balance: '6500.00',
          },
        ],
        creditor_suppliers: [],
      },
      cash_flow: {
        total_cash_balance: '18000.00',
        period_inflows: '18500.00',
        period_outflows: '2200.00',
        net_cash_flow: '16300.00',
        accounts: [
          {
            account_id: 'a1',
            name: 'Caja (Efectivo)',
            account_type: 'CASH',
            current_balance: '18000.00',
          },
        ],
      },
      stock_valuation: {
        total_positive_units: 40,
        valuation_at_cost: '24000.00',
        valuation_at_sale_price: '36000.00',
        potential_gross_profit: '12000.00',
        attention_products: [
          {
            product_id: 'p2',
            code: '2',
            name: 'Chicle Menta',
            current_stock: -2,
            alert_type: 'NEGATIVE_RECOUNT',
          },
        ],
      },
      rankings: {
        top_products: [
          {
            product_id: 'p1',
            product_code: '1',
            product_name: 'Alfajor Triple',
            units_sold: 25,
            net_revenue: '25000.00',
            estimated_gross_profit: '10000.00',
          },
        ],
        top_customers: [
          {
            customer_id: 'c1',
            customer_name: 'Kiosco El Sol',
            delivered_orders_count: 3,
            total_purchased: '25000.00',
          },
        ],
      },
    });

    fixture.detectChanges();
    const html = (fixture.nativeElement as HTMLElement).textContent ?? '';
    expect(html).toContain('GANANCIA NETA REAL');
    expect(html).toContain('31.2% neto');
    expect(html).toContain('Margen bruto sobre precio de venta: 40%');
    expect(html).toContain('Margen pot.: 33.3%');
    expect(html).toContain('40%');
    expect(html).toContain('Combustible');
    expect(html).toContain('Kiosco El Sol');
    expect(html).toContain('Negativo (Recontar físico)');
    expect(html).toContain('Alfajor Triple');
  });
});
