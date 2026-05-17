import { Component, OnInit, AfterViewChecked, Output, EventEmitter, ElementRef, ViewChild, NgZone } from '@angular/core';
import { Router } from '@angular/router';
import { Product } from '../../shared/models/product.model';
import { PaypalService } from '../../core/services/paypal.service';
import { OrderService } from '../../core/services/order.service';
import { CartService } from '../../core/services/cart.service';
import { CouponService, ValidatedCoupon } from '../../core/services/coupon.service';
import { AuthService, GuestAccountExistsError } from '../../core/services/auth.service';
import { AnalyticsService, AnalyticsItem } from '../../core/services/analytics.service';
import { environment } from '../../../environments/environment';

declare var paypal: any;

interface CartItem extends Product {
  quantity: number;
}

@Component({
  selector: 'app-checkout',
  templateUrl: './checkout.component.html',
  styleUrls: ['./checkout.component.scss']
})
export class CheckoutComponent implements OnInit, AfterViewChecked {

  @Output() orderPlaced = new EventEmitter<void>();
  @Output() goBack = new EventEmitter<void>();
  @ViewChild('paypalButtonContainer') paypalButtonContainer!: ElementRef;

  items: CartItem[] = [];
  paymentMethod: 'paypal' | 'bank' = 'paypal';
  paypalLoaded = false;
  paypalRendered = false;
  paypalScriptLoaded = false;
  orderSuccess = false;
  orderError = '';
  processing = false;

  confirmedOrderId = '';
  confirmedTotal = 0;
  confirmedEmail = '';
  confirmedPaymentMethod: 'paypal' | 'bank' = 'paypal';

  customer = {
    name: '',
    email: '',
    street: '',
    zip: '',
    city: ''
  };

  // Coupon UI state
  couponCode = '';
  couponApplied: ValidatedCoupon | null = null;
  couponError = '';
  couponChecking = false;

  // Guest-checkout state
  // `isGuestOrder` → the order was placed via an auto-provisioned account,
  // so the success screen offers a "secure your account" CTA.
  // `accountExists` → the entered email already has a real account; we stop
  // and ask the customer to log in instead of silently hijacking it.
  isGuestOrder = false;
  accountExists = false;

  constructor(
    private ngZone: NgZone,
    private router: Router,
    private paypalService: PaypalService,
    private orderService: OrderService,
    private cartService: CartService,
    private couponService: CouponService,
    public auth: AuthService,
    private analytics: AnalyticsService,
  ) {}

  /** Map cart items into the shape AnalyticsService expects. */
  private toAnalyticsItems(): AnalyticsItem[] {
    return this.items.map((i) => ({
      id: i.id,
      name: i.name,
      price: Number(i.price) || 0,
      quantity: i.quantity,
    }));
  }

  /**
   * Guarantees there is an authenticated session before the first
   * authenticated API call. Logged-in customers pass through untouched;
   * guests get a passwordless account provisioned from their checkout
   * email. The whole order/PayPal/email/ticket flow downstream then runs
   * on the normal authenticated path with zero special-casing.
   *
   * Throws on failure — callers abort the order and surface the message.
   */
  private async ensureSession(): Promise<void> {
    if (this.auth.isLoggedIn) return;
    try {
      await this.auth.startGuestSession(
        this.customer.email.trim(),
        this.customer.name.trim(),
      );
      this.isGuestOrder = true;
    } catch (e) {
      if (e instanceof GuestAccountExistsError) {
        this.accountExists = true;
        throw new Error('account-exists');
      }
      throw new Error('guest-session-failed');
    }
  }

  private handleSessionError(e: unknown): void {
    const msg = (e as Error)?.message;
    if (msg === 'account-exists') {
      // Dedicated panel in the template handles this — clear the generic banner.
      this.orderError = '';
    } else {
      this.orderError =
        'Checkout konnte nicht gestartet werden. Bitte versuche es erneut.';
    }
  }

  goToLogin(): void {
    this.router.navigate(['/auth']);
  }

  goToProducts(): void {
    this.router.navigate(['/products']);
  }

