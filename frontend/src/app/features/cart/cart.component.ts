import { Component, OnInit, Output, EventEmitter } from '@angular/core';
import { Router } from '@angular/router';
import { Product } from '../../shared/models/product.model';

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

  constructor(private router: Router) {}

  ngOnInit(): void {
    this.loadCart();
  }

  loadCart(): void {
    const cartStr = localStorage.getItem('cart');
    const raw: any[] = cartStr ? JSON.parse(cartStr) : [];
    const products: Product[] = raw.map(p => ({
      ...p,
      images: p.images ?? (p.image ? [p.image] : [])
    }));
    this.items = products.map(p => ({ ...p, quantity: 1 }));
  }

  removeItem(id: string): void {
    this.items = this.items.filter(item => item.id !== id);
    this.saveCart();
  }

  get subtotal(): number {
    return this.items.reduce((sum, item) => sum + item.price * item.quantity, 0);
  }

  get shipping(): number {
    return this.subtotal >= 500 ? 0 : 9.99;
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
    const products = this.items.map(({ quantity, ...p }) => p);
    localStorage.setItem('cart', JSON.stringify(products));
    this.cartChanged.emit();
  }
}
