import { Component, OnInit } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { environment } from '../../../environments/environment';

export interface RevenueBuckets {
  today?: number;
  last7?: number;
  last30?: number;
  all?: number;
}

export interface ProfitLeader {
  productId: string;
  name: string;
  units: number;
  revenue: number;
  profit: number;
  hasCost: boolean;
}

export interface DeadStockItem {
  productId: string;
  name: string;
  stock: number;
  price: number;
  tiedUpCapital: number;
  daysIdle: number | null;
}

export interface LowStockItem {
  productId: string;
  name: string;
  stock: number;
}

export interface RevenueDay {
  date: string;
  revenue: number;
}

export interface GoalState {
  month: string;
  profitGoal: number;
  profitMtd: number;
  revenueMtd: number;
  progressPct: number | null;
}

export interface DashboardData {
  generatedAt: string;
  revenue: RevenueBuckets;
  orderCount: RevenueBuckets;
  averageOrderValueLast30: number;
  topProductsLast30: { productId: string; name: string; revenue: number; units: number }[];
  profitLeadersLast30: ProfitLeader[];
  deadStock: DeadStockItem[];
  inventoryWarnings: LowStockItem[];
  grossProfitLast30: number;
  netProfitLast30: number;
  profitMarginPctLast30: number | null;
  adSpendLast30: number;
  roasLast30: number | null;
  revenueTrendPct: number | null;
  revenueLast30PerDay: RevenueDay[];
  returnRateLast30Pct: number | null;
  goal: GoalState;
}

export interface AdSpendEntry {
  date: string;
  channel: string;
  amount: number;
}

type Status = 'green' | 'yellow' | 'red' | 'neutral';

@Component({
  selector: 'app-dashboard',
  templateUrl: './dashboard.component.html',
  styleUrls: ['./dashboard.component.scss'],
})
export class DashboardComponent implements OnInit {
  /** Exposed so the template can clamp the progress bar to 100 %. */
  readonly Math = Math;

  data: DashboardData | null = null;
  loading = true;
  error = '';

  // Inline editors
  editingGoal = false;
  goalDraft: number | null = null;
  savingGoal = false;
  goalError = '';

  // Ad-spend form
  adSpendList: AdSpendEntry[] = [];
  adSpendLoading = false;
  adSpendError = '';
  adForm = {
    date: this.todayStr(),
    channel: 'google_ads',
    amount: null as number | null,
  };
  savingAdSpend = false;
  showAdSpendPanel = false;

