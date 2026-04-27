import { Component, OnInit, OnDestroy, Output, EventEmitter } from '@angular/core';
import { Router } from '@angular/router';
import { Subject } from 'rxjs';
import { takeUntil } from 'rxjs/operators';
import { ProductService } from '../../core/services/product.service';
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

  constructor(private productService: ProductService, private router: Router) { }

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
          this.products = data;
          this.loading = false;
        },
        error: (err) => {
          this.error = 'Produkte konnten nicht geladen werden.';
          console.error('Error loading products:', err);
          this.loading = false;
        }
      });
  }

  addToCart(product: Product): void {
    const cartStr = localStorage.getItem('cart');
    const cart: Product[] = cartStr ? JSON.parse(cartStr) : [];
    if (!cart.find(p => p.id === product.id)) {
      cart.push(product);
      localStorage.setItem('cart', JSON.stringify(cart));
      this.addedToCart.emit();
    }
  }

  isInCart(productId: string): boolean {
    const cartStr = localStorage.getItem('cart');
    const cart: Product[] = cartStr ? JSON.parse(cartStr) : [];
    return cart.some(p => p.id === productId);
  }

  formatPrice(value: number): string {
    return new Intl.NumberFormat('de-DE', {
      style: 'currency',
      currency: 'EUR'
    }).format(value);
  }
}
