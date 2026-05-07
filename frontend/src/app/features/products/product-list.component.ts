import { Component, OnInit, OnDestroy, Output, EventEmitter } from '@angular/core';
import { Router } from '@angular/router';
import { Subject } from 'rxjs';
import { takeUntil } from 'rxjs/operators';
import { ProductService } from '../../core/services/product.service';
import { CartService } from '../../core/services/cart.service';
import { Product } from '../../shared/models/product.model';

@Component({
  selector: 'app-product-list',
  templateUrl: './product-list.component.html',
  styleUrls: ['./product-list.component.scss']
})
export class ProductListComponent implements OnInit, OnDestroy {

  @Output() addedToCart = new EventEmitter<void>();

  products: Product[] = [];
  loading = true;
  error: string | null = null;

  private destroy$ = new Subject<void>();

  constructor(private productService: ProductService, private router: Router, private cartService: CartService) { }

  viewProduct(id: string): void {
    this.router.navigate(['/products', id]);
  }

  ngOnInit(): void {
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

  stockOf(product: Product): number {
    return product.stock ?? 0;
  }

  addToCart(product: Product): void {
    if (this.stockOf(product) <= 0) return;
    if (this.cartService.add(product)) {
      this.addedToCart.emit();
    }
  }

  isInCart(productId: string): boolean {
    return this.cartService.has(productId);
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
