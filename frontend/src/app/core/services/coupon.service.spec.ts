import { TestBed } from '@angular/core/testing';
import {
  HttpClientTestingModule,
  HttpTestingController,
} from '@angular/common/http/testing';

import { CouponService, ValidatedCoupon } from './coupon.service';
import { environment } from '../../../environments/environment';

describe('CouponService (HTTP wiring)', () => {
  let service: CouponService;
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      imports: [HttpClientTestingModule],
      providers: [CouponService],
    });
    service = TestBed.inject(CouponService);
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    http.verify();
  });

  it('POSTs validate to /coupons/validate with code and subtotal', () => {
    const payload: ValidatedCoupon = {
      code: 'SAVE10',
      type: 'percent',
      value: 10,
      discount: 20,
      subtotal: 200,
      newTotal: 180,
    };

    service.validate('SAVE10', 200).subscribe((res) => {
      expect(res).toEqual(payload);
    });

    const req = http.expectOne(`${environment.apiUrl}/coupons/validate`);
    expect(req.request.method).toBe('POST');
    expect(req.request.body).toEqual({ code: 'SAVE10', subtotal: 200 });
    req.flush(payload);
  });

  it('GETs admin list to /admin/coupons', () => {
    service.list().subscribe();
    const req = http.expectOne(`${environment.apiUrl}/admin/coupons`);
    expect(req.request.method).toBe('GET');
    req.flush([]);
  });

  it('POSTs admin create with coupon body', () => {
    const body = { code: 'NEW', type: 'fixed' as const, value: 5 };
    service.create(body).subscribe();
    const req = http.expectOne(`${environment.apiUrl}/admin/coupons`);
    expect(req.request.method).toBe('POST');
    expect(req.request.body).toEqual(body);
    req.flush({ ...body, createdAt: '2026-01-01T00:00:00Z' });
  });

  it('DELETEs admin coupon by code (URL-encoded)', () => {
    service.delete('SUM MER').subscribe();
    const req = http.expectOne(
      `${environment.apiUrl}/admin/coupons/${encodeURIComponent('SUM MER')}`,
    );
    expect(req.request.method).toBe('DELETE');
    req.flush({});
  });
});
