import { Component, OnInit } from '@angular/core';
import { Router } from '@angular/router';
import { TranslateService } from '@ngx-translate/core';
import { WishlistEntry, WishlistService } from '../../core/services/wishlist.service';
import { CartService } from '../../core/services/cart.service';
import { AnalyticsService } from '../../core/services/analytics.service';

@Component({
  selector: 'app-wishlist',
  templateUrl: './wishlist.component.html',
  styleUrls: ['./wishlist.component.scss'],
})
export class WishlistComponent implements OnInit {
  entries: WishlistEntry[] = [];
  loading = true;
  error = '';

  constructor(
    private wishlist: WishlistService,
    private cart: CartService,
    private router: Router,
    private t: TranslateService,
    private analytics: AnalyticsService,
  ) {}

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.loading = true;
    this.error = '';
    this.wishlist.list().subscribe({
      next: (entries) => {
        this.entries = entries;
        this.loading = false;
      },
      error: () => {
        this.error = this.t.instant('wishlist.loadFailed');
        this.loading = false;
      },
    });
  }

  remove(productId: string): void {
    this.wishlist.remove(productId);
    this.entries = this.entries.filter(e => e.product.id !== productId);
  }

  addToCart(entry: WishlistEntry): void {
    this.cart.add(entry.product);
    this.analytics.trackAddToCart({
      id: entry.product.id,
      name: entry.product.name,
      price: Number(entry.product.price) || 0,
      quantity: 1,
    });
  }

  view(productId: string): void {
    this.router.navigate(['/products', productId]);
  }

  formatPrice(value: number): string {
    return new Intl.NumberFormat('de-DE', { style: 'currency', currency: 'EUR' }).format(value);
  }
}
