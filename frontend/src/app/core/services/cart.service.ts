import { Injectable } from '@angular/core';
import { BehaviorSubject, Observable } from 'rxjs';
import { Product } from '../../shared/models/product.model';

const STORAGE_KEY = 'cart';

export type CartItem = Product & { quantity: number };

@Injectable({ providedIn: 'root' })
export class CartService {
  private readonly countSubject = new BehaviorSubject<number>(this.read().length);
  /** Number of distinct products in the cart (not the sum of quantities). */
  readonly count$: Observable<number> = this.countSubject.asObservable();

  constructor() {
    window.addEventListener('storage', (e) => {
      if (e.key === STORAGE_KEY) this.emit();
    });
  }

  getItems(): CartItem[] {
    return this.read();
  }

  /**
   * Add a product to the cart. If it's already there, increment its quantity
   * by `quantity` (default 1). Returns true when the item was newly added,
   * false when an existing line was incremented.
   */
  add(product: Product, quantity = 1): boolean {
    const items = this.read();
    const existing = items.find((p) => p.id === product.id);
    if (existing) {
      existing.quantity = (existing.quantity ?? 1) + quantity;
      this.write(items);
      return false;
    }
    items.push({ ...product, quantity });
    this.write(items);
    return true;
  }

  remove(productId: string): void {
    this.write(this.read().filter((p) => p.id !== productId));
  }

  setItems(products: (Product & { quantity?: number })[]): void {
    const normalized: CartItem[] = products.map((p) => ({
      ...p,
      quantity: p.quantity ?? 1,
    }));
    this.write(normalized);
  }

  setQuantity(productId: string, quantity: number): void {
    if (quantity < 1) {
      this.remove(productId);
      return;
    }
    const items = this.read().map((p) =>
      p.id === productId ? { ...p, quantity } : p,
    );
    this.write(items);
  }

  clear(): void {
    localStorage.removeItem(STORAGE_KEY);
    this.emit();
  }

  has(productId: string): boolean {
    return this.read().some((p) => p.id === productId);
  }

  private read(): CartItem[] {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    try {
      const parsed = JSON.parse(raw) as Array<Product & { quantity?: number }>;
      // Default quantity for items written by older versions of the app.
      return parsed.map((p) => ({ ...p, quantity: p.quantity ?? 1 }));
    } catch {
      return [];
    }
  }

  private write(items: CartItem[]): void {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(items));
    this.emit();
  }

  private emit(): void {
    this.countSubject.next(this.read().length);
  }
}
