import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';

/** Public-facing shape — userId is intentionally not present. */
export interface ShopReview {
  userName: string;
  rating: number;
  comment: string;
  createdAt: string;
  updatedAt?: string;
}

/** Admin-facing shape — includes userId so the moderator can delete by key. */
export interface AdminShopReview extends ShopReview {
  userId: string;
}

@Injectable({ providedIn: 'root' })
export class ReviewService {
  private readonly base = `${environment.apiUrl}/reviews`;
  private readonly adminBase = `${environment.apiUrl}/admin/reviews`;

  constructor(private http: HttpClient) {}

  /** Public — anyone can read all reviews. */
  list(): Observable<ShopReview[]> {
    return this.http.get<ShopReview[]>(this.base);
  }

  /** Customer — fetch own review (or null) so the form can prefill. */
  getMine(): Observable<{ review: AdminShopReview | null }> {
    return this.http.get<{ review: AdminShopReview | null }>(`${this.base}/me`);
  }

  /** Customer — submit or update own review (one per user). */
  submit(rating: number, comment: string): Observable<ShopReview> {
    return this.http.post<ShopReview>(this.base, { rating, comment });
  }

  /** Admin — list all reviews including userId for moderation. */
  adminList(): Observable<AdminShopReview[]> {
    return this.http.get<AdminShopReview[]>(this.adminBase);
  }

  /** Admin — delete one review by its userId. */
  adminDelete(userId: string): Observable<unknown> {
    return this.http.delete(`${this.adminBase}/${encodeURIComponent(userId)}`);
  }
}
