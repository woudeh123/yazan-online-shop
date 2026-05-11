import { Component, OnInit, OnDestroy, Output, EventEmitter } from '@angular/core';
import { ActivatedRoute } from '@angular/router';
import { firstValueFrom } from 'rxjs';
import { HttpErrorResponse } from '@angular/common/http';
import { ProductService } from '../../core/services/product.service';
import {
  OrderService,
  Order,
  UpdateOrderStatusRequest,
  FeedbackEntry,
} from '../../core/services/order.service';
import { AdminShopReview, ReviewService } from '../../core/services/review.service';
import { AdminCoupon, CouponService } from '../../core/services/coupon.service';
import { AdminToolsService, AuditEntry } from '../../core/services/admin-tools.service';
import { AuthService } from '../../core/services/auth.service';
import { Product } from '../../shared/models/product.model';

const MAX_IMAGES = 15;
const MAX_SIZE_MB = 10;
const ORDER_STATUSES: UpdateOrderStatusRequest['status'][] = [
  'pending', 'paid', 'shipped', 'delivered', 'returned', 'cancelled'
];
const CARRIERS = ['DHL', 'DPD', 'Hermes', 'UPS', 'GLS', 'FedEx'];

@Component({
  selector: 'app-admin',
  templateUrl: './admin.component.html',
  styleUrls: ['./admin.component.scss']
})
export class AdminComponent implements OnInit, OnDestroy {
  @Output() goBack = new EventEmitter<void>();

  products: Product[] = [];
  editingProduct: Product | null = null;

  orders: Order[] = [];
  ordersLoading = false;
  ordersError = '';
  expandedOrderId: string | null = null;

  // Per-order status edit state, keyed by orderId. Lives in the component so
  // an inline edit on one order doesn't clobber another row's draft.
  statusDraft: Record<string, {
    status: UpdateOrderStatusRequest['status'];
    trackingNumber: string;
    carrier: string;
    note: string;
    saving: boolean;
    error: string;
    success: string;
  }> = {};

  // Lazily-loaded feedback per order — fetched the first time the admin
  // expands an order's details so we don't slam the API on page load.
  feedbackByOrder: Record<string, FeedbackEntry[]> = {};
  feedbackLoading: Record<string, boolean> = {};

  readonly orderStatuses = ORDER_STATUSES;
  readonly carriers = CARRIERS;

  // Shop-wide reviews moderation: list of all reviews + their userId, plus
  // a per-row "deleting" flag so the UI can disable the delete button while
  // the request is in flight (avoids accidental double-clicks).
  shopReviews: AdminShopReview[] = [];
  shopReviewsLoading = false;
  shopReviewsError = '';
  reviewDeleting: Record<string, boolean> = {};

  // Coupons section
  coupons: AdminCoupon[] = [];
  couponsLoading = false;
  couponsError = '';
  couponDeleting: Record<string, boolean> = {};
  newCoupon = { code: '', type: 'percent' as 'percent' | 'fixed', value: 10, maxUses: null as number | null, expiresAt: '' };
  creatingCoupon = false;
  couponCreateError = '';

  // Refund state — keyed by orderId so two open rows don't share state
  refunding: Record<string, boolean> = {};
  refundError: Record<string, string> = {};

  // Audit log
  auditEntries: AuditEntry[] = [];
  auditLoading = false;

  // CSV export
  csvFrom = '';
  csvTo = '';
  csvDownloading = false;
  csvError = '';

  // Form fields
  formName = '';
  formPrice: number | null = null;
  formCost: number | null = null;
  formStock: number | null = null;
  formDescription = '';
  formCategory = '';
  formError = '';
  saving = false;

  // Image state
  uploadedImages: string[] = [];    // S3 URLs already uploaded
  pendingFiles: File[] = [];        // files chosen but not yet sent to S3
  pendingPreviews: string[] = [];   // local blob: URLs for preview
  readonly maxImages = MAX_IMAGES;

  // Set when the page was opened via a deep-link like /admin?order=<id>
  // (e.g. from the customer-note notification mail). The orders are loaded
  // async, so we remember the requested id and auto-expand once they arrive.
  private pendingFocusOrderId: string | null = null;

