import { Component, OnInit, OnDestroy, Output, EventEmitter } from '@angular/core';
import { firstValueFrom } from 'rxjs';
import { HttpErrorResponse } from '@angular/common/http';
import { ProductService } from '../../core/services/product.service';
import { OrderService, Order } from '../../core/services/order.service';
import { AuthService } from '../../core/services/auth.service';
import { Product } from '../../shared/models/product.model';

const MAX_IMAGES = 15;
const MAX_SIZE_MB = 10;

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

  // Form fields
  formName = '';
  formPrice: number | null = null;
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

  constructor(
    private productService: ProductService,
    private orderService: OrderService,
    public auth: AuthService
  ) {}

  ngOnInit(): void {
    if (this.auth.isAdmin) {
      this.loadProducts();
      this.loadOrders();
    }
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
      },
      error: () => {
        this.ordersError = 'Bestellungen konnten nicht geladen werden.';
        this.ordersLoading = false;
      }
    });
  }

  toggleOrder(orderId: string): void {
    this.expandedOrderId = this.expandedOrderId === orderId ? null : orderId;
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
      const { uploadUrl, imageUrl } = await firstValueFrom(
        this.productService.getUploadUrl(file.name, file.type)
      );
      await firstValueFrom(this.productService.uploadToS3(uploadUrl, file));
      urls.push(imageUrl);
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
