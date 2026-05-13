import {
  AfterViewChecked, Component, ElementRef, OnDestroy, OnInit, ViewChild,
} from '@angular/core';
import { firstValueFrom, Subscription, timer } from 'rxjs';
import {
  Ticket,
  TicketCategory,
  TicketPriority,
  TicketService,
} from '../../core/services/ticket.service';

interface Toast { id: number; message: string; tone: 'success' | 'error'; }

interface Confirmation {
  title: string; message: string; confirmLabel: string;
  tone: 'danger' | 'warn' | 'neutral'; run: () => Promise<void>;
}

const POLL_INTERVAL_MS = 25_000;

@Component({
  selector: 'app-support',
  templateUrl: './support.component.html',
  styleUrls: ['./support.component.scss'],
})
export class SupportComponent implements OnInit, AfterViewChecked, OnDestroy {
  @ViewChild('thread') threadRef?: ElementRef<HTMLDivElement>;

  tickets: Ticket[] = [];
  selected: Ticket | null = null;
  initialLoad = true;
  error = '';

  composerOpen = false;
  draft = this.blankDraft();
  draftAttachments: string[] = [];
  sending = false;
  draftUploading = false;

  reply = '';
  replyAttachments: string[] = [];
  replying = false;
  replyUploading = false;

  toasts: Toast[] = [];
  private toastId = 0;
  confirm: Confirmation | null = null;
  confirmBusy = false;

  private pollSub: Subscription | null = null;
  private threadShouldScroll = false;
  private lastMessageCount = 0;

  readonly categories: TicketCategory[] = [
    'general', 'payment', 'shipping', 'refund', 'product',
  ];
  readonly priorities: TicketPriority[] = ['low', 'med', 'high', 'urgent'];

  constructor(private tickets$: TicketService) {}

  ngOnInit(): void {
    this.load();
    this.pollSub = timer(POLL_INTERVAL_MS, POLL_INTERVAL_MS).subscribe(() => this.silentRefresh());
  }

  ngOnDestroy(): void { this.pollSub?.unsubscribe(); }

  ngAfterViewChecked(): void {
    if (this.threadShouldScroll && this.threadRef) {
      this.threadShouldScroll = false;
      const el = this.threadRef.nativeElement;
      el.scrollTop = el.scrollHeight;
    }
  }

  // ── Data ───────────────────────────────────────────────────────────────
  load(): void {
    this.initialLoad = true;
    this.fetch();
  }

  silentRefresh(): void { this.fetch(); }

  private fetch(): void {
    this.tickets$.myTickets().subscribe({
      next: (resp) => {
        this.tickets = resp.items || [];
        this.initialLoad = false;
        if (this.selected) {
          const fresh = this.tickets.find((t) => t.ticketId === this.selected!.ticketId);
          if (fresh) {
            const grew = fresh.messages.length > this.lastMessageCount;
            this.selected = fresh;
            if (grew) {
              this.lastMessageCount = fresh.messages.length;
              this.threadShouldScroll = true;
            }
          }
        }
      },
      error: () => {
        this.initialLoad = false;
        this.error = 'Tickets konnten nicht geladen werden.';
      },
    });
  }

  // ── Composer ───────────────────────────────────────────────────────────
  blankDraft(): {
    subject: string; category: TicketCategory; priority: TicketPriority;
    message: string; orderId: string;
  } {
    return {
      subject: '', category: 'general', priority: 'med', message: '', orderId: '',
    };
  }

  openComposer(): void {
    this.composerOpen = true;
    this.draft = this.blankDraft();
    this.draftAttachments = [];
  }

  cancelCompose(): void {
    this.composerOpen = false;
    this.draftAttachments = [];
  }

  async submit(): Promise<void> {
    if (this.sending) return;
    const subject = this.draft.subject.trim();
    const message = this.draft.message.trim();
    if (!subject || !message) {
      this.toast('Betreff und Nachricht sind Pflichtfelder.', 'error');
      return;
    }
    this.sending = true;
    try {
      const created = await firstValueFrom(this.tickets$.create({
        subject, message,
        category: this.draft.category, priority: this.draft.priority,
        orderId: this.draft.orderId.trim() || undefined,
        attachments: this.draftAttachments,
      }));
      this.tickets.unshift(created);
      this.composerOpen = false;
      this.open(created);
      this.toast('Ticket eröffnet.', 'success');
    } catch (e) {
      this.toast(this.extractError(e, 'Konnte nicht abgeschickt werden.'), 'error');
    } finally {
      this.sending = false;
    }
  }

  // ── Selection ──────────────────────────────────────────────────────────
  open(ticket: Ticket): void {
    this.selected = ticket;
    this.reply = '';
    this.replyAttachments = [];
    this.lastMessageCount = ticket.messages.length;
    this.threadShouldScroll = true;
  }

  // ── Reply ──────────────────────────────────────────────────────────────
  async sendReply(): Promise<void> {
    if (!this.selected || this.replying) return;
    const text = this.reply.trim();
    if (!text && this.replyAttachments.length === 0) return;
    this.replying = true;
    try {
      const updated = await firstValueFrom(
        this.tickets$.reply(this.selected.ticketId, text, this.replyAttachments),
      );
      this.selected = updated;
      this.tickets = this.tickets.map((t) =>
        t.ticketId === updated.ticketId ? updated : t,
      );
      this.reply = '';
      this.replyAttachments = [];
      this.threadShouldScroll = true;
      this.toast('Antwort gesendet.', 'success');
    } catch (e) {
      this.toast(this.extractError(e, 'Senden fehlgeschlagen.'), 'error');
    } finally {
      this.replying = false;
    }
  }