  constructor(
    private productService: ProductService,
    private orderService: OrderService,
    private reviewService: ReviewService,
    private couponService: CouponService,
    private adminTools: AdminToolsService,
    private route: ActivatedRoute,
    public auth: AuthService
  ) {}

  ngOnInit(): void {
    if (!this.auth.isAdmin) return;

    // Subscribe to queryParams (not snapshot) so we also pick up the value
    // when the router navigates after a delayed login redirect, and so a
    // user can paste a fresh deep-link into the URL without a full reload.
    this.route.queryParamMap.subscribe(params => {
      const requested = params.get('order');
      if (requested) {
        this.pendingFocusOrderId = requested;
        // If orders are already loaded, focus immediately. Otherwise
        // loadOrders() will pick up pendingFocusOrderId when it finishes.
        if (this.orders.length > 0) this.focusPendingOrder();
      }
    });

    this.loadProducts();
    this.loadOrders();
    this.loadShopReviews();
    this.loadCoupons();
  }

  loadCoupons(): void {
    this.couponsLoading = true;
    this.couponsError = '';
    this.couponService.list().subscribe({
      next: (cs) => { this.coupons = cs; this.couponsLoading = false; },
      error: () => { this.couponsError = 'Codes konnten nicht geladen werden.'; this.couponsLoading = false; },
    });
  }

  createCoupon(): void {
    if (this.creatingCoupon) return;
    const c = this.newCoupon;
    if (!c.code || c.code.trim().length < 3) {
      this.couponCreateError = 'Code muss mindestens 3 Zeichen haben.';
      return;
    }
    if (!c.value || c.value <= 0) {
      this.couponCreateError = 'Wert muss > 0 sein.';
      return;
    }
    this.creatingCoupon = true;
    this.couponCreateError = '';
    this.couponService.create({
      code: c.code.trim().toUpperCase(),
      type: c.type,
      value: c.value,
      maxUses: c.maxUses ?? undefined,
      expiresAt: c.expiresAt || undefined,
    }).subscribe({
      next: () => {
        this.creatingCoupon = false;
        this.newCoupon = { code: '', type: 'percent', value: 10, maxUses: null, expiresAt: '' };
        this.loadCoupons();
      },
      error: (err) => {
        this.creatingCoupon = false;
        this.couponCreateError = err?.error?.error || 'Anlegen fehlgeschlagen.';
      },
    });
  }

  deleteCoupon(code: string): void {
    if (this.couponDeleting[code]) return;
    if (!confirm(`Code "${code}" endgültig löschen?`)) return;
    this.couponDeleting[code] = true;
    this.couponService.delete(code).subscribe({
      next: () => {
        this.coupons = this.coupons.filter(c => c.code !== code);
        this.couponDeleting[code] = false;
      },
      error: () => {
        this.couponDeleting[code] = false;
        this.couponsError = 'Löschen fehlgeschlagen.';
      },
    });
  }

  // ── Refund ─────────────────────────────────────────────────────────────
  refundOrder(orderId: string, totalEur: number): void {
    if (this.refunding[orderId]) return;
    if (!confirm(
      `Bestellung #${orderId.slice(0, 8)} über € ${totalEur.toFixed(2)} erstatten?\n` +
      `Bei PayPal-Zahlungen wird das Geld automatisch zurückgebucht.`,
    )) return;
    this.refunding[orderId] = true;
    this.refundError[orderId] = '';
    this.adminTools.refundOrder(orderId).subscribe({
      next: () => {
        this.refunding[orderId] = false;
        // Reload orders so the row flips to "refunded" instantly
        this.loadOrders();
      },
      error: (err) => {
        this.refunding[orderId] = false;
        this.refundError[orderId] = err?.error?.error || 'Refund fehlgeschlagen.';
      },
    });
  }

  // ── Audit log (lazy-loaded on first scroll into view) ──────────────────
  loadAudit(): void {
    if (this.auditLoading) return;
    this.auditLoading = true;
    this.adminTools.listAudit().subscribe({
      next: (entries) => { this.auditEntries = entries; this.auditLoading = false; },
      error: () => { this.auditLoading = false; },
    });
  }

