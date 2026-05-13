import { Component, OnInit } from '@angular/core';
import { firstValueFrom } from 'rxjs';
import {
  Ticket,
  TicketPriority,
  TicketService,
  TicketStatus,
} from '../../core/services/ticket.service';

type StatusFilter = TicketStatus | 'any';
type PriorityFilter = TicketPriority | 'any';

@Component({
  selector: 'app-admin-tickets',
  templateUrl: './admin-tickets.component.html',
  styleUrls: ['./admin-tickets.component.scss'],
})
export class AdminTicketsComponent implements OnInit {
  tickets: Ticket[] = [];
  selected: Ticket | null = null;
  loading = false;
  error = '';

  // Filters / search
  statusFilter: StatusFilter = 'open';
  priorityFilter: PriorityFilter = 'any';
  search = '';

  // Reply / actions
  reply = '';
  replying = false;
  newStatusOnReply: TicketStatus | '' = ''; // empty = backend default ("waiting_customer")

  // Inline status / priority update
  savingStatus = false;
  savingPriority = false;

  readonly statuses: TicketStatus[] = ['open', 'in_progress', 'waiting_customer', 'resolved', 'closed'];
  readonly priorities: TicketPriority[] = ['low', 'med', 'high'];

  constructor(private tickets$: TicketService) {}

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.loading = true;
    this.error = '';
    // Server-side filter for `open` is the most-common admin view; we
    // still re-filter client-side so the dropdown can flip without a
    // round-trip. For non-`open` filters we pass-through to let the
    // backend trim payload size.
    const filters =
      this.statusFilter !== 'any' && this.statusFilter !== 'open'
        ? { status: this.statusFilter }
        : {};
    this.tickets$.adminList(filters).subscribe({
      next: (resp) => {
        this.tickets = resp.items || [];
        this.loading = false;
        if (this.selected) {
          this.selected =
            this.tickets.find((t) => t.ticketId === this.selected!.ticketId) ?? null;
        }
      },
      error: () => {
        this.loading = false;
        this.error = 'Tickets konnten nicht geladen werden.';
      },
    });
  }

  get visible(): Ticket[] {
    let rows = this.tickets;
    if (this.statusFilter !== 'any') {
      rows = rows.filter((t) => t.status === this.statusFilter);
    }
    if (this.priorityFilter !== 'any') {
      rows = rows.filter((t) => t.priority === this.priorityFilter);
    }
    const q = this.search.trim().toLowerCase();
    if (q) {
      rows = rows.filter(
        (t) =>
          t.subject.toLowerCase().includes(q) ||
          (t.customerEmail || '').toLowerCase().includes(q) ||
          (t.orderId || '').toLowerCase().includes(q),
      );
    }
    return rows;
  }

  counts(status: TicketStatus): number {
    return this.tickets.filter((t) => t.status === status).length;
  }

  setStatusFilter(s: StatusFilter): void {
    this.statusFilter = s;
    // For the "open" tab we want to reload from the server (smaller payload).
    if (s === 'open' || s === 'any') this.load();
  }

  open(t: Ticket): void {
    this.selected = t;
    this.reply = '';
    this.newStatusOnReply = '';
  }

  async sendReply(): Promise<void> {
    if (!this.selected || this.replying) return;
    const text = this.reply.trim();
    if (!text) return;
    this.replying = true;
    try {
      const updated = await firstValueFrom(
        this.tickets$.adminReply(
          this.selected.ticketId,
          text,
          this.newStatusOnReply || undefined,
        ),
      );
      this.selected = updated;
      this.tickets = this.tickets.map((t) =>
        t.ticketId === updated.ticketId ? updated : t,
      );
      this.reply = '';
      this.newStatusOnReply = '';
    } catch {
      this.error = 'Antwort konnte nicht gesendet werden.';
    } finally {
      this.replying = false;
    }
  }

  async setStatus(s: TicketStatus): Promise<void> {
    if (!this.selected || this.savingStatus) return;
    this.savingStatus = true;
    try {
      const updated = await firstValueFrom(
        this.tickets$.adminUpdate(this.selected.ticketId, { status: s }),
      );
      this.selected = updated;
      this.tickets = this.tickets.map((t) =>
        t.ticketId === updated.ticketId ? updated : t,
      );
    } catch {
      this.error = 'Status konnte nicht geändert werden.';
    } finally {
      this.savingStatus = false;
    }
  }

  async setPriority(p: TicketPriority): Promise<void> {
    if (!this.selected || this.savingPriority) return;
    this.savingPriority = true;
    try {
      const updated = await firstValueFrom(
        this.tickets$.adminUpdate(this.selected.ticketId, { priority: p }),
      );
      this.selected = updated;
      this.tickets = this.tickets.map((t) =>
        t.ticketId === updated.ticketId ? updated : t,
      );
    } catch {
      this.error = 'Priorität konnte nicht geändert werden.';
    } finally {
      this.savingPriority = false;
    }
  }

  formatDate(iso: string | null | undefined): string {
    if (!iso) return '';
    return new Date(iso).toLocaleString('de-DE');
  }

  statusLabel(s: string): string {
    return ({
      open: 'Offen',
      in_progress: 'In Bearbeitung',
      waiting_customer: 'Wartet auf Kunden',
      resolved: 'Gelöst',
      closed: 'Geschlossen',
    } as Record<string, string>)[s] ?? s;
  }
}
