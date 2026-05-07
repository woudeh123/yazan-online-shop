import { Component, OnInit, Output, EventEmitter } from '@angular/core';
import { Router } from '@angular/router';
import { Product } from '../../shared/models/product.model';
import { ProductService } from '../../core/services/product.service';
import { CartService } from '../../core/services/cart.service';

interface CartItem extends Product {
  quantity: number;
}

@Component({
  selector: 'app-cart',
  templateUrl: './cart.component.html',
  styleUrls: ['./cart.component.scss']
})
export class CartComponent implements OnInit {

  @Output() goToCheckout = new EventEmitter<void>();
  @Output() goToProducts = new EventEmitter<void>();
  @Output() cartChanged = new EventEmitter<void>();

  items: CartItem[] = [];

  constructor(
    private router: Router,
    private productService: ProductService,
    private cartService: CartService
  ) {}

  ngOnInit(): void {
    this.loadCart();
  }

  loadCart(): void {
    const raw = this.cartService.getItems() as any[];
    this.items = raw.map(p => ({
      ...p,
      images: p.images ?? (p.image ? [p.image] : []),
      quantity: p.quantity ?? 1
    }));

    // Drop items that no longer exist or have run out of stock so the user
    // doesn't try to check out a product that will fail at order creation.
    // Also clamp quantities to the current stock so we never check out more
    // than is actually available.
    this.productService.getProducts().subscribe({
      next: (catalog) => {
        const stockById = new Map(catalog.map(p => [p.id, p.stock ?? 0]));
        const original = JSON.stringify(this.items);
        this.items = this.items
          .filter(item => (stockById.get(item.id) ?? 0) > 0)
          .map(item => {
            const max = stockById.get(item.id) ?? item.quantity;
            return { ...item, stock: max, quantity: Math.min(item.quantity, max) };
          });
        if (JSON.stringify(this.items) !== original) {
          this.saveCart();
        }
      },
      error: () => { /* offline / API failure — keep local cart as-is */ }
    });
  }

  removeItem(id: string): void {
    this.items = this.items.filter(item => item.id !== id);
    this.saveCart();
  }

  changeQuantity(item: CartItem, delta: number): void {
    const next = item.quantity + delta;
    const max = item.stock ?? next;
    if (next < 1) {
      this.removeItem(item.id);
      return;
    }
    item.quantity = Math.min(next, max);
    this.saveCart();
  }

  get subtotal(): number {
    return this.items.reduce((sum, item) => sum + item.price * item.quantity, 0);
  }

  get shipping(): number {
    return 0;
  }

  get total(): number {
    return this.subtotal + this.shipping;
  }

  formatPrice(value: number): string {
    return new Intl.NumberFormat('de-DE', {
      style: 'currency',
      currency: 'EUR'
    }).format(value);
  }

  checkout(): void {
    this.router.navigate(['/checkout']);
  }

  continueShopping(): void {
    this.router.navigate(['/products']);
  }

  private saveCart(): void {
    this.cartService.setItems(this.items);
    this.cartChanged.emit();
  }
}