  ngOnInit(): void {
    this.loadCart();
    this.loadPayPalScript();
    // GA4 'begin_checkout' — fires once when the checkout page mounts with
    // a non-empty cart. No-op until the user accepts analytics cookies.
    if (this.items.length > 0) {
      this.analytics.trackBeginCheckout(this.toAnalyticsItems(), this.total);
    }
  }

  ngAfterViewChecked(): void {
    if (
      this.paymentMethod === 'paypal' &&
      this.paypalScriptLoaded &&
      !this.paypalRendered &&
      this.paypalButtonContainer?.nativeElement &&
      this.isFormValid &&
      this.items.length > 0
    ) {
      this.renderPayPalButtons();
    }
  }

  loadCart(): void {
    const raw = this.cartService.getItems() as any[];
    // Normalize products that were stored before the images[] migration
    const products: Product[] = raw.map(p => ({
      ...p,
      images: p.images ?? (p.image ? [p.image] : [])
    }));
    this.items = products.map(p => ({ ...p, quantity: 1 }));
  }

  get subtotal(): number {
    return this.items.reduce((sum, item) => sum + item.price * item.quantity, 0);
  }

  get shipping(): number {
    return 0;
  }

  get discount(): number {
    return this.couponApplied?.discount || 0;
  }

  get total(): number {
    return Math.max(0, this.subtotal + this.shipping - this.discount);
  }

  applyCoupon(): void {
    const code = (this.couponCode || '').trim();
    if (!code || this.couponChecking) return;
    this.couponChecking = true;
    this.couponError = '';
    this.couponService.validate(code, this.subtotal).subscribe({
      next: (res) => {
        this.couponApplied = res;
        this.couponChecking = false;
        // Re-render PayPal so the new total is reflected in the next click.
        this.invalidatePaypal();
      },
      error: (err) => {
        this.couponApplied = null;
        this.couponError = err?.error?.error || 'Code ungültig.';
        this.couponChecking = false;
      },
    });
  }

  clearCoupon(): void {
    this.couponCode = '';
    this.couponApplied = null;
    this.couponError = '';
    this.invalidatePaypal();
  }

  private invalidatePaypal(): void {
    if (this.paypalRendered && this.paypalButtonContainer?.nativeElement) {
      this.paypalButtonContainer.nativeElement.innerHTML = '';
      this.paypalRendered = false;
    }
  }

  get isFormValid(): boolean {
    return !!(
      this.customer.name.trim() &&
      this.customer.email.trim() &&
      this.customer.street.trim() &&
      this.customer.zip.trim() &&
      this.customer.city.trim()
    );
  }

  formatPrice(value: number): string {
    return new Intl.NumberFormat('de-DE', {
      style: 'currency',
      currency: 'EUR'
    }).format(value);
  }

  selectPayment(method: 'paypal' | 'bank'): void {
    this.paymentMethod = method;
    if (method === 'paypal') {
      this.paypalRendered = false;
    }
  }

  async placeBankOrder(): Promise<void> {
    if (!this.isFormValid || this.processing) return;
    this.processing = true;
    this.orderError = '';
    this.accountExists = false;

    // Guests get a passwordless account before the first authed call.
    try {
      await this.ensureSession();
    } catch (e) {
      this.processing = false;
      this.handleSessionError(e);
      return;
    }

    const orderTotal = this.total;
    const orderEmail = this.customer.email;
    const purchasedItems = this.toAnalyticsItems();

    this.orderService.createOrder({
      items: this.items.map(item => ({ id: item.id, quantity: item.quantity })),
      customer: { ...this.customer },
      paymentMethod: 'bank_transfer',
      couponCode: this.couponApplied?.code,
    } as any).subscribe({
      next: (res: any) => {
        this.processing = false;
        this.confirmedOrderId = res?.orderId || '';
        this.confirmedTotal = orderTotal;
        this.confirmedEmail = orderEmail;
        this.confirmedPaymentMethod = 'bank';
        this.orderSuccess = true;
        this.cartService.clear();
        this.orderPlaced.emit();
        if (this.confirmedOrderId) {
          this.analytics.trackPurchase(this.confirmedOrderId, orderTotal, purchasedItems);
        }
      },
      error: (err: any) => {
        this.processing = false;
        const apiMsg = err?.error?.message || err?.error?.error;
        this.orderError = apiMsg
          || 'Bestellung konnte nicht aufgegeben werden. Bitte versuche es erneut.';
      }
    });
  }

