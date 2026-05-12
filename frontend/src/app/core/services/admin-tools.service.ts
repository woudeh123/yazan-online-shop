import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';

export interface AuditEntry {
  logId: string;
  createdAt: string;
  actorUserId: string;
  actorEmail: string;
  action: string;
  targetType: string;
  targetId: string;
  details?: Record<string, string>;
}

export interface RefundRequest {
  amount?: number;
  note?: string;
}

@Injectable({ providedIn: 'root' })
export class AdminToolsService {
  private readonly api = environment.apiUrl;

  constructor(private http: HttpClient) {}

  refundOrder(orderId: string, req: RefundRequest = {}): Observable<unknown> {
    return this.http.post(
      `${this.api}/admin/orders/${encodeURIComponent(orderId)}/refund`,
      req,
    );
  }

  listAudit(): Observable<AuditEntry[]> {
    return this.http.get<AuditEntry[]>(`${this.api}/admin/audit`);
  }

  /**
   * Download the orders CSV via the authed HttpClient (so the JWT header is
   * attached by the auth interceptor — a plain <a href> wouldn't get it).
   */
  downloadOrdersCsv(from?: string, to?: string): Observable<Blob> {
    const params: Record<string, string> = {};
    if (from) params['from'] = from;
    if (to) params['to'] = to;
    return this.http.get(`${this.api}/admin/orders/export`, {
      params,
      responseType: 'blob',
    });
  }

  getInventoryDashboard(): Observable<InventoryDashboardData> {
    return this.http.get<InventoryDashboardData>(`${this.api}/admin/inventory-dashboard`);
  }

  downloadInventoryCsv(): Observable<Blob> {
    return this.http.get(`${this.api}/admin/inventory-dashboard`, {
      params: { format: 'csv' },
      responseType: 'blob',
    });
  }
}

export type InventoryStatus = 'oos' | 'critical' | 'low' | 'dead' | 'healthy';

export interface InventoryProductRow {
  productId: string;
  name: string;
  category: string;
  image: string | null;
  price: number;
  cost: number;
  stock: number;
  inventoryValue: number;
  retailValue: number;
  sold30d: number;
  sold90d: number;
  soldAll: number;
  revenue30d: number;
  revenueAll: number;
  profit30d: number;
  lastSoldAt: string | null;
  daysIdle: number | null;
  velocity30d: number;
  daysOfStockLeft: number | null;
  reorderQty: number | null;
  saleDiscountPct: number | null;
  status: InventoryStatus;
  hasCost: boolean;
}

export interface InventorySummary {
  totalProducts: number;
  totalInventoryValue: number;
  totalRetailValue: number;
  deadStockValue: number;
  outOfStockCount: number;
  lowStockCount: number;
  criticalCount: number;
  deadStockCount: number;
  healthyCount: number;
  reorderUrgentCount: number;
  saleCandidateCount: number;
}

export interface InventoryDashboardData {
  generatedAt: string;
  summary: InventorySummary;
  products: InventoryProductRow[];
  restockRecommendations: InventoryProductRow[];
  saleCandidates: InventoryProductRow[];
}
