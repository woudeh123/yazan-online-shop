import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';

export interface PayPalCreateResponse {
  orderId: string;
  paypalOrderId: string;
}

export interface PayPalCaptureResponse {
  orderId: string;
  paymentStatus: string;
  orderStatus: string;
  captureStatus: string;
}

@Injectable({
  providedIn: 'root',
})
export class PaypalService {
  private readonly apiUrl = `${environment.apiUrl}/paypal`;

  constructor(private http: HttpClient) {}

  createOrder(request: {
    items: { id: string; quantity: number }[];
    customer: {
      name: string;
      email: string;
      street: string;
      zip: string;
      city: string;
    };
  }): Observable<PayPalCreateResponse> {
    return this.http.post<PayPalCreateResponse>(`${this.apiUrl}/create-order`, request);
  }

  captureOrder(orderId: string, paypalOrderId: string): Observable<PayPalCaptureResponse> {
    return this.http.post<PayPalCaptureResponse>(`${this.apiUrl}/capture-order`, {
      orderId,
      paypalOrderId,
    });
  }
}