  // ── CSV export ─────────────────────────────────────────────────────────
  downloadCsv(): void {
    if (this.csvDownloading) return;
    this.csvDownloading = true;
    this.csvError = '';
    this.adminTools.downloadOrdersCsv(this.csvFrom || undefined, this.csvTo || undefined).subscribe({
      next: (blob) => {
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        const range = (this.csvFrom || 'all') + '_' + (this.csvTo || 'today');
        a.download = `oudeh-orders-${range}.csv`;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        URL.revokeObjectURL(url);
        this.csvDownloading = false;
      },
      error: () => {
        this.csvDownloading = false;
        this.csvError = 'Download fehlgeschlagen.';
      },
    });
  }

  loadShopReviews(): void {
    this.shopReviewsLoading = true;
    this.shopReviewsError = '';
    this.reviewService.adminList().subscribe({
      next: (rs) => {
        this.shopReviews = rs || [];
        this.shopReviewsLoading = false;
      },
      error: () => {
        this.shopReviewsError = 'Bewertungen konnten nicht geladen werden.';
        this.shopReviewsLoading = false;
      }
    });
  }

  deleteShopReview(userId: string): void {
    if (!userId || this.reviewDeleting[userId]) return;
    if (!confirm('Diese Bewertung wirklich endgültig löschen?')) return;
    this.reviewDeleting[userId] = true;
    this.reviewService.adminDelete(userId).subscribe({
      next: () => {
        this.shopReviews = this.shopReviews.filter(r => r.userId !== userId);
        this.reviewDeleting[userId] = false;
      },
      error: () => {
        this.reviewDeleting[userId] = false;
        this.shopReviewsError = 'Bewertung konnte nicht gelöscht werden.';
      }
    });
  }

  private focusPendingOrder(): void {
    if (!this.pendingFocusOrderId) return;
    const id = this.pendingFocusOrderId;
    if (!this.orders.find(o => o.orderId === id)) {
      // Orders not loaded yet, or the order isn't in this list — keep the
      // pending id so a later loadOrders() can retry.
      return;
    }
    this.pendingFocusOrderId = null;
    if (this.expandedOrderId !== id) this.toggleOrder(id);
    // After the row is rendered, scroll it into view so the recipient lands on
    // exactly the right context instead of having to scan the whole table.
    setTimeout(() => {
      const el = document.querySelector(`[data-order-id="${id}"]`);
      if (el) {
        el.scrollIntoView({ behavior: 'smooth', block: 'center' });
      }
    }, 200);
  }

  loadOrders(): void {
    this.ordersLoading = true;
    this.ordersError = '';
    this.orderService.listOrders().subscribe({
      next: (orders) => {
        this.orders = (orders || []).slice().sort((a, b) =>
          (b.createdAt || '').localeCompare(a.createdAt || '')
        );
        this.ordersLoading = false;
        // If we landed here via a deep-link (e.g. /admin?order=<id> from a
        // customer-note notification mail), expand and scroll to that order
        // now that the list is in memory.
        this.focusPendingOrder();
      },
      error: () => {
        this.ordersError = 'Bestellungen konnten nicht geladen werden.';
        this.ordersLoading = false;
      }
    });
  }

  toggleOrder(orderId: string): void {
    this.expandedOrderId = this.expandedOrderId === orderId ? null : orderId;
    if (this.expandedOrderId === orderId) {
      this.ensureStatusDraft(orderId);
      this.loadFeedback(orderId);
    }
  }

  private ensureStatusDraft(orderId: string): void {
    if (this.statusDraft[orderId]) return;
    const order = this.orders.find(o => o.orderId === orderId);
    this.statusDraft[orderId] = {
      status: (order?.orderStatus as UpdateOrderStatusRequest['status']) || 'pending',
      trackingNumber: order?.trackingNumber || '',
      carrier: order?.carrier || '',
      note: '',
      saving: false,
      error: '',
      success: '',
    };
  }

