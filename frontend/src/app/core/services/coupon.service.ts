import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';

export interface ValidatedCoupon {
  code: string;
  type: 'percent' | 'fixed';
  value: number;
  discount: number;
  subtotal: number;
  newTotal: number;
}

export interface AdminCoupon {
  code: string;
  type: 'percent' | 'fixed';
  value: number;
  createdAt: string;
  usedCount?: number;
  maxUses?: number;
  expiresAt?: string;
  lastUsedAt?: string;
}

@Injectable({ providedIn: 'root' })
export class CouponService {
  private readonly base = `${environment.apiUrl}/coupons`;
  private readonly adminBase = `${environment.apiUrl}/admin/coupons`;

  constructor(private http: HttpClient) {}

  /** Customer — validate at checkout for live total preview. */
  validate(code: string, subtotal: number): Observable<ValidatedCoupon> {
    return this.http.post<ValidatedCoupon>(`${this.base}/validate`, { code, subtotal });
  }

  /** Admin — list all coupons. */
  list(): Observable<AdminCoupon[]> {
    return this.http.get<AdminCoupon[]>(this.adminBase);
  }

  /** Admin — create a new coupon. */
  create(c: Omit<AdminCoupon, 'createdAt' | 'usedCount' | 'lastUsedAt'>): Observable<AdminCoupon> {
    return this.http.post<AdminCoupon>(this.adminBase, c);
  }

  /** Admin — delete a coupon by code. */
  delete(code: string): Observable<unknown> {
    return this.http.delete(`${this.adminBase}/${encodeURIComponent(code)}`);
  }
}
