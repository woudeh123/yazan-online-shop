import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { BehaviorSubject, Observable, of } from 'rxjs';
import { catchError, tap } from 'rxjs/operators';
import { Product } from '../../shared/models/product.model';
import { AuthService } from './auth.service';
import { environment } from '../../../environments/environment';

export interface WishlistEntry {
  addedAt: string;
  product: Product;
}

const STORAGE_KEY = 'wishlist.ids';

/**
 * Wishlist is server-of-record for logged-in users (so it survives device
 * changes), but we keep a local id-set for instant in-memory `has()` checks
 * — that's what the heart icons on product cards read on every render.
 */
@Injectable({ providedIn: 'root' })
export class WishlistService {
  private readonly api = `${environment.apiUrl}/wishlist`;
  private idSet = new Set<string>(this.readLocal());
  private idsSubject = new BehaviorSubject<string[]>(Array.from(this.idSet));
  /** Emits the current set of wishlisted product ids whenever it changes. */
  ids$: Observable<string[]> = this.idsSubject.asObservable();

  constructor(private http: HttpClient, private auth: AuthService) {
    // When the user logs in, fetch their server-side wishlist and merge in.
    this.auth.currentUser$.subscribe(u => {
      if (u) this.refreshFromServer();
    });
  }

  has(productId: string): boolean {
    return this.idSet.has(productId);
  }

  toggle(product: Product): void {
    if (this.has(product.id)) this.remove(product.id);
    else this.add(product);
  }

  add(product: Product): void {
    if (this.idSet.has(product.id)) return;
    this.idSet.add(product.id);
    this.flush();
    if (this.auth.isLoggedIn) {
      this.http.post(this.api, { productId: product.id }).pipe(
        catchError(() => {
          // Roll back local state if the server rejected the write.
          this.idSet.delete(product.id);
          this.flush();
          return of(null);
        }),
      ).subscribe();
    }
  }

  remove(productId: string): void {
    if (!this.idSet.has(productId)) return;
    this.idSet.delete(productId);
    this.flush();
    if (this.auth.isLoggedIn) {
      this.http.delete(`${this.api}/${encodeURIComponent(productId)}`).pipe(
        catchError(() => of(null)),
      ).subscribe();
    }
  }

  /** Full hydrated list from the server — used by the /wishlist page. */
  list(): Observable<WishlistEntry[]> {
    if (!this.auth.isLoggedIn) return of([]);
    return this.http.get<WishlistEntry[]>(this.api).pipe(
      tap(entries => {
        // Sync the local id-set with what the server actually has, so the
        // heart icons stay in sync if the user wishlisted from another device.
        this.idSet = new Set(entries.map(e => e.product.id));
        this.flush();
      }),
    );
  }

  private refreshFromServer(): void {
    this.list().subscribe();
  }

  private flush(): void {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(Array.from(this.idSet)));
    this.idsSubject.next(Array.from(this.idSet));
  }

  private readLocal(): string[] {
    try {
      return JSON.parse(localStorage.getItem(STORAGE_KEY) || '[]');
    } catch {
      return [];
    }
  }
}
