import {
  AfterViewChecked, Component, ElementRef, OnDestroy, OnInit, ViewChild,
} from '@angular/core';
import { firstValueFrom, Subscription, timer } from 'rxjs';
import {
  AdminTicketCreate,
  Ticket,
  TicketCategory,
  TicketPriority,
  TicketService,
  TicketStatus,
  TicketType,
} from '../../core/services/ticket.service';

type StatusFilter = TicketStatus | 'any';
type PriorityFilter = TicketPriority | 'any';
type SortKey = 'updated_desc' | 'updated_asc' | 'priority' | 'created_desc';

interface Toast { id: number; message: string; tone: 'success' | 'error'; }

interface Confirmation {
  title: string;
  message: string;
  confirmLabel: string;
  tone: 'danger' | 'warn' | 'neutral';
  run: () => Promise<void>;
}

const POLL_INTERVAL_MS = 20_000;
const PRIORITY_ORDER: Record<TicketPriority, number> = {
  urgent: 0, high: 1, med: 2, low: 3,
};

@Component({
  selector: 'app-admin-tickets',
  templateUrl: './admin-tickets.component.html',
  styleUrls: ['./admin-tickets.component.scss'],
})
export class AdminTicketsComponent implements OnInit, AfterViewChecked, OnDestroy {
  @ViewChild('thread') threadRef?: ElementRef<HTMLDivElement>;

  // Data
  tickets: Ticket[] = [];
  selected: Ticket | null = null;

  // UI state
  initialLoad = true;
  refreshing = false;
  error = '';

  // Top-level type tabs
  typeTab: TicketType = 'customer_support';

  // Filters
  statusFilter: StatusFilter = 'open';
  priorityFilter: PriorityFilter = 'any';
  search = '';
  sortKey: SortKey = 'updated_desc';

  // Reply
  reply = '';
  replying = false;
  newStatusOnReply: TicketStatus | '' = '';
  pendingAttachments: string[] = [];
  uploading = false;

  // Internal-ticket composer (admin-only ticket creation)
  composerOpen = false;
  composer = this.blankComposer();
  composerSaving = false;

  // Inline mutation flags
  savingStatus = false;
  savingPriority = false;

  // Toast + confirm
  toasts: Toast[] = [];
  private toastId = 0;
  confirm: Confirmation | null = null;
  confirmBusy = false;

  // Polling
  private pollSub: Subscription | null = null;
  private threadShouldScroll = false;
  private lastMessageCount = 0;

  readonly statuses: TicketStatus[] = [
    'open', 'in_progress', 'waiting_customer', 'resolved', 'closed',
  ];
  readonly priorities: TicketPriority[] = ['urgent', 'high', 'med', 'low'];
  readonly categories: TicketCategory[] = [
    'general', 'payment', 'shipping', 'refund', 'product',
  ];
  readonly types: TicketType[] = ['customer_support', 'internal'];

  constructor(private tickets$: TicketService) {}

  ngOnInit(): void {
    this.load();
    this.startPolling();
  }

  ngOnDestroy(): void {
    this.pollSub?.unsubscribe();
  }

  ngAfterViewChecked(): void {
    // Scroll the thread to the bottom only when new content arrived. Doing
    // it on every change-detection cycle would fight the user's manual
    // scrolling back through history.
    if (this.threadShouldScroll && this.threadRef) {
      this.threadShouldScroll = false;
      const el = this.threadRef.nativeElement;
      el.scrollTop = el.scrollHeight;
    }
  }

  // ── Data ───────────────────────────────────────────────────────────────
  private startPolling(): void {
    this.pollSub = timer(POLL_INTERVAL_MS, POLL_INTERVAL_MS).subscribe(() =>
      this.refresh(true),
    );
  }

  load(): void {
    this.initialLoad = true;
    this.refresh(false);
  }

