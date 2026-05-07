import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';

export interface OrderItem {
  productId: string;
  name: string;
  price: number;
  quantity: number;
}

export interface OrderStatusHistoryEntry {
  status: string;
  timestamp: string;
  note?: string;
  trackingNumber?: string;
  carrier?: string;
}

export interface Order {
  orderId: string;
  userId: string;
  items: OrderItem[];
  // customer is technically always present in the API response, but historic
  // rows from before the workflow refactor may be missing it. Templates use
  // optional chaining so we declare it optional to silence NG8107.
  customer?: {
    name: string;
    email: string;
    street: string;
    zip: string;
    city: string;
  };
  subtotal: number;
  shipping: number;
  total: number;
  paymentMethod: string;
  paymentStatus: string;
  orderStatus: string;
  trackingNumber?: string;
  carrier?: string;
  statusHistory?: OrderStatusHistoryEntry[];
  customerNote?: string;
  customerNoteUpdatedAt?: string;
  createdAt: string;
  updatedAt?: string;
}

export interface CreateOrderRequest {
  items: { id: string; quantity: number }[];
  customer: {
    name: string;
    email: string;
    street: string;
    zip: string;
    city: string;
  };
  paymentMethod: string;
}

export interface UpdateOrderStatusRequest {
  status: 'pending' | 'paid' | 'shipped' | 'delivered' | 'returned' | 'cancelled';
  trackingNumber?: string;
  carrier?: string;
  note?: string;
}

export interface FeedbackEntry {
  orderId: string;
  userId: string;
  rating: number;
  comment: string;
  createdAt: string;
  customerName?: string;
  customerEmail?: string;
}

@Injectable({
  providedIn: 'root',
})
export class OrderService {
  private readonly apiUrl = `${environment.apiUrl}/orders`;
  private readonly adminApiUrl = `${environment.apiUrl}/admin/orders`;

  constructor(private http: HttpClient) {}

  createOrder(req: CreateOrderRequest): Observable<Order> {
    return this.http.post<Order>(this.apiUrl, req);
  }

  listOrders(): Observable<Order[]> {
    return this.http.get<Order[]>(this.apiUrl);
  }

  /** Admin only — patch status, tracking, carrier, optional note. Triggers
   *  a customer email on shipped/delivered/returned. */
  updateOrderStatus(orderId: string, req: UpdateOrderStatusRequest): Observable<unknown> {
    return this.http.patch(
      `${this.adminApiUrl}/${encodeURIComponent(orderId)}/status`,
      req,
    );
  }

  /** Customer — submit feedback for an order they own. */
  submitFeedback(orderId: string, rating: number, comment: string): Observable<unknown> {
    return this.http.post(
      `${this.apiUrl}/${encodeURIComponent(orderId)}/feedback`,
      { rating, comment },
    );
  }

  /** Customer — write/update a free-form note on their order (admin sees it). */
  updateOrderNote(orderId: string, note: string): Observable<{ orderId: string; note: string; updatedAt: string }> {
    return this.http.patch<{ orderId: string; note: string; updatedAt: string }>(
      `${this.apiUrl}/${encodeURIComponent(orderId)}/note`,
      { note },
    );
  }

  /** Customer — read back their own feedback (or null). */
  getMyFeedback(orderId: string): Observable<{ orderId: string; feedback: FeedbackEntry | null }> {
    return this.http.get<{ orderId: string; feedback: FeedbackEntry | null }>(
      `${this.apiUrl}/${encodeURIComponent(orderId)}/feedback`,
    );
  }

  /** Admin — list every feedback entry attached to an order. */
  listFeedback(orderId: string): Observable<{ orderId: string; feedback: FeedbackEntry[] }> {
    return this.http.get<{ orderId: string; feedback: FeedbackEntry[] }>(
      `${this.adminApiUrl}/${encodeURIComponent(orderId)}/feedback`,
    );
  }
}
