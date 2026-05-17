import { Component, OnInit, OnDestroy, Output, EventEmitter } from '@angular/core';
import { Router } from '@angular/router';
import { Subject } from 'rxjs';
import { takeUntil } from 'rxjs/operators';
import { ProductService } from '../../core/services/product.service';
import { CartService } from '../../core/services/cart.service';
import { WishlistService } from '../../core/services/wishlist.service';
import { AuthService } from '../../core/services/auth.service';
import { SeoService } from '../../core/services/seo.service';
import { AnalyticsService } from '../../core/services/analytics.service';
import { Product } from '../../shared/models/product.model';

type SortOption = 'newest' | 'name' | 'price-asc' | 'price-desc';

@Component({
  selector: 'app-product-list',
  templateUrl: './product-list.component.html',
  styleUrls: ['./product-list.component.scss']
})
export class ProductListComponent implements OnInit, OnDestroy {

  @Output() addedToCart = new EventEmitter<void>();

  // Raw catalogue (after sold-out filter); `displayed` is the post-filter view.
  products: Product[] = [];
  displayed: Product[] = [];
  loading = true;
  error: string | null = null;

  // Filter state — all bound via ngModel from the template controls.
  searchTerm = '';
  selectedCategory = '';
  minPrice: number | null = null;
  maxPrice: number | null = null;
  sortBy: SortOption = 'newest';

  // Bounds for the price-range hint, derived once when products load.
  priceFloor = 0;
  priceCeiling = 0;
  categories: string[] = [];

  private destroy$ = new Subject<void>();

  constructor(
    private productService: ProductService,
    private router: Router,
    private cartService: CartService,
    public wishlist: WishlistService,
    public auth: AuthService,
    private seo: SeoService,
    private analytics: AnalyticsService,
  ) { }

  viewProduct(id: string): void {
    this.router.navigate(['/products', id]);
  }

  ngOnInit(): void {
    this.seo.setPage({
      title: 'Premium Laptops kaufen',
      description: 'OUDEH — handverlesene Premium-Laptops von Apple, Lenovo, Dell und mehr. Schneller Versand in Deutschland, kostenloser Versand und einfache Rückgabe.',
      type: 'website',
    });
    this.loadProducts();
  }

  ngOnDestroy(): void {
    this.destroy$.next();
    this.destroy$.complete();
  }

  loadProducts(): void {
    this.loading = true;
    this.error = null;

    this.productService.getProducts()
      .pipe(takeUntil(this.destroy$))
      .subscribe({
        next: (data) => {
          // Hide sold-out products from regular shoppers; admins keep seeing
          // them in the admin panel via their own loadProducts call.
          this.products = data.filter(p => (p.stock ?? 0) > 0);
          this.deriveFilterBounds();
          this.applyFilters();
          this.cleanCart();
          this.loading = false;
        },
        error: (err) => {
          this.error = 'Produkte konnten nicht geladen werden.';
          console.error('Error loading products:', err);
          this.loading = false;
        }
      });
  }

  /** Distinct categories + price extremes — populates the filter controls. */
  private deriveFilterBounds(): void {
    const cats = new Set<string>();
    let lo = Number.POSITIVE_INFINITY;
    let hi = 0;
    for (const p of this.products) {
      if (p.category) cats.add(p.category);
      if (p.price < lo) lo = p.price;
      if (p.price > hi) hi = p.price;
    }
    this.categories = Array.from(cats).sort();
    this.priceFloor = isFinite(lo) ? Math.floor(lo) : 0;
    this.priceCeiling = Math.ceil(hi);
  }

  /** Re-runs filtering+sorting whenever any control changes. Cheap enough to
   *  do client-side at this catalogue size — no need for backend search. */
  applyFilters(): void {
    const term = this.searchTerm.trim().toLowerCase();
    const cat = this.selectedCategory;
    const min = this.minPrice ?? -Infinity;
    const max = this.maxPrice ?? Infinity;

    let out = this.products.filter(p => {
      if (cat && p.category !== cat) return false;
      if (p.price < min || p.price > max) return false;
      if (term) {
        const haystack = `${p.name} ${p.description} ${p.category || ''}`.toLowerCase();
        if (!haystack.includes(term)) return false;
      }
      return true;
    });

    out = this.sortProducts(out, this.sortBy);
    this.displayed = out;
  }

  private sortProducts(list: Product[], by: SortOption): Product[] {
    const copy = [...list];
    switch (by) {
      case 'name':
        return copy.sort((a, b) => a.name.localeCompare(b.name, 'de'));
      case 'price-asc':
        return copy.sort((a, b) => a.price - b.price);
      case 'price-desc':
        return copy.sort((a, b) => b.price - a.price);
      case 'newest':
      default:
        // Stable: server already returns by insertion order; reverse for newest first.
        return copy.reverse();
    }
  }

  resetFilters(): void {
    this.searchTerm = '';
    this.selectedCategory = '';
    this.minPrice = null;
    this.maxPrice = null;
    this.sortBy = 'newest';
    this.applyFilters();
  }

  stockOf(product: Product): number {
    return product.stock ?? 0;
  }

  addToCart(product: Product): void {
    if (this.stockOf(product) <= 0) return;
    if (this.cartService.add(product)) {
      this.addedToCart.emit();
      this.analytics.trackAddToCart({
        id: product.id,
        name: product.name,
        price: Number(product.price) || 0,
        quantity: 1,
      });
    }
  }

  isInCart(productId: string): boolean {
    return this.cartService.has(productId);
  }

  toggleWishlist(product: Product, ev: Event): void {
    ev.stopPropagation();
    this.wishlist.toggle(product);
  }

  isWishlisted(productId: string): boolean {
    return this.wishlist.has(productId);
  }

  private cleanCart(): void {
    const cart = this.cartService.getItems();
    if (!cart.length) return;
    const availableIds = new Set(this.products.map(p => p.id));
    const filtered = cart.filter(p => availableIds.has(p.id));
    if (filtered.length !== cart.length) {
      this.cartService.setItems(filtered);
      this.addedToCart.emit();
    }
  }

  formatPrice(value: number): string {
    return new Intl.NumberFormat('de-DE', {
      style: 'currency',
      currency: 'EUR'
    }).format(value);
  }
}