  back(): void {
    this.goBack.emit();
  }

  onFormChange(): void {
    if (this.paypalRendered && this.paypalButtonContainer?.nativeElement) {
      this.paypalButtonContainer.nativeElement.innerHTML = '';
      this.paypalRendered = false;
    }
  }

  private loadPayPalScript(): void {
    if (typeof paypal !== 'undefined') {
      this.paypalScriptLoaded = true;
      return;
    }

    const clientId = environment.paypalClientId;
    if (!clientId || clientId === 'YOUR_PAYPAL_SANDBOX_CLIENT_ID' || clientId === 'YOUR_PAYPAL_LIVE_CLIENT_ID') {
      this.paypalLoaded = false;
      return;
    }

    const script = document.createElement('script');
    script.src = `https://www.paypal.com/sdk/js?client-id=${encodeURIComponent(clientId)}&currency=EUR&locale=de_DE`;
    script.onload = () => {
      this.ngZone.run(() => {
        this.paypalScriptLoaded = true;
        this.paypalLoaded = true;
      });
    };
    document.head.appendChild(script);
  }

  private renderPayPalButtons(): void {
    if (!this.paypalButtonContainer?.nativeElement) return;
    this.paypalRendered = true;

    paypal.Buttons({
      style: {
        layout: 'vertical',
        color: 'gold',
        shape: 'rect',
        label: 'paypal',
        height: 48
      },
      createOrder: async () => {
        // Establish a session (guest auto-account) BEFORE the first authed
        // call — paypalService.createOrder needs the JWT.
        try {
          await this.ensureSession();
        } catch (e) {
          this.ngZone.run(() => this.handleSessionError(e));
          throw e; // aborts the PayPal order cleanly
        }
        // Call our backend to create the PayPal order
        return this.paypalService.createOrder({
          items: this.items.map(item => ({ id: item.id, quantity: item.quantity })),
          customer: { ...this.customer },
          couponCode: this.couponApplied?.code,
        } as any).toPromise().then((res: any) => {
          // Store orderId for capture
          (this as any)._pendingOrderId = res.orderId;
          return res.paypalOrderId;
        }).catch((err: any) => {
          this.ngZone.run(() => {
            const apiMsg = err?.error?.message || err?.error?.error;
            this.orderError = apiMsg
              || 'Bestellung konnte nicht gestartet werden. Möglicherweise ist der Artikel ausverkauft.';
          });
          throw err;
        });
      },
      onApprove: (data: any) => {
        const orderId = (this as any)._pendingOrderId;
        const orderTotal = this.total;
        const orderEmail = this.customer.email;
        // Snapshot items BEFORE cartService.clear() wipes them, so
        // trackPurchase can emit the right line-items list.
        const purchasedItems = this.toAnalyticsItems();
        return this.paypalService.captureOrder(orderId, data.orderID)
          .toPromise()
          .then(() => {
            this.ngZone.run(() => {
              this.confirmedOrderId = orderId;
              this.confirmedTotal = orderTotal;
              this.confirmedEmail = orderEmail;
              this.confirmedPaymentMethod = 'paypal';
              this.orderSuccess = true;
              this.orderError = '';
              this.cartService.clear();
              this.orderPlaced.emit();
              if (orderId) {
                this.analytics.trackPurchase(orderId, orderTotal, purchasedItems);
              }
            });
          })
          .catch((err: any) => {
            this.ngZone.run(() => {
              console.error('PayPal capture error:', err);
              this.orderError = 'Die Zahlung konnte nicht abgeschlossen werden. Falls dein Konto belastet wurde, melde dich bitte unter wael.oudeh98@gmail.com.';
            });
          });
      },
      onError: (err: any) => {
        this.ngZone.run(() => {
          console.error('PayPal error:', err);
          this.orderError = 'PayPal-Zahlung fehlgeschlagen. Bitte versuche es erneut.';
        });
      },
      onCancel: () => {
        this.ngZone.run(() => {
          this.orderError = 'Die Zahlung wurde abgebrochen. Du kannst es jederzeit erneut versuchen.';
        });
      }
    }).render(this.paypalButtonContainer.nativeElement);
  }
}
