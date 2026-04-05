import { Component, OnInit, AfterViewChecked, Output, EventEmitter, ElementRef, ViewChild, NgZone } from '@angular/core';
import { Product } from '../../shared/models/product.model';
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

  customer = {
    name: '',
    email: '',
    street: '',
    zip: '',
    city: ''
  };

  ngOnInit(): void {
    this.loadCart();
    this.loadPayPalScript();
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

  constructor(private ngZone: NgZone) {}

  loadCart(): void {
    const cartStr = localStorage.getItem('cart');
    const products: Product[] = cartStr ? JSON.parse(cartStr) : [];
    this.items = products.map(p => ({ ...p, quantity: 1 }));
  }

  get subtotal(): number {
    return this.items.reduce((sum, item) => sum + item.price * item.quantity, 0);
  }

  get shipping(): number {
    return this.subtotal >= 500 ? 0 : 9.99;
  }

  get total(): number {
    return this.subtotal + this.shipping;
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
      this.paypalRendered = false; // re-render when switching back
    }
  }

  placeOrder(): void {
    if (!this.isFormValid) return;
    this.orderSuccess = true;
    this.orderPlaced.emit();
  }

  placeBankOrder(): void {
    if (!this.isFormValid) return;
    this.orderSuccess = true;
    this.orderPlaced.emit();
  }

  back(): void {
    this.goBack.emit();
  }

  onFormChange(): void {
    // Reset PayPal buttons when form changes so they re-render with valid state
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
      // No real client ID — use demo mode (button just places order without PayPal)
      this.paypalLoaded = false;
      return;
    }

    const script = document.createElement('script');
    script.src = `https://www.paypal.com/sdk/js?client-id=${clientId}&currency=EUR&locale=de_DE`;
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

    const totalAmount = this.total.toFixed(2);

    paypal.Buttons({
      style: {
        layout: 'vertical',
        color: 'gold',
        shape: 'rect',
        label: 'paypal',
        height: 48
      },
      createOrder: (_data: any, actions: any) => {
        return actions.order.create({
          purchase_units: [{
            description: 'OUDEH Laptop Shop Bestellung',
            amount: {
              currency_code: 'EUR',
              value: totalAmount,
              breakdown: {
                item_total: {
                  currency_code: 'EUR',
                  value: this.subtotal.toFixed(2)
                },
                shipping: {
                  currency_code: 'EUR',
                  value: this.shipping.toFixed(2)
                }
              }
            },
            items: this.items.map(item => ({
              name: item.name,
              unit_amount: {
                currency_code: 'EUR',
                value: item.price.toFixed(2)
              },
              quantity: String(item.quantity)
            })),
            shipping: {
              name: { full_name: this.customer.name },
              address: {
                address_line_1: this.customer.street,
                admin_area_2: this.customer.city,
                postal_code: this.customer.zip,
                country_code: 'DE'
              }
            }
          }],
          payer: {
            email_address: this.customer.email,
            name: {
              given_name: this.customer.name.split(' ')[0],
              surname: this.customer.name.split(' ').slice(1).join(' ') || this.customer.name
            }
          }
        });
      },
      onApprove: (_data: any, actions: any) => {
        return actions.order.capture().then(() => {
          this.ngZone.run(() => {
            this.placeOrder();
          });
        });
      },
      onError: (err: any) => {
        this.ngZone.run(() => {
          console.error('PayPal error:', err);
          this.orderError = 'PayPal-Zahlung fehlgeschlagen. Bitte versuche es erneut.';
        });
      }
    }).render(this.paypalButtonContainer.nativeElement);
  }
}
