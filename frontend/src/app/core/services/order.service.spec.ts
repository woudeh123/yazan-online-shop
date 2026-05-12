import { TestBed } from '@angular/core/testing';
import {
  HttpClientTestingModule,
  HttpTestingController,
} from '@angular/common/http/testing';

import { OrderService, CreateOrderRequest } from './order.service';
import { environment } from '../../../environments/environment';

describe('OrderService (HTTP wiring)', () => {
  let service: OrderService;
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      imports: [HttpClientTestingModule],
      providers: [OrderService],
    });
    service = TestBed.inject(OrderService);
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    http.verify();
  });

  it('POSTs createOrder to /orders with request body', () => {
    const body: CreateOrderRequest = {
      items: [{ id: 'p1', quantity: 1 }],
      customer: {
        name: 'Max',
        email: 'max@test.de',
        street: 'Str 1',
        zip: '10115',
        city: 'Berlin',
      },
      paymentMethod: 'paypal',
    };

    service.createOrder(body).subscribe();
    const req = http.expectOne(`${environment.apiUrl}/orders`);
    expect(req.request.method).toBe('POST');
    expect(req.request.body).toEqual(body);
    req.flush({});
  });

  it('GETs listOrders from /orders', () => {
    service.listOrders().subscribe();
    const req = http.expectOne(`${environment.apiUrl}/orders`);
    expect(req.request.method).toBe('GET');
    req.flush([]);
  });

  it('PATCHes admin status update with all fields', () => {
    service
      .updateOrderStatus('o 1', {
        status: 'shipped',
        trackingNumber: 'AB-123',
        carrier: 'DHL',
        note: 'shipped today',
      })
      .subscribe();

    const req = http.expectOne(
      `${environment.apiUrl}/admin/orders/${encodeURIComponent('o 1')}/status`,
    );
    expect(req.request.method).toBe('PATCH');
    expect(req.request.body.status).toBe('shipped');
    expect(req.request.body.trackingNumber).toBe('AB-123');
    req.flush({});
  });

  it('POSTs submitFeedback to /orders/:id/feedback', () => {
    service.submitFeedback('o1', 5, 'great!').subscribe();
    const req = http.expectOne(
      `${environment.apiUrl}/orders/o1/feedback`,
    );
    expect(req.request.method).toBe('POST');
    expect(req.request.body).toEqual({ rating: 5, comment: 'great!' });
    req.flush({});
  });

  it('PATCHes updateOrderNote', () => {
    service.updateOrderNote('o1', 'note').subscribe();
    const req = http.expectOne(
      `${environment.apiUrl}/orders/o1/note`,
    );
    expect(req.request.method).toBe('PATCH');
    expect(req.request.body).toEqual({ note: 'note' });
    req.flush({});
  });
});
