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

export interface Order {
  orderId: string;
  userId: string;
  items: OrderItem[];
  customer: {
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
  createdAt: string;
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

@Injectable({
  providedIn: 'root',
})
export class OrderService {
  private readonly apiUrl = `${environment.apiUrl}/orders`;

  constructor(private http: HttpClient) {}

  createOrder(req: CreateOrderRequest): Observable<Order> {
    return this.http.post<Order>(this.apiUrl, req);
  }

  listOrders(): Observable<Order[]> {
    return this.http.get<Order[]>(this.apiUrl);
  }
}
