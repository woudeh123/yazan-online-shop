import { Component, HostListener, OnInit } from '@angular/core';
import { ActivatedRoute, Router } from '@angular/router';
import { ProductService } from '../../core/services/product.service';
import { CartService } from '../../core/services/cart.service';
import { Product } from '../../shared/models/product.model';

@Component({
  selector: 'app-product-detail',
  templateUrl: './product-detail.component.html',
  styleUrls: ['./product-detail.component.scss']
})
export class ProductDetailComponent implements OnInit {
  product: Product | null = null;
  loading = true;
  error: string | null = null;
  selectedImageIndex = 0;
  quantity = 1;
  zoomed = false;

  constructor(
    private route: ActivatedRoute,
    private router: Router,
    private productService: ProductService,
    private cartService: CartService
  ) {}

  ngOnInit(): void {
    const id = this.route.snapshot.paramMap.get('id');
    if (!id) {
      this.router.navigate(['/products']);
      return;
    }
    this.productService.getProductById(id).subscribe({
      next: (product) => {
        this.product = product;
        this.loading = false;
      },
      error: () => {
        this.error = 'Produkt konnte nicht geladen werden.';
        this.loading = false;
      }
    });
  }

  selectImage(index: number): void {
    this.selectedImageIndex = index;
  }

  prevImage(): void {
    if (!this.product) return;
    this.selectedImageIndex =
      (this.selectedImageIndex - 1 + this.product.images.length) % this.product.images.length;
  }

  nextImage(): void {
    if (!this.product) return;
    this.selectedImageIndex =
      (this.selectedImageIndex + 1) % this.product.images.length;
  }

  get stock(): number {
    return this.product?.stock ?? 0;
  }

  get isSoldOut(): boolean {
    return this.stock <= 0;
  }

  changeQuantity(delta: number): void {
    const next = this.quantity + delta;
    if (next < 1) return;
    if (next > this.stock) return;
    this.quantity = next;
  }

  addToCart(): void {
    if (!this.product || this.isSoldOut) return;
    const qty = Math.min(Math.max(1, this.quantity), this.stock);
    this.cartService.add(this.product, qty);
  }

  isInCart(): boolean {
    if (!this.product) return false;
    return this.cartService.has(this.product.id);
  }

  toggleZoom(): void {
    if (this.product && this.product.images.length > 0) {
      this.zoomed = !this.zoomed;
    }
  }

  closeZoom(): void {
    this.zoomed = false;
  }

  // Keyboard shortcuts only fire while the lightbox is open. The handler is
  // attached at document scope (HostListener('document:keydown')) so it works
  // even when no element inside the lightbox has focus.
  @HostListener('document:keydown', ['$event'])
  onKeyboardNav(ev: KeyboardEvent): void {
    if (!this.zoomed) return;
    if (ev.key === 'Escape') {
      this.closeZoom();
    } else if (ev.key === 'ArrowLeft') {
      this.prevImage();
    } else if (ev.key === 'ArrowRight') {
      this.nextImage();
    }
  }

  goBack(): void {
    this.router.navigate(['/products']);
  }

  formatPrice(value: number): string {
    return new Intl.NumberFormat('de-DE', {
      style: 'currency',
      currency: 'EUR'
    }).format(value);
  }
}
