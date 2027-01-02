import { CurrencyPipe, DatePipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { CommercialApiService } from '../../core/commercial/commercial-api.service';
import {
  AgendaItem,
  AgendaItemKind,
  AgendaOverview,
  AgendaUrgencyStatus,
  agendaKindLabel,
  agendaUrgencyLabel,
} from '../../core/commercial/commercial.models';
import { PurchasesApiService } from '../../core/purchases/purchases-api.service';
import { Supplier } from '../../core/purchases/purchases.models';
import { SalesApiService } from '../../core/sales/sales-api.service';
import { Customer } from '../../core/sales/sales.models';
import {
  ConfirmDialogComponent,
  ConfirmDialogState,
} from '../../shared/confirm-dialog.component';

function localIsoDate(): string {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, '0');
  const d = String(now.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

@Component({
  selector: 'app-agenda',
  imports: [FormsModule, CurrencyPipe, DatePipe, ConfirmDialogComponent],
  templateUrl: './agenda.component.html',
  styleUrl: './agenda.component.css',
})
export class AgendaComponent implements OnInit {
  private readonly commercialApi = inject(CommercialApiService);
  private readonly salesApi = inject(SalesApiService);
  private readonly purchasesApi = inject(PurchasesApiService);

  readonly overview = signal<AgendaOverview>({
    reference_day: localIsoDate(),
    overdue_count: 0,
    today_count: 0,
    upcoming_7d_count: 0,
    completed_count: 0,
    pending_total_amount: '0.00',
    overdue_total_amount: '0.00',
    items: [],
  });
  readonly customers = signal<Customer[]>([]);
  readonly suppliers = signal<Supplier[]>([]);

  readonly filterUrgency = signal<'' | AgendaUrgencyStatus>('');
  readonly filterKind = signal<'' | AgendaItemKind>('');
  readonly showCompleted = signal<boolean>(false);

  readonly showForm = signal<boolean>(false);
  readonly editingId = signal<string | null>(null);
  formTitle = '';
  formKind: AgendaItemKind = 'CHECK';
  formDueDate = localIsoDate();
  formAmount: number | null = null;
  formPartyType: 'NONE' | 'CUSTOMER' | 'SUPPLIER' = 'NONE';
  formCustomerId = '';
  formSupplierId = '';
  formNotes = '';

  readonly isSubmitting = signal(false);
  readonly feedback = signal<{ text: string; isError: boolean } | null>(null);
  readonly pendingConfirmation = signal<ConfirmDialogState | null>(null);

  readonly visibleItems = computed<AgendaItem[]>(() => {
    const urg = this.filterUrgency();
    const kind = this.filterKind();
    const incDone = this.showCompleted() || urg === 'COMPLETED';
    return this.overview().items.filter((item) => {
      if (!incDone && item.is_completed) return false;
      if (urg && item.urgency !== urg) return false;
      if (kind && item.kind !== kind) return false;
      return true;
    });
  });

  ngOnInit(): void {
    this.loadAgenda();
    this.salesApi.listCustomers().subscribe({ next: (c) => this.customers.set(c) });
    this.purchasesApi.listSuppliers().subscribe({ next: (s) => this.suppliers.set(s) });
  }

  loadAgenda(): void {
    this.commercialApi.listAgenda({ includeCompleted: true }).subscribe({
      next: (ov) => this.overview.set(ov),
    });
  }

  kindLabel(kind: AgendaItemKind): string {
    return agendaKindLabel(kind);
  }

  urgencyText(item: AgendaItem): string {
    return agendaUrgencyLabel(item);
  }

  toggleUrgencyFilter(target: AgendaUrgencyStatus): void {
    if (this.filterUrgency() === target) {
      this.filterUrgency.set('');
    } else {
      this.filterUrgency.set(target);
      if (target === 'COMPLETED') {
        this.showCompleted.set(true);
      }
    }
  }

  openNewForm(): void {
    this.editingId.set(null);
    this.formTitle = '';
    this.formKind = 'CHECK';
    this.formDueDate = this.overview().reference_day || localIsoDate();
    this.formAmount = null;
    this.formPartyType = 'NONE';
    this.formCustomerId = '';
    this.formSupplierId = '';
    this.formNotes = '';
    this.showForm.set(true);
  }

  openEditForm(item: AgendaItem): void {
    this.editingId.set(item.id);
    this.formTitle = item.title;
    this.formKind = item.kind;
    this.formDueDate = item.due_date;
    this.formAmount = item.amount !== null ? Number(item.amount) : null;
    if (item.customer_id) {
      this.formPartyType = 'CUSTOMER';
      this.formCustomerId = item.customer_id;
      this.formSupplierId = '';
    } else if (item.supplier_id) {
      this.formPartyType = 'SUPPLIER';
      this.formSupplierId = item.supplier_id;
      this.formCustomerId = '';
    } else {
      this.formPartyType = 'NONE';
      this.formCustomerId = '';
      this.formSupplierId = '';
    }
    this.formNotes = item.notes ?? '';
    this.showForm.set(true);
  }

  submitForm(): void {
    const cleanTitle = this.formTitle.trim();
    if (cleanTitle.length < 2 || !this.formDueDate || this.isSubmitting()) {
      return;
    }

    const payload = {
      title: cleanTitle,
      kind: this.formKind,
      due_date: this.formDueDate,
      amount:
        this.formAmount !== null && this.formAmount !== undefined && String(this.formAmount) !== ''
          ? Number(this.formAmount)
          : null,
      customer_id:
        this.formPartyType === 'CUSTOMER' && this.formCustomerId ? this.formCustomerId : null,
      supplier_id:
        this.formPartyType === 'SUPPLIER' && this.formSupplierId ? this.formSupplierId : null,
      notes: this.formNotes.trim() || null,
    };

    this.isSubmitting.set(true);
    const editId = this.editingId();
    const req$ = editId
      ? this.commercialApi.updateAgendaItem(editId, payload)
      : this.commercialApi.createAgendaItem(payload);

    req$.subscribe({
      next: () => {
        this.isSubmitting.set(false);
        this.showForm.set(false);
        this.loadAgenda();
        this.feedback.set({
          text: editId ? 'Recordatorio actualizado.' : 'Vencimiento / tarea agendada con éxito.',
          isError: false,
        });
      },
      error: (err: HttpErrorResponse) => {
        this.isSubmitting.set(false);
        this.feedback.set({
          text: err.error?.detail ?? 'No se pudo guardar el ítem en la Agenda.',
          isError: true,
        });
      },
    });
  }

  toggleCompleted(item: AgendaItem): void {
    this.commercialApi.setAgendaCompleted(item.id, !item.is_completed).subscribe({
      next: () => this.loadAgenda(),
    });
  }

  requestDelete(item: AgendaItem): void {
    this.pendingConfirmation.set({
      title: 'Eliminar de la Agenda',
      message: `¿Confirmás eliminar '${item.title}' de la agenda operativa?`,
      confirmLabel: 'Sí, eliminar',
      cancelLabel: 'Cancelar',
      onConfirm: () => {
        this.isSubmitting.set(true);
        this.commercialApi.deleteAgendaItem(item.id).subscribe({
          next: () => {
            this.isSubmitting.set(false);
            this.pendingConfirmation.set(null);
            this.loadAgenda();
          },
          error: () => {
            this.isSubmitting.set(false);
            this.pendingConfirmation.set(null);
          },
        });
      },
    });
  }
}