  // ── Close / reopen ─────────────────────────────────────────────────────
  closeTicket(): void {
    if (!this.selected) return;
    this.openConfirm({
      title: 'Ticket schließen?',
      message: 'Du kannst es später wieder öffnen, falls sich etwas ändert.',
      confirmLabel: 'Schließen',
      tone: 'warn',
      run: () => this.doSetStatus('closed'),
    });
  }

  reopenTicket(): void {
    if (!this.selected) return;
    this.openConfirm({
      title: 'Ticket wieder öffnen?',
      message: 'Das Support-Team wird wieder benachrichtigt.',
      confirmLabel: 'Wieder öffnen',
      tone: 'neutral',
      run: () => this.doSetStatus('open'),
    });
  }

  private async doSetStatus(status: 'closed' | 'open'): Promise<void> {
    if (!this.selected) return;
    try {
      const updated = await firstValueFrom(
        this.tickets$.customerSetStatus(this.selected.ticketId, status),
      );
      this.selected = updated;
      this.tickets = this.tickets.map((t) =>
        t.ticketId === updated.ticketId ? updated : t,
      );
      this.threadShouldScroll = true;
      this.toast(status === 'closed' ? 'Ticket geschlossen.' : 'Ticket wieder geöffnet.', 'success');
    } catch (e) {
      this.toast(this.extractError(e, 'Status konnte nicht geändert werden.'), 'error');
    }
  }

  // ── Attachments ────────────────────────────────────────────────────────
  async onComposerFile(event: Event): Promise<void> {
    const input = event.target as HTMLInputElement;
    const files = Array.from(input.files || []);
    if (!files.length) return;
    this.draftUploading = true;
    try {
      for (const file of files) {
        // Composer doesn't have a ticketId yet → we upload after creation.
        // For new-ticket attachments we use a placeholder ticketId="new" path —
        // the Lambda's upload-url endpoint takes a ticketId from the URL but
        // doesn't actually require an existing ticket; the path only scopes
        // the S3 key. We piggyback on customerUploadUrl with a throwaway id.
        const presigned = await firstValueFrom(
          this.tickets$.customerUploadUrl('new', file.name, file.type),
        );
        await firstValueFrom(this.tickets$.uploadToS3(presigned, file));
        this.draftAttachments.push(presigned.imageUrl);
      }
    } catch (e) {
      this.toast(this.extractError(e, 'Upload fehlgeschlagen.'), 'error');
    } finally {
      this.draftUploading = false;
      input.value = '';
    }
  }

  removeDraftAttachment(url: string): void {
    this.draftAttachments = this.draftAttachments.filter((u) => u !== url);
  }

  async onReplyFile(event: Event): Promise<void> {
    if (!this.selected) return;
    const input = event.target as HTMLInputElement;
    const files = Array.from(input.files || []);
    if (!files.length) return;
    this.replyUploading = true;
    try {
      for (const file of files) {
        const presigned = await firstValueFrom(
          this.tickets$.customerUploadUrl(this.selected.ticketId, file.name, file.type),
        );
        await firstValueFrom(this.tickets$.uploadToS3(presigned, file));
        this.replyAttachments.push(presigned.imageUrl);
      }
    } catch (e) {
      this.toast(this.extractError(e, 'Upload fehlgeschlagen.'), 'error');
    } finally {
      this.replyUploading = false;
      input.value = '';
    }
  }

  removeReplyAttachment(url: string): void {
    this.replyAttachments = this.replyAttachments.filter((u) => u !== url);
  }

  // ── UI helpers ─────────────────────────────────────────────────────────
  toast(message: string, tone: 'success' | 'error'): void {
    const id = ++this.toastId;
    this.toasts.push({ id, message, tone });
    setTimeout(() => {
      this.toasts = this.toasts.filter((t) => t.id !== id);
    }, 3500);
  }

  openConfirm(c: Confirmation): void { this.confirm = c; }
  closeConfirm(): void { this.confirm = null; }
  async runConfirm(): Promise<void> {
    if (!this.confirm || this.confirmBusy) return;
    this.confirmBusy = true;
    try { await this.confirm.run(); }
    finally { this.confirmBusy = false; this.confirm = null; }
  }

  formatDate(iso: string | null | undefined): string {
    if (!iso) return '';
    return new Date(iso).toLocaleString('de-DE', {
      day: '2-digit', month: '2-digit', year: 'numeric',
      hour: '2-digit', minute: '2-digit',
    });
  }
  formatTime(iso: string): string {
    return new Date(iso).toLocaleTimeString('de-DE', {
      hour: '2-digit', minute: '2-digit',
    });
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
  ticketIdShort(id: string): string { return id.slice(0, 8).toUpperCase(); }

  private extractError(e: unknown, fallback: string): string {
    const err = e as { status?: number; error?: { error?: string; message?: string } };
    const apiMsg = err?.error?.error || err?.error?.message;
    if (apiMsg) return apiMsg;
    if (err?.status === 401) return 'Bitte melde dich neu an.';
    if (err?.status === 403) return 'Keine Berechtigung.';
    if (err?.status === 429) return 'Zu viele Tickets. Antworte in einem bestehenden Thread.';
    return fallback;
  }
}
