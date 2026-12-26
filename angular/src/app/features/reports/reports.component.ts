import { CurrencyPipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { Component, OnInit, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { ReportsApiService } from '../../core/reports/reports-api.service';
import { ManagementReport } from '../../core/reports/reports.models';

@Component({
  selector: 'app-reports',
  imports: [FormsModule, CurrencyPipe, RouterLink],
  templateUrl: './reports.component.html',
  styleUrl: './reports.component.css',
})
export class ReportsComponent implements OnInit {
  private readonly reportsApi = inject(ReportsApiService);

  readonly report = signal<ManagementReport | null>(null);
  readonly isLoading = signal(false);
  readonly errorMessage = signal<string | null>(null);

  startDate = '';
  endDate = '';

  ngOnInit(): void {
    this.loadReport();
  }

  loadReport(): void {
    this.isLoading.set(true);
    this.errorMessage.set(null);
    this.reportsApi
      .getManagementReport({
        startDate: this.startDate || undefined,
        endDate: this.endDate || undefined,
      })
      .subscribe({
        next: (data) => {
          this.report.set(data);
          this.isLoading.set(false);
        },
        error: (err: unknown) => {
          this.isLoading.set(false);
          const msg =
            err instanceof HttpErrorResponse && err.error?.detail
              ? String(err.error.detail)
              : 'No se pudieron cargar los informes gerenciales.';
          this.errorMessage.set(msg);
        },
      });
  }

  applyCurrentMonth(): void {
    const now = new Date();
    const year = now.getFullYear();
    const month = String(now.getMonth() + 1).padStart(2, '0');
    const lastDay = new Date(year, now.getMonth() + 1, 0).getDate();
    this.startDate = `${year}-${month}-01`;
    this.endDate = `${year}-${month}-${String(lastDay).padStart(2, '0')}`;
    this.loadReport();
  }

  clearDates(): void {
    this.startDate = '';
    this.endDate = '';
    this.loadReport();
  }

  isNegative(value: string | number): boolean {
    return Number(value) < 0;
  }
}
