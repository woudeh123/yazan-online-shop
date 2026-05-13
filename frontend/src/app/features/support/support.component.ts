import { Component, OnInit } from '@angular/core';
import { firstValueFrom } from 'rxjs';
import {
  Ticket,
  TicketCategory,
  TicketPriority,
  TicketService,
} from '../../core/services/ticket.service';

@Component({
  selector: 'app-support',
  templateUrl: './support.component.html',
  styleUrls: ['./support.component.scss'],
})
export class SupportComponent implements OnInit {
  tickets: Ticket[] = [];
  selected: Ticket | null = null;
  loading = false;
  error = '';

  composerOpen = false;
  draft = this.blankDraft();
  sending = false;

  reply = '';
  replying = false;

  readonly categories: TicketCategory[] = ['general', 'payment', 'shipping', 'refund', 'product'];
  readonly priorities: TicketPriority[] = ['low', 'med', 'high'];

  constructor(private tickets$: TicketService) {}

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.loading = true;
    this.error = '';
    this.tickets$.myTickets().subscribe({
      next: (resp) => {
        this.tickets = resp.items || [];
        this.loading = false;
        // Re-select the same ticket after refresh so the user doesn't
        // lose their place; fall back to first if it was deleted.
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

  blankDraft(): {
    subject: string;
    category: TicketCategory;
    priority: TicketPriority;
    message: string;
    orderId: string;
  } {
    return {
      subject: '',
      category: 'general',
      priority: 'med',
      message: '',
      orderId: '',
    };
  }

  openComposer(): void {
    this.composerOpen = true;
    this.draft = this.blankDraft();
  }

  cancelCompose(): void {
    this.composerOpen = false;
  }

  async submit(): Promise<void> {
    if (this.sending) return;
    const subject = this.draft.subject.trim();
    const message = this.draft.message.trim();
    if (!subject || !message) {
      // Make the silent validation visible — earlier UX swallowed it and the
      // submit button just greyed out with no explanation.
      this.error = 'Bitte fülle Betreff und Nachricht aus.';
      return;
    }
    this.sending = true;
    this.error = '';
    try {
      const created = await firstValueFrom(
        this.tickets$.create({
          subject,
          message,
          category: this.draft.category,
          priority: this.draft.priority,
          orderId: this.draft.orderId.trim() || undefined,
        }),
      );
      this.tickets.unshift(created);
      this.composerOpen = false;
      this.selected = created;
    } catch (e: unknown) {
      this.error = this.extractError(e, 'Konnte nicht abgeschickt werden.');
    } finally {
      this.sending = false;
    }
  }

  /**
   * Pull the user-facing message out of an HttpErrorResponse. The backend
   * returns `{error: "..."}` on 4xx — we surface that verbatim so the user
   * sees "ticket limit reached" instead of a generic "couldn't submit".
   */
  private extractError(e: unknown, fallback: string): string {
    const err = e as { status?: number; error?: { error?: string; message?: string } };
    const apiMsg = err?.error?.error || err?.error?.message;
    if (apiMsg) return apiMsg;
    if (err?.status === 401) return 'Bitte melde dich neu an.';
    if (err?.status === 403) return 'Keine Berechtigung. Eingeloggt?';
    if (err?.status === 429) return 'Zu viele Tickets. Antworte in einem bestehenden Thread.';
    return fallback;
  }

  open(ticket: Ticket): void {
    this.selected = ticket;
    this.reply = '';
  }

  async sendReply(): Promise<void> {
    if (!this.selected || this.replying) return;
    const text = this.reply.trim();
    if (!text) return;
    this.replying = true;
    try {
      const updated = await firstValueFrom(this.tickets$.reply(this.selected.ticketId, text));
      this.selected = updated;
      // Replace in the list view so the lastMessageAt sort stays correct.
      this.tickets = this.tickets.map((t) =>
        t.ticketId === updated.ticketId ? updated : t,
      );
      this.reply = '';
    } catch (e: unknown) {
      this.error = this.extractError(e, 'Antwort konnte nicht gesendet werden.');
    } finally {
      this.replying = false;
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
      waiting_customer: 'Wartet auf dich',
      resolved: 'Gelöst',
      closed: 'Geschlossen',
    } as Record<string, string>)[s] ?? s;
  }

  isThreadClosed(t: Ticket | null): boolean {
    return !!t && (t.status === 'resolved' || t.status === 'closed');
  }
}
