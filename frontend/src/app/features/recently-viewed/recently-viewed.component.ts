import { Component, Input, OnInit } from '@angular/core';
import { Router } from '@angular/router';
import { RecentlyViewedService } from '../../core/services/recently-viewed.service';
import { Product } from '../../shared/models/product.model';

@Component({
  selector: 'app-recently-viewed',
  templateUrl: './recently-viewed.component.html',
  styleUrls: ['./recently-viewed.component.scss'],
})
export class RecentlyViewedComponent implements OnInit {
  /** Optional product id to exclude from the list (e.g. the one currently
   *  being viewed on the product detail page). */
  @Input() excludeId?: string;

  items: Product[] = [];

  constructor(private rv: RecentlyViewedService, private router: Router) {}

  ngOnInit(): void {
    this.refresh();
    // Keep in sync if the user opens another tab and views a product there.
    this.rv.list$.subscribe(() => this.refresh());
  }

  ngOnChanges(): void {
    this.refresh();
  }

  private refresh(): void {
    this.items = this.rv.get(this.excludeId, 8);
  }

  view(id: string): void {
    this.router.navigate(['/products', id]);
  }

  formatPrice(value: number): string {
    return new Intl.NumberFormat('de-DE', { style: 'currency', currency: 'EUR' }).format(value);
  }
}
