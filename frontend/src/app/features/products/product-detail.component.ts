import { Component, HostListener, OnDestroy, OnInit } from '@angular/core';
import { ActivatedRoute, Router } from '@angular/router';
import { ProductService } from '../../core/services/product.service';
import { CartService } from '../../core/services/cart.service';
import { SeoService } from '../../core/services/seo.service';
import { RecentlyViewedService } from '../../core/services/recently-viewed.service';
import { AnalyticsService } from '../../core/services/analytics.service';
import { Product } from '../../shared/models/product.model';

@Component({
  selector: 'app-product-detail',
  templateUrl: './product-detail.component.html',
  styleUrls: ['./product-detail.component.scss']
})
export class ProductDetailComponent implements OnInit, OnDestroy {
  product: Product | null = null;
  related: Product[] = [];
  loading = true;
  error: string | null = null;
  selectedImageIndex = 0;
  quantity = 1;
  zoomed = false;

  constructor(
    private route: ActivatedRoute,
    private router: Router,
    private productService: ProductService,
    private cartService: CartService,
    private seo: SeoService,
    private rv: RecentlyViewedService,
    private analytics: AnalyticsService,
  ) {}

  ngOnInit(): void {
    // Re-fetch every time the route param changes — covers the case where the
    // user clicks a "related product" without unmounting this component.
    this.route.paramMap.subscribe(params => {
      const id = params.get('id');
      if (!id) {
        this.router.navigate(['/products']);
        return;
      }
      this.loadProduct(id);
    });
  }

  ngOnDestroy(): void {
    // Avoid leaking the product JSON-LD into the next page Google crawls.
    this.seo.removeProductSchema();
  }

  private loadProduct(id: string): void {
    this.loading = true;
    this.error = null;
    this.product = null;
    this.related = [];
    this.selectedImageIndex = 0;
    this.quantity = 1;

    this.productService.getProductById(id).subscribe({
      next: (product) => {
        this.product = product;
        this.loading = false;
        // SEO + Open Graph: page title, meta description, share image, JSON-LD
        this.seo.setPage({
          title: product.name,
          description: product.description?.slice(0, 160) || product.name,
          imageUrl: product.images?.[0],
          type: 'product',
        });
        this.seo.setProductSchema(product);
        // Track for "Recently viewed" — done after successful load only.
        this.rv.push(product);
        // GA4 'view_item' — no-op until the user accepts analytics cookies.
        this.analytics.trackProductView({
          id: product.id,
          name: product.name,
          price: Number(product.price) || 0,
        });
      },
      error: () => {
        this.error = 'Produkt konnte nicht geladen werden.';
        this.loading = false;
      }
    });

    this.productService.getRelatedProducts(id).subscribe({
      next: (rs) => { this.related = rs; },
      error: () => { /* non-essential */ },
    });
  }

  goToProduct(id: string): void {
    this.router.navigate(['/products', id]);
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
    this.analytics.trackAddToCart({
      id: this.product.id,
      name: this.product.name,
      price: Number(this.product.price) || 0,
      quantity: qty,
    });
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
