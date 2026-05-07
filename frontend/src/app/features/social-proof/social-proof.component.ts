import { Component, OnDestroy, OnInit } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { environment } from '../../../environments/environment';

interface RecentSale {
  name: string;
  city: string;
  product: string;
  createdAt: string;
}

const ROTATION_MS = 9000;          // each toast visible for ~9s
const REFETCH_MS = 5 * 60 * 1000;  // refresh sales feed every 5 min

@Component({
  selector: 'app-social-proof',
  templateUrl: './social-proof.component.html',
  styleUrls: ['./social-proof.component.scss'],
})
export class SocialProofComponent implements OnInit, OnDestroy {
  // Floating WhatsApp CTA + rotating "X aus Y has just bought Z" toasts.
  // Both are non-blocking and dismissible — bottom-right and bottom-left so
  // they don't fight with each other or the cookie banner.

  sales: RecentSale[] = [];
  current: RecentSale | null = null;
  toastVisible = false;
  toastDismissed = false;

  private rotateTimer: ReturnType<typeof setInterval> | null = null;
  private fetchTimer: ReturnType<typeof setInterval> | null = null;
  private idx = 0;

  // The phone number the WhatsApp button opens. Hardcoded because it's the
  // shop's published contact, not user-configurable.
  whatsappHref = 'https://wa.me/4915252591343?text=Hallo%2C%20ich%20habe%20eine%20Frage%20zum%20Shop.';

  constructor(private http: HttpClient) {}

  ngOnInit(): void {
    this.fetch();
    // Refresh the feed periodically so notifications reflect new sales without
    // requiring a page reload.
    this.fetchTimer = setInterval(() => this.fetch(), REFETCH_MS);
  }

  ngOnDestroy(): void {
    if (this.rotateTimer) clearInterval(this.rotateTimer);
    if (this.fetchTimer) clearInterval(this.fetchTimer);
  }

  dismissToast(): void {
    this.toastVisible = false;
    this.toastDismissed = true;
    if (this.rotateTimer) {
      clearInterval(this.rotateTimer);
      this.rotateTimer = null;
    }
  }

  private fetch(): void {
    this.http.get<RecentSale[]>(`${environment.apiUrl}/recent-sales`).subscribe({
      next: (sales) => {
        this.sales = sales || [];
        if (this.sales.length > 0 && !this.toastDismissed) {
          this.startRotation();
        }
      },
      error: () => { /* silent — non-essential, no UI penalty if offline */ },
    });
  }

  private startRotation(): void {
    if (this.rotateTimer) clearInterval(this.rotateTimer);
    this.idx = 0;
    this.showCurrent();
    this.rotateTimer = setInterval(() => {
      this.idx = (this.idx + 1) % this.sales.length;
      this.showCurrent();
    }, ROTATION_MS);
  }

  private showCurrent(): void {
    // Brief invisibility forces the CSS animation to restart on each rotation.
    this.toastVisible = false;
    setTimeout(() => {
      this.current = this.sales[this.idx] || null;
      this.toastVisible = !!this.current;
    }, 200);
  }

  formatRelative(iso: string): string {
    if (!iso) return '';
    const d = new Date(iso);
    const minutes = Math.max(1, Math.round((Date.now() - d.getTime()) / 60000));
    if (minutes < 60) return `vor ${minutes} Min.`;
    const hours = Math.round(minutes / 60);
    if (hours < 24) return `vor ${hours} Std.`;
    const days = Math.round(hours / 24);
    return `vor ${days} ${days === 1 ? 'Tag' : 'Tagen'}`;
  }
}