  refresh(silent: boolean): void {
    this.refreshing = !silent;
    // Always fetch ALL tickets — no server-side `type` filter. The scan is
    // cheap at this scale, and pulling everything keeps `this.tickets` a
    // complete picture so the type tabs, status counts and the global
    // unread badge are all computed client-side from one source of truth.
    // (The earlier server-side type filter is what hid customer tickets
    // from the admin when a row had no ticketType.)
    this.tickets$.adminList({}).subscribe({
      next: (resp) => {
        const incoming = resp.items || [];
        this.tickets = incoming;
        this.initialLoad = false;
        this.refreshing = false;
        if (this.selected) {
          const fresh = incoming.find((t) => t.ticketId === this.selected!.ticketId);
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
        this.refreshing = false;
        if (!silent) this.error = 'Tickets konnten nicht geladen werden.';
      },
    });
  }

  // ── Filtering / sorting ───────────────────────────────────────────────
  /** Treat a missing/empty ticketType as customer_support — pre-redesign
   * rows have no ticketType and must still show up in the customer tab. */
  private typeOf(t: Ticket): TicketType {
    return (t.ticketType as TicketType) || 'customer_support';
  }

  /** Tickets matching the current top-level type tab. Defence-in-depth: we
   * filter client-side too, so even if the server returns mixed types the
   * admin always sees the right bucket. */
  private get typeScoped(): Ticket[] {
    return this.tickets.filter((t) => this.typeOf(t) === this.typeTab);
  }

  get visible(): Ticket[] {
    let rows = this.typeScoped;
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
          (t.orderId || '').toLowerCase().includes(q) ||
          t.ticketId.toLowerCase().includes(q),
      );
    }
    return [...rows].sort((a, b) => this.compare(a, b));
  }

  private compare(a: Ticket, b: Ticket): number {
    switch (this.sortKey) {
      case 'updated_asc':
        return (a.lastMessageAt || a.createdAt).localeCompare(b.lastMessageAt || b.createdAt);
      case 'priority':
        return PRIORITY_ORDER[a.priority] - PRIORITY_ORDER[b.priority];
      case 'created_desc':
        return b.createdAt.localeCompare(a.createdAt);
      case 'updated_desc':
      default:
        return (b.lastMessageAt || b.createdAt).localeCompare(a.lastMessageAt || a.createdAt);
    }
  }

  countByStatus(s: TicketStatus): number {
    // Counts reflect the active type tab so the sub-tab numbers match the list.
    return this.typeScoped.filter((t) => t.status === s).length;
  }

  unreadCount(): number {
    // From the admin's perspective, "unread" = customer wrote last AND
    // ticket is still open / in waiting_customer / in_progress. Counted
    // across BOTH ticket types so the header badge is a true global signal.
    return this.tickets.filter(
      (t) => t.lastMessageBy === 'customer' && t.status !== 'closed' && t.status !== 'resolved',
    ).length;
  }

  // ── Selection ─────────────────────────────────────────────────────────
  setTypeTab(t: TicketType): void {
    if (this.typeTab === t) return;
    this.typeTab = t;
    this.statusFilter = 'open';
    this.selected = null;
    this.lastMessageCount = 0;
    // No refetch needed — `this.tickets` already holds every ticket; the
    // type tabs and status sub-tabs are pure client-side views now.
  }

  setStatusFilter(s: StatusFilter): void {
    // Pure client-side filter — `visible` recomputes from `this.tickets`.
    this.statusFilter = s;
  }

  open(t: Ticket): void {
    this.selected = t;
    this.reply = '';
    this.newStatusOnReply = '';
    this.pendingAttachments = [];
    this.lastMessageCount = t.messages.length;
    this.threadShouldScroll = true;
  }

  // ── Reply ─────────────────────────────────────────────────────────────
  async sendReply(): Promise<void> {
    if (!this.selected || this.replying) return;
    const text = this.reply.trim();
    if (!text && this.pendingAttachments.length === 0) return;
    this.replying = true;
    try {
      const updated = await firstValueFrom(
        this.tickets$.adminReply(
          this.selected.ticketId, text, this.pendingAttachments,
          this.newStatusOnReply || undefined,
        ),
      );
      this.applyUpdate(updated);
      this.reply = '';
      this.pendingAttachments = [];
      this.newStatusOnReply = '';
      this.threadShouldScroll = true;
      this.toast('Antwort gesendet.', 'success');
    } catch (e) {
      this.toast(this.extractError(e, 'Senden fehlgeschlagen.'), 'error');
    } finally {
      this.replying = false;
    }
  }

  // ── Attachment upload ─────────────────────────────────────────────────
  async onFilePicked(event: Event): Promise<void> {
    if (!this.selected) return;
    const input = event.target as HTMLInputElement;
    const files = Array.from(input.files || []);
    if (!files.length) return;
    this.uploading = true;
    try {
      for (const file of files) {
        const presigned = await firstValueFrom(
          this.tickets$.adminUploadUrl(this.selected.ticketId, file.name, file.type),
        );
        await firstValueFrom(this.tickets$.uploadToS3(presigned, file));
        this.pendingAttachments.push(presigned.imageUrl);
      }
    } catch (e) {
      this.toast(this.extractError(e, 'Upload fehlgeschlagen.'), 'error');
    } finally {
      this.uploading = false;
      input.value = '';
    }
  }

  removePendingAttachment(url: string): void {
    this.pendingAttachments = this.pendingAttachments.filter((u) => u !== url);
  }

  // ── Status / priority ─────────────────────────────────────────────────
  async setStatus(s: TicketStatus): Promise<void> {
    if (!this.selected || this.savingStatus) return;

    const destructive = s === 'closed' || s === 'resolved';
    const reopening = (this.selected.status === 'closed' || this.selected.status === 'resolved')
      && (s === 'open' || s === 'in_progress');

    if (destructive || reopening) {
      this.openConfirm({
        title: reopening ? 'Ticket wieder öffnen?' : `Auf "${this.statusLabel(s)}" setzen?`,
        message: reopening
          ? 'Das Ticket wird wieder aktiv und der Kunde wird benachrichtigt.'
          : 'Der Kunde wird per E-Mail über den neuen Status informiert.',
        confirmLabel: reopening ? 'Wieder öffnen' : 'Bestätigen',
        tone: destructive ? 'danger' : 'warn',
        run: () => this.doSetStatus(s),
      });
      return;
    }
    return this.doSetStatus(s);
  }

  private async doSetStatus(s: TicketStatus): Promise<void> {
    if (!this.selected) return;
    this.savingStatus = true;
    try {
      const updated = await firstValueFrom(
        this.tickets$.adminUpdate(this.selected.ticketId, { status: s }),
      );
      this.applyUpdate(updated);
      this.threadShouldScroll = true;
      this.toast(`Status: ${this.statusLabel(s)}`, 'success');
    } catch (e) {
      this.toast(this.extractError(e, 'Status konnte nicht geändert werden.'), 'error');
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
      this.applyUpdate(updated);
      this.toast(`Priorität: ${p}`, 'success');
    } catch (e) {
      this.toast(this.extractError(e, 'Priorität konnte nicht geändert werden.'), 'error');
    } finally {
      this.savingPriority = false;
    }
  }

  // ── Internal composer ─────────────────────────────────────────────────
  blankComposer(): AdminTicketCreate {
    return {
      subject: '', message: '', category: 'general', priority: 'med',
      ticketType: 'internal', orderId: '',
    };
  }

  openComposer(): void {
    this.composer = this.blankComposer();
    this.composer.ticketType = this.typeTab;
    this.composerOpen = true;
  }

  async saveComposer(): Promise<void> {
    if (this.composerSaving) return;
    const subject = (this.composer.subject || '').trim();
    const message = (this.composer.message || '').trim();
    if (!subject || !message) {
      this.toast('Betreff und Nachricht sind Pflicht.', 'error');
      return;
    }
    if (this.composer.ticketType === 'customer_support'
      && (!this.composer.onBehalfOfUserId || !this.composer.customerEmail)) {
      this.toast('Für Kunden-Tickets: Cognito sub + E-Mail erforderlich.', 'error');
      return;
    }
    this.composerSaving = true;
    try {
      const created = await firstValueFrom(
        this.tickets$.adminCreate({ ...this.composer, subject, message }),
      );
      this.tickets.unshift(created);
      this.composerOpen = false;
      this.open(created);
      this.toast('Ticket erstellt.', 'success');
    } catch (e) {
      this.toast(this.extractError(e, 'Ticket konnte nicht erstellt werden.'), 'error');
    } finally {
      this.composerSaving = false;
    }
  }

  // ── Helpers ───────────────────────────────────────────────────────────
  private applyUpdate(updated: Ticket): void {
    this.selected = updated;
    this.tickets = this.tickets.map((t) =>
      t.ticketId === updated.ticketId ? updated : t,
    );
  }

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
    try {
      await this.confirm.run();
    } finally {
      this.confirmBusy = false;
      this.confirm = null;
    }
  }

  isUnread(t: Ticket): boolean {
    return t.lastMessageBy === 'customer'
      && t.status !== 'closed' && t.status !== 'resolved'
      && (!this.selected || this.selected.ticketId !== t.ticketId);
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
      waiting_customer: 'Wartet auf Kunden',
      resolved: 'Gelöst',
      closed: 'Geschlossen',
    } as Record<string, string>)[s] ?? s;
  }

  ticketIdShort(id: string): string {
    return id.slice(0, 8).toUpperCase();
  }

  private extractError(e: unknown, fallback: string): string {
    const err = e as { status?: number; error?: { error?: string; message?: string } };
    return err?.error?.error || err?.error?.message || fallback;
  }
}
