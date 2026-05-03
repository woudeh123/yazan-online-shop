import { Component, OnInit } from '@angular/core';
import { OrderService, Order } from '../../core/services/order.service';

@Component({
  selector: 'app-my-orders',
  templateUrl: './my-orders.component.html',
  styleUrls: ['./my-orders.component.scss']
})
export class MyOrdersComponent implements OnInit {
  orders: Order[] = [];
  loading = true;
  error = '';
  expandedId: string | null = null;

  constructor(private orderService: OrderService) {}

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.loading = true;
    this.error = '';
    this.orderService.listOrders().subscribe({
      next: (orders) => {
        this.orders = (orders || []).slice().sort((a, b) =>
          (b.createdAt || '').localeCompare(a.createdAt || '')
        );
        this.loading = false;
      },
      error: () => {
        this.error = 'Bestellungen konnten nicht geladen werden.';
        this.loading = false;
      }
    });
  }

  toggle(id: string): void {
    this.expandedId = this.expandedId === id ? null : id;
  }

  formatPrice(value: number): string {
    return new Intl.NumberFormat('de-DE', {
      style: 'currency',
      currency: 'EUR'
    }).format(value ?? 0);
  }

  formatDate(value: string): string {
    if (!value) return '–';
    const d = new Date(value);
    if (isNaN(d.getTime())) return value;
    return d.toLocaleString('de-DE', {
      day: '2-digit', month: '2-digit', year: 'numeric',
      hour: '2-digit', minute: '2-digit'
    });
  }

  statusLabel(order: Order): string {
    const map: Record<string, string> = {
      confirmed: 'Bestätigt',
      created: 'Erstellt',
      awaiting_payment: 'Wartet auf Zahlung',
      needs_refund_out_of_stock: 'Ausverkauft – Erstattung nötig',
      cancelled: 'Storniert'
    };
    return map[order.orderStatus] || order.orderStatus || '–';
  }

  paymentLabel(order: Order): string {
    const method = order.paymentMethod === 'bank_transfer' ? 'Überweisung' : 'PayPal';
    const status = order.paymentStatus === 'completed' || order.paymentStatus === 'paid'
      ? 'bezahlt'
      : (order.paymentStatus || '–');
    return `${method} · ${status}`;
  }
}
