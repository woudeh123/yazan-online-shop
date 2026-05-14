import { Component, OnInit } from '@angular/core';
import { TranslateService } from '@ngx-translate/core';
import { OrderService, Order, FeedbackEntry } from '../../core/services/order.service';

interface FeedbackDraft {
  rating: number;
  comment: string;
  submitting: boolean;
  error: string;
  success: string;
  existing: FeedbackEntry | null;
  loaded: boolean;
}

const CARRIER_TRACKING_URLS: Record<string, string> = {
  dhl: 'https://www.dhl.de/de/privatkunden/dhl-sendungsverfolgung.html?piececode={tn}',
  dpd: 'https://tracking.dpd.de/status/de_DE/parcel/{tn}',
  hermes: 'https://www.myhermes.de/empfangen/sendungsverfolgung/sendungsinformation/#{tn}',
  ups: 'https://www.ups.com/track?loc=de_DE&tracknum={tn}',
  gls: 'https://gls-group.com/DE/de/paketverfolgung?match={tn}',
  fedex: 'https://www.fedex.com/fedextrack/?trknbr={tn}',
};

@Component({
  selector: 'app-my-orders',
  templateUrl: './my-orders.component.html',
  styleUrls: ['./my-orders.component.scss']
})
export class MyOrdersComponent implements OnInit {
  orders: Order[] = [];
  loading = true;
  error = '';
  expandedId: string | null = null;
  feedbackDrafts: Record<string, FeedbackDraft> = {};
  // Per-order draft for the customer note. The map is keyed by orderId so two
  // expanded orders don't share state. Initialised lazily on first expand.
  noteDrafts: Record<string, { value: string; saving: boolean; saved: boolean; error: string }> = {};

  constructor(private orderService: OrderService, private t: TranslateService) {}

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.loading = true;
    this.error = '';
    this.orderService.listOrders().subscribe({
      next: (orders) => {
        this.orders = (orders || []).slice().sort((a, b) =>
          (b.createdAt || '').localeCompare(a.createdAt || '')
        );
        this.loading = false;
      },
      error: () => {
        this.error = this.t.instant('orders.loadFailed');
        this.loading = false;
      }
    });
  }

  toggle(id: string): void {
    this.expandedId = this.expandedId === id ? null : id;
    if (this.expandedId === id) {
      this.ensureFeedbackDraft(id);
      this.ensureNoteDraft(id);
    }
  }

  private ensureNoteDraft(orderId: string): void {
    if (this.noteDrafts[orderId]) return;
    const order = this.orders.find(o => o.orderId === orderId);
    this.noteDrafts[orderId] = {
      value: order?.customerNote || '',
      saving: false,
      saved: false,
      error: '',
    };
  }

  saveNote(orderId: string): void {
    const draft = this.noteDrafts[orderId];
    if (!draft || draft.saving) return;
    draft.saving = true;
    draft.error = '';
    draft.saved = false;
    this.orderService.updateOrderNote(orderId, draft.value.trim()).subscribe({
      next: (res) => {
        draft.saving = false;
        draft.saved = true;
        // Reflect the saved value back on the local order object so reopening
        // the panel later shows the persisted note instead of the old one.
        const order = this.orders.find(o => o.orderId === orderId);
        if (order) {
          order.customerNote = res.note;
          order.customerNoteUpdatedAt = res.updatedAt;
        }
      },
      error: (err) => {
        draft.saving = false;
        draft.error = err?.error?.error || this.t.instant('orders.noteSaveFailed');
      }
    });
  }

  private ensureFeedbackDraft(orderId: string): void {
    if (this.feedbackDrafts[orderId]) return;
    this.feedbackDrafts[orderId] = {
      rating: 5,
      comment: '',
      submitting: false,
      error: '',
      success: '',
      existing: null,
      loaded: false,
    };
    this.orderService.getMyFeedback(orderId).subscribe({
      next: (res) => {
        const draft = this.feedbackDrafts[orderId];
        draft.existing = res.feedback;
        draft.loaded = true;
        if (res.feedback) {
          draft.rating = res.feedback.rating;
          draft.comment = res.feedback.comment;
        }
      },
      error: () => {
        this.feedbackDrafts[orderId].loaded = true;
      }
    });
  }

  setRating(orderId: string, rating: number): void {
    const draft = this.feedbackDrafts[orderId];
    if (!draft || draft.existing) return;
    draft.rating = rating;
  }

  submitFeedback(orderId: string): void {
    const draft = this.feedbackDrafts[orderId];
    if (!draft || draft.submitting || draft.existing) return;
    if (draft.rating < 1 || draft.rating > 5) {
      draft.error = this.t.instant('orders.feedbackInvalidRating');
      return;
    }
    draft.submitting = true;
    draft.error = '';
    this.orderService.submitFeedback(orderId, draft.rating, draft.comment.trim()).subscribe({
      next: () => {
        draft.submitting = false;
        draft.success = 'Vielen Dank für dein Feedback!';
        draft.existing = {
          orderId,
          userId: '',
          rating: draft.rating,
          comment: draft.comment.trim(),
          createdAt: new Date().toISOString(),
        };
      },
      error: (err) => {
        draft.submitting = false;
        draft.error = err?.error?.error || this.t.instant('orders.feedbackSaveFailed');
      }
    });
  }

  canLeaveFeedback(order: Order): boolean {
    return ['delivered', 'returned'].includes((order.orderStatus || '').toLowerCase());
  }

  trackingUrl(order: Order): string | null {
    if (!order.trackingNumber) return null;
    const template = CARRIER_TRACKING_URLS[(order.carrier || '').toLowerCase()];
    if (!template) return null;
    return template.replace('{tn}', encodeURIComponent(order.trackingNumber));
  }

  formatPrice(value: number): string {
    return new Intl.NumberFormat('de-DE', {
      style: 'currency',
      currency: 'EUR'
    }).format(value ?? 0);
  }

  formatDate(value: string): string {
    if (!value) return '–';
    const d = new Date(value);
    if (isNaN(d.getTime())) return value;
    return d.toLocaleString('de-DE', {
      day: '2-digit', month: '2-digit', year: 'numeric',
      hour: '2-digit', minute: '2-digit'
    });
  }

  /** Translate a raw status string into the active language. Resolves via the
   *  i18n dictionary (`orderStatus.<key>`); if a translation key is missing
   *  ngx-translate returns the raw key, in which case we fall back to the
   *  original status string so the user never sees something like
   *  "orderStatus.weird_status". */
  statusLabelFor(status: string | undefined): string {
    const key = (status || '').toLowerCase();
    if (!key) return '–';
    const translationKey = `orderStatus.${key}`;
    const translated = this.t.instant(translationKey);
    return translated === translationKey ? status! : translated;
  }

  statusLabel(order: Order): string {
    return this.statusLabelFor(order.orderStatus);
  }

  paymentLabel(order: Order): string {
    const method = this.t.instant(
      order.paymentMethod === 'bank_transfer' ? 'payment.bankTransfer' : 'payment.paypal',
    );
    const status = order.paymentStatus === 'completed' || order.paymentStatus === 'paid'
      ? this.t.instant('payment.paid')
      : (order.paymentStatus || '–');
    return `${method} · ${status}`;
  }
}
