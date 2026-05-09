import { Injectable } from '@angular/core';
import { BehaviorSubject, Observable } from 'rxjs';
import { Product } from '../../shared/models/product.model';

const STORAGE_KEY = 'recentlyViewed';
const MAX_ITEMS = 8;

/**
 * Tracks the last products a customer looked at, in localStorage. Pure
 * client-side — we deliberately don't sync to the server because the data
 * is low-value (preferences signal, not user content) and avoiding any
 * server-side personal-history tracking keeps GDPR scope smaller.
 */
@Injectable({ providedIn: 'root' })
export class RecentlyViewedService {
  private subject = new BehaviorSubject<Product[]>(this.read());
  /** Emits the full list whenever it changes. */
  list$: Observable<Product[]> = this.subject.asObservable();

  /** Push a product to the front of the list (or move it there if duplicate). */
  push(product: Product): void {
    if (!product || !product.id) return;
    const filtered = this.read().filter(p => p.id !== product.id);
    filtered.unshift(this.slim(product));
    const trimmed = filtered.slice(0, MAX_ITEMS);
    localStorage.setItem(STORAGE_KEY, JSON.stringify(trimmed));
    this.subject.next(trimmed);
  }

  /** Returns up to N items, optionally excluding one product (e.g. the one
   *  the user is currently viewing on a detail page). */
  get(excludeId?: string, limit: number = MAX_ITEMS): Product[] {
    const items = this.read();
    return (excludeId ? items.filter(p => p.id !== excludeId) : items).slice(0, limit);
  }

  clear(): void {
    localStorage.removeItem(STORAGE_KEY);
    this.subject.next([]);
  }

  private read(): Product[] {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      return raw ? JSON.parse(raw) : [];
    } catch {
      return [];
    }
  }

  /** Strip down to the fields the carousel needs — keeps localStorage small
   *  and avoids accidentally caching huge product description fields. */
  private slim(p: Product): Product {
    return {
      id: p.id,
      name: p.name,
      price: p.price,
      images: (p.images || []).slice(0, 1),
      description: '',
      category: p.category,
      stock: p.stock,
    };
  }
}