  loadFeedback(orderId: string): void {
    if (this.feedbackByOrder[orderId] !== undefined) return;
    this.feedbackLoading[orderId] = true;
    this.orderService.listFeedback(orderId).subscribe({
      next: (res) => {
        this.feedbackByOrder[orderId] = res.feedback || [];
        this.feedbackLoading[orderId] = false;
      },
      error: () => {
        this.feedbackByOrder[orderId] = [];
        this.feedbackLoading[orderId] = false;
      }
    });
  }

  saveStatus(orderId: string): void {
    const draft = this.statusDraft[orderId];
    if (!draft) return;
    if (draft.status === 'shipped' && !draft.trackingNumber.trim()) {
      draft.error = 'Bei Status "shipped" ist eine Sendungsnummer Pflicht.';
      return;
    }
    draft.saving = true;
    draft.error = '';
    draft.success = '';
    this.orderService.updateOrderStatus(orderId, {
      status: draft.status,
      trackingNumber: draft.trackingNumber.trim() || undefined,
      carrier: draft.carrier.trim() || undefined,
      note: draft.note.trim() || undefined,
    }).subscribe({
      next: () => {
        draft.saving = false;
        draft.success = 'Status aktualisiert.';
        draft.note = '';
        this.loadOrders();
      },
      error: (err: any) => {
        draft.saving = false;
        draft.error = err?.error?.error || 'Fehler beim Speichern.';
      }
    });
  }