  constructor(private http: HttpClient) {}

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.loading = true;
    this.error = '';
    this.http.get<DashboardData>(`${environment.apiUrl}/admin/sales-dashboard`).subscribe({
      next: (d) => {
        this.data = d;
        this.loading = false;
        this.goalDraft = d.goal?.profitGoal ?? null;
      },
      error: () => {
        this.error = 'Dashboard konnte nicht geladen werden.';
        this.loading = false;
      },
    });
  }

  // ── Goal editor ─────────────────────────────────────────────────────────
  startEditGoal(): void {
    this.editingGoal = true;
    this.goalDraft = this.data?.goal?.profitGoal ?? 2000;
    this.goalError = '';
  }

  cancelEditGoal(): void {
    this.editingGoal = false;
    this.goalError = '';
  }

  saveGoal(): void {
    if (this.goalDraft === null || this.goalDraft < 0) {
      this.goalError = 'Bitte einen gültigen Betrag eingeben.';
      return;
    }
    const month = this.data?.goal?.month;
    if (!month) return;
    this.savingGoal = true;
    this.goalError = '';
    this.http
      .put(`${environment.apiUrl}/admin/goal/${month}`, { profitGoal: this.goalDraft })
      .subscribe({
        next: () => {
          this.savingGoal = false;
          this.editingGoal = false;
          this.load();
        },
        error: () => {
          this.savingGoal = false;
          this.goalError = 'Speichern fehlgeschlagen.';
        },
      });
  }

  // ── Ad spend ────────────────────────────────────────────────────────────
  toggleAdSpendPanel(): void {
    this.showAdSpendPanel = !this.showAdSpendPanel;
    if (this.showAdSpendPanel && this.adSpendList.length === 0) {
      this.loadAdSpend();
    }
  }

  loadAdSpend(): void {
    this.adSpendLoading = true;
    this.adSpendError = '';
    this.http.get<{ items: AdSpendEntry[] }>(`${environment.apiUrl}/admin/ad-spend`).subscribe({
      next: (r) => {
        this.adSpendList = r.items || [];
        this.adSpendLoading = false;
      },
      error: () => {
        this.adSpendError = 'Werbeausgaben konnten nicht geladen werden.';
        this.adSpendLoading = false;
      },
    });
  }

  saveAdSpend(): void {
    if (!this.adForm.date || !this.adForm.channel || this.adForm.amount === null) {
      this.adSpendError = 'Bitte Datum, Kanal und Betrag angeben.';
      return;
    }
    if (this.adForm.amount < 0) {
      this.adSpendError = 'Betrag muss ≥ 0 sein.';
      return;
    }
    this.savingAdSpend = true;
    this.adSpendError = '';
    this.http
      .post(`${environment.apiUrl}/admin/ad-spend`, {
        date: this.adForm.date,
        channel: this.adForm.channel.trim().toLowerCase(),
        amount: this.adForm.amount,
      })
      .subscribe({
        next: () => {
          this.savingAdSpend = false;
          this.adForm.amount = null;
          this.loadAdSpend();
          this.load(); // refresh dashboard so ROAS / profit pick up the new spend
        },
        error: (e) => {
          this.savingAdSpend = false;
          this.adSpendError = e?.error?.error || 'Speichern fehlgeschlagen.';
        },
      });
  }

  deleteAdSpend(entry: AdSpendEntry): void {
    if (!confirm(`Eintrag ${entry.date} / ${entry.channel} löschen?`)) return;
    this.http
      .delete(`${environment.apiUrl}/admin/ad-spend/${entry.date}/${entry.channel}`)
      .subscribe({
        next: () => {
          this.adSpendList = this.adSpendList.filter(
            (e) => !(e.date === entry.date && e.channel === entry.channel),
          );
          this.load();
        },
        error: () => {
          this.adSpendError = 'Löschen fehlgeschlagen.';
        },
      });
  }

  // ── Formatting helpers ──────────────────────────────────────────────────
  formatPrice(value: number | undefined | null): string {
    return new Intl.NumberFormat('de-DE', { style: 'currency', currency: 'EUR' }).format(
      value || 0,
    );
  }

  formatPct(value: number | null | undefined, withSign = false): string {
    if (value === null || value === undefined) return '–';
    const sign = withSign && value > 0 ? '+' : '';
    return `${sign}${value.toFixed(1)} %`;
  }

  // ── Status / color logic ────────────────────────────────────────────────
  marginStatus(): Status {
    const m = this.data?.profitMarginPctLast30;
    if (m === null || m === undefined) return 'neutral';
    if (m >= 12) return 'green';
    if (m >= 6) return 'yellow';
    return 'red';
  }

  profitStatus(): Status {
    const p = this.data?.netProfitLast30;
    if (p === undefined) return 'neutral';
    if (p > 0) return 'green';
    if (p === 0) return 'yellow';
    return 'red';
  }

  trendStatus(): Status {
    const t = this.data?.revenueTrendPct;
    if (t === null || t === undefined) return 'neutral';
    if (t > 5) return 'green';
    if (t > -5) return 'yellow';
    return 'red';
  }

  goalStatus(): Status {
    const g = this.data?.goal?.progressPct;
    if (g === null || g === undefined) return 'neutral';
    if (g >= 100) return 'green';
    if (g >= 60) return 'yellow';
    return 'red';
  }

  roasStatus(): Status {
    const r = this.data?.roasLast30;
    if (r === null || r === undefined) return 'neutral';
    if (r >= 3.5) return 'green';
    if (r >= 2) return 'yellow';
    return 'red';
  }

  returnRateStatus(): Status {
    const r = this.data?.returnRateLast30Pct;
    if (r === null || r === undefined) return 'neutral';
    if (r < 2) return 'green';
    if (r < 5) return 'yellow';
    return 'red';
  }

  lowStockStatus(stock: number): Status {
    if (stock <= 0) return 'red';
    if (stock < 3) return 'red';
    if (stock < 5) return 'yellow';
    return 'green';
  }

  // ── Sparkline rendering ─────────────────────────────────────────────────
  /** Inline SVG polyline points for the 30-day revenue series. */
  sparkPath(): string {
    const days = this.data?.revenueLast30PerDay || [];
    if (days.length === 0) return '';
    const w = 200;
    const h = 40;
    const max = Math.max(1, ...days.map((d) => d.revenue));
    return days
      .map((d, i) => {
        const x = (i / (days.length - 1)) * w;
        const y = h - (d.revenue / max) * h;
        return `${x.toFixed(1)},${y.toFixed(1)}`;
      })
      .join(' ');
  }

  // ── Alert generation ────────────────────────────────────────────────────
  alerts(): { severity: Status; text: string }[] {
    if (!this.data) return [];
    const list: { severity: Status; text: string }[] = [];

    if (this.marginStatus() === 'red') {
      list.push({
        severity: 'red',
        text: `Marge sehr niedrig (${this.formatPct(this.data.profitMarginPctLast30)}). Preise oder Einkauf prüfen.`,
      });
    }
    if (this.trendStatus() === 'red') {
      list.push({
        severity: 'red',
        text: `Umsatz fällt (${this.formatPct(this.data.revenueTrendPct, true)} vs. Vormonat).`,
      });
    }
    if (this.roasStatus() === 'red' && this.data.adSpendLast30 > 0) {
      list.push({
        severity: 'red',
        text: `ROAS unter 2× — Werbung verliert Geld.`,
      });
    }
    if (this.data.inventoryWarnings.length > 0) {
      const top = this.data.inventoryWarnings[0];
      list.push({
        severity: 'yellow',
        text: `Niedriger Bestand: ${top.name} (${top.stock} Stk).`,
      });
    }
    if (this.data.deadStock.length > 0) {
      const top = this.data.deadStock[0];
      list.push({
        severity: 'yellow',
        text: `${this.data.deadStock.length} Produkte > 60 Tage ohne Verkauf — z. B. ${top.name}.`,
      });
    }
    if (this.returnRateStatus() === 'red') {
      list.push({
        severity: 'red',
        text: `Retourenquote ${this.formatPct(this.data.returnRateLast30Pct)} — Produktbeschreibungen prüfen.`,
      });
    }
    if (this.goalStatus() === 'green') {
      list.push({
        severity: 'green',
        text: `🎯 Monatsziel erreicht — sauberer Monat.`,
      });
    } else if (this.trendStatus() === 'green') {
      list.push({
        severity: 'green',
        text: `Umsatz wächst (${this.formatPct(this.data.revenueTrendPct, true)}). Was funktioniert, weiterfahren.`,
      });
    }
    return list;
  }

  private todayStr(): string {
    const d = new Date();
    const pad = (n: number) => String(n).padStart(2, '0');
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
  }
}
