import { Component, OnInit } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { environment } from '../../../environments/environment';

interface DashboardData {
  generatedAt: string;
  revenue: { today?: number; last7?: number; last30?: number; all?: number };
  orderCount: { today?: number; last7?: number; last30?: number; all?: number };
  averageOrderValueLast30: number;
  topProductsLast30: { productId: string; name: string; revenue: number; units: number }[];
}

@Component({
  selector: 'app-dashboard',
  templateUrl: './dashboard.component.html',
  styleUrls: ['./dashboard.component.scss'],
})
export class DashboardComponent implements OnInit {
  data: DashboardData | null = null;
  loading = true;
  error = '';

  constructor(private http: HttpClient) {}

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.loading = true;
    this.error = '';
    this.http.get<DashboardData>(`${environment.apiUrl}/admin/sales-dashboard`).subscribe({
      next: (d) => { this.data = d; this.loading = false; },
      error: () => { this.error = 'Dashboard konnte nicht geladen werden.'; this.loading = false; }
    });
  }

  formatPrice(value: number | undefined): string {
    return new Intl.NumberFormat('de-DE', { style: 'currency', currency: 'EUR' }).format(value || 0);
  }
}
