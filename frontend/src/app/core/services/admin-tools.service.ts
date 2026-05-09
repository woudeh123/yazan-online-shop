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
}