  formatStars(rating: number): string {
    const r = Math.max(0, Math.min(5, Math.round(rating)));
    return '★'.repeat(r) + '☆'.repeat(5 - r);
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

  paymentBadge(status: string): string {
    switch ((status || '').toLowerCase()) {
      case 'completed':
      case 'paid': return 'admin__badge--paid';
      case 'pending': return 'admin__badge--pending';
      case 'failed': return 'admin__badge--failed';
      default: return '';
    }
  }

  orderStatusBadge(status: string): string {
    switch ((status || '').toLowerCase()) {
      case 'confirmed': return 'admin__badge--paid';
      case 'needs_refund_out_of_stock': return 'admin__badge--failed';
      case 'awaiting_payment':
      case 'created': return 'admin__badge--pending';
      default: return '';
    }
  }

  ngOnDestroy(): void {
    this.pendingPreviews.forEach(url => URL.revokeObjectURL(url));
  }

  loadProducts(): void {
    this.productService.getProducts().subscribe(p => this.products = p);
  }

  resetForm(): void {
    this.formName = '';
    this.formPrice = null;
    this.formCost = null;
    this.formStock = null;
    this.formDescription = '';
    this.formCategory = '';
    this.formError = '';
    this.editingProduct = null;
    this.pendingPreviews.forEach(url => URL.revokeObjectURL(url));
    this.pendingFiles = [];
    this.pendingPreviews = [];
    this.uploadedImages = [];
  }

  onFilesSelected(event: Event): void {
    const input = event.target as HTMLInputElement;
    const files = Array.from(input.files ?? []);
    input.value = ''; // allow re-selecting same file

    for (const file of files) {
      if (!file.type.startsWith('image/')) {
        this.formError = `${file.name}: nur Bilddateien erlaubt (JPG, PNG, WebP).`;
        return;
      }
      if (file.size > MAX_SIZE_MB * 1024 * 1024) {
        this.formError = `${file.name} ist zu groß (max. ${MAX_SIZE_MB} MB).`;
        return;
      }
    }

    const total = this.uploadedImages.length + this.pendingFiles.length + files.length;
    if (total > MAX_IMAGES) {
      this.formError = `Maximal ${MAX_IMAGES} Bilder pro Produkt.`;
      return;
    }

    for (const file of files) {
      this.pendingFiles.push(file);
      this.pendingPreviews.push(URL.createObjectURL(file));
    }
    this.formError = '';
  }

  removePending(index: number): void {
    URL.revokeObjectURL(this.pendingPreviews[index]);
    this.pendingFiles.splice(index, 1);
    this.pendingPreviews.splice(index, 1);
  }

  removeUploaded(index: number): void {
    this.uploadedImages.splice(index, 1);
  }

  async addProduct(): Promise<void> {
    if (!this.validateForm()) return;
    this.saving = true;

    try {
      const newUrls = await this.uploadPending();
      const images = [...this.uploadedImages, ...newUrls];

      this.productService.addProduct({
        name: this.formName.trim(),
        price: this.formPrice!,
        cost: this.formCost ?? 0,
        images,
        description: this.formDescription.trim(),
        category: this.formCategory.trim(),
        stock: this.formStock ?? 0
      }).subscribe({
        next: () => { this.saving = false; this.resetForm(); this.loadProducts(); },
        error: () => { this.saving = false; this.formError = 'Fehler beim Speichern.'; }
      });
    } catch (err) {
      this.saving = false;
      this.formError = err instanceof HttpErrorResponse && err.status === 403
        ? 'Keine Berechtigung. Bitte ab- und wieder anmelden.'
        : 'Fehler beim Hochladen der Bilder.';
    }
  }

  startEdit(product: Product): void {
    this.editingProduct = product;
    this.formName = product.name;
    this.formPrice = product.price;
    this.formCost = product.cost ?? null;
    this.formStock = product.stock ?? 0;
    this.formDescription = product.description;
    this.formCategory = product.category || '';
    this.formError = '';
    this.pendingPreviews.forEach(url => URL.revokeObjectURL(url));
    this.pendingFiles = [];
    this.pendingPreviews = [];
    this.uploadedImages = [...(product.images || [])];
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  async saveEdit(): Promise<void> {
    if (!this.editingProduct || !this.validateForm()) return;
    this.saving = true;

    try {
      const newUrls = await this.uploadPending();
      const images = [...this.uploadedImages, ...newUrls];

      this.productService.updateProduct({
        id: this.editingProduct.id,
        name: this.formName.trim(),
        price: this.formPrice!,
        cost: this.formCost ?? 0,
        images,
        description: this.formDescription.trim(),
        category: this.formCategory.trim(),
        stock: this.formStock ?? 0
      }).subscribe({
        next: () => { this.saving = false; this.resetForm(); this.loadProducts(); },
        error: () => { this.saving = false; this.formError = 'Fehler beim Speichern.'; }
      });
    } catch (err) {
      this.saving = false;
      this.formError = err instanceof HttpErrorResponse && err.status === 403
        ? 'Keine Berechtigung. Bitte ab- und wieder anmelden.'
        : 'Fehler beim Hochladen der Bilder.';
    }
  }

  cancelEdit(): void {
    this.resetForm();
  }

  deleteProduct(id: string): void {
    if (confirm('Dieses Produkt wirklich löschen?')) {
      this.productService.deleteProduct(id).subscribe({
        next: () => this.loadProducts(),
        error: () => this.formError = 'Fehler beim Löschen.'
      });
    }
  }

  formatPrice(value: number): string {
    return new Intl.NumberFormat('de-DE', {
      style: 'currency',
      currency: 'EUR'
    }).format(value);
  }

  private async uploadPending(): Promise<string[]> {
    const urls: string[] = [];
    for (const file of this.pendingFiles) {
      const presigned = await firstValueFrom(
        this.productService.getUploadUrl(file.name, file.type),
      );
      await firstValueFrom(this.productService.uploadToS3(presigned, file));
      urls.push(presigned.imageUrl);
    }
    return urls;
  }

  private validateForm(): boolean {
    if (!this.formName.trim()) {
      this.formError = 'Bitte einen Produktnamen eingeben.';
      return false;
    }
    if (!this.formPrice || this.formPrice <= 0) {
      this.formError = 'Bitte einen gültigen Preis eingeben.';
      return false;
    }
    if (this.uploadedImages.length === 0 && this.pendingFiles.length === 0) {
      this.formError = 'Bitte mindestens ein Produktbild hochladen.';
      return false;
    }
    if (!this.formDescription.trim()) {
      this.formError = 'Bitte eine Beschreibung eingeben.';
      return false;
    }
    this.formError = '';
    return true;
  }
}
