import { Component, OnInit } from '@angular/core';
import {
  AdminToolsService,
  InventoryDashboardData,
  InventoryProductRow,
  InventoryStatus,
} from '../../core/services/admin-tools.service';

type SortKey =
  | 'name'
  | 'stock'
  | 'sold30d'
  | 'revenue30d'
  | 'profit30d'
  | 'inventoryValue'
  | 'velocity30d'
  | 'daysOfStockLeft'
  | 'daysIdle';

type Tab = 'all' | 'restock' | 'sale' | 'dead' | 'oos';

@Component({
  selector: 'app-admin-inventory',
  templateUrl: './admin-inventory.component.html',
  styleUrls: ['./admin-inventory.component.scss'],
})
export class AdminInventoryComponent implements OnInit {
  data: InventoryDashboardData | null = null;
  loading = true;
  error = '';

  activeTab: Tab = 'all';
  search = '';
  statusFilter: InventoryStatus | 'any' = 'any';

  sortKey: SortKey = 'profit30d';
  sortDir: 'asc' | 'desc' = 'desc';

  downloadingCsv = false;

  constructor(private admin: AdminToolsService) {}

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.loading = true;
    this.error = '';
    this.admin.getInventoryDashboard().subscribe({
      next: (d) => {
        this.data = d;
        this.loading = false;
      },
      error: () => {
        this.error = 'Inventory-Daten konnten nicht geladen werden.';
        this.loading = false;
      },
    });
  }

  get visibleRows(): InventoryProductRow[] {
    if (!this.data) return [];
    let rows: InventoryProductRow[];
    switch (this.activeTab) {
      case 'restock':
        rows = this.data.restockRecommendations;
        break;
      case 'sale':
        rows = this.data.saleCandidates;
        break;
      case 'dead':
        rows = this.data.products.filter((r) => r.status === 'dead');
        break;
      case 'oos':
        rows = this.data.products.filter((r) => r.status === 'oos');
        break;
      default:
        rows = this.data.products;
    }

    if (this.statusFilter !== 'any') {
      rows = rows.filter((r) => r.status === this.statusFilter);
    }

    const q = this.search.trim().toLowerCase();
    if (q) {
      rows = rows.filter(
        (r) =>
          r.name.toLowerCase().includes(q) ||
          (r.category || '').toLowerCase().includes(q),
      );
    }

    const key = this.sortKey;
    const dir = this.sortDir === 'asc' ? 1 : -1;
    return [...rows].sort((a, b) => {
      const av = (a[key] ?? -Infinity) as number | string;
      const bv = (b[key] ?? -Infinity) as number | string;
      if (av < bv) return -1 * dir;
      if (av > bv) return 1 * dir;
      return 0;
    });
  }

  setSort(key: SortKey): void {
    if (this.sortKey === key) {
      this.sortDir = this.sortDir === 'asc' ? 'desc' : 'asc';
    } else {
      this.sortKey = key;
      this.sortDir = 'desc';
    }
  }

  setTab(tab: Tab): void {
    this.activeTab = tab;
    this.statusFilter = 'any';
  }

  statusLabel(s: InventoryStatus): string {
    return {
      oos: 'Ausverkauft',
      critical: 'Kritisch',
      low: 'Niedrig',
      dead: 'Tot',
      healthy: 'OK',
    }[s];
  }

  /**
   * Streams the CSV through the authed HttpClient so the JWT is attached;
   * a plain <a href> would 401 because the backend is JWT-only.
   */
  downloadCsv(): void {
    if (this.downloadingCsv) return;
    this.downloadingCsv = true;
    this.admin.downloadInventoryCsv().subscribe({
      next: (blob) => {
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `inventory-${new Date().toISOString().slice(0, 10)}.csv`;
        document.body.appendChild(a);
        a.click();
        a.remove();
        URL.revokeObjectURL(url);
        this.downloadingCsv = false;
      },
      error: () => {
        this.error = 'CSV-Export fehlgeschlagen.';
        this.downloadingCsv = false;
      },
    });
  }

  formatMoney(v: number | null | undefined): string {
    if (v === null || v === undefined) return '—';
    return v.toLocaleString('de-DE', {
      style: 'currency',
      currency: 'EUR',
      maximumFractionDigits: 2,
    });
  }

  formatNumber(v: number | null | undefined, fractionDigits = 0): string {
    if (v === null || v === undefined) return '—';
    return v.toLocaleString('de-DE', {
      maximumFractionDigits: fractionDigits,
      minimumFractionDigits: fractionDigits,
    });
  }

  formatDate(iso: string | null): string {
    if (!iso) return '—';
    return new Date(iso).toLocaleDateString('de-DE');
  }
}
