import { Injectable } from '@angular/core';
import { environment } from '../../../environments/environment';
import { ConsentService } from './consent.service';

/**
 * Public-facing event payload shapes. Keep the surface tiny — every
 * call site stays loosely-coupled and any future provider (Meta /
 * TikTok / etc.) only needs to consume these same args.
 */
export interface AnalyticsItem {
  /** Server-side product ID (DDB `id`). */
  id: string;
  /** Human-readable name shown in checkout / GA reports. */
  name: string;
  /** EUR price as a number (NOT a Decimal — gtag wants a number). */
  price: number;
  /** Defaults to 1 if omitted. */
  quantity?: number;
  /** Optional grouping for the catalog. */
  category?: string;
}

declare global {
  interface Window {
    dataLayer?: unknown[];
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    gtag?: (...args: any[]) => void;
  }
}

/**
 * Consent-aware Google Analytics 4 wrapper.
 *
 * Design rules (do NOT break these — they are why the integration is
 * "centralized" instead of sprinkled across components):
 *
 *   1. NO component calls `gtag(...)` directly. Components only call
 *      methods on this service.
 *   2. Nothing loads until the user has accepted analytics cookies
 *      (`ConsentService.analytics$` emits `true`).
 *   3. Script is injected exactly once even if the user toggles
 *      consent on/off — the `loaded` flag is sticky for the session.
 *   4. Every public method early-returns when the script hasn't been
 *      loaded yet, so call sites never need to null-check.
 *   5. If `environment.ga4MeasurementId` is empty (e.g. dev with no
 *      Measurement ID injected), the whole service is a no-op.
 *      Use this for staging / preview builds — no broken events.
 *
 * Adding a new provider later (Meta Pixel, TikTok, …):
 *   - Build a sibling service (`meta.service.ts`) that follows the
 *     same consent-subscription + dynamic-script pattern.
 *   - Add tracking methods with the SAME signatures used here.
 *   - Call sites stay unchanged — they invoke both services through
 *     a thin facade if you want, or have each service self-register.
 */
@Injectable({ providedIn: 'root' })
export class AnalyticsService {
  private loaded = false;
  private readonly measurementId = environment.ga4MeasurementId || '';

  constructor(private consent: ConsentService) {
    if (!this.measurementId) {
      // No ID configured → fully inert. Logged once so an operator
      // checking the console can see why nothing is firing.
      console.info('[analytics] GA4 measurement ID not set — analytics disabled');
      return;
    }
    this.consent.analytics$.subscribe((allowed) => {
      if (allowed) this.load();
      // On revoke we leave the script attached (browser can't really
      // unload it) but we set `consent: denied` so gtag stops sending.
      else this.deny();
    });
  }

  // ── public tracking surface ──────────────────────────────────────────────

  trackPageView(url: string, title?: string): void {
    this.send('page_view', {
      page_location: url,
      page_title: title || document.title,
    });
  }

  trackProductView(item: AnalyticsItem): void {
    this.send('view_item', {
      currency: 'EUR',
      value: item.price * (item.quantity ?? 1),
      items: [this.normalize(item)],
    });
  }

  trackAddToCart(item: AnalyticsItem): void {
    this.send('add_to_cart', {
      currency: 'EUR',
      value: item.price * (item.quantity ?? 1),
      items: [this.normalize(item)],
    });
  }

  trackBeginCheckout(items: AnalyticsItem[], value: number): void {
    this.send('begin_checkout', {
      currency: 'EUR',
      value,
      items: items.map((i) => this.normalize(i)),
    });
  }

  trackPurchase(
    orderId: string,
    value: number,
    items: AnalyticsItem[],
  ): void {
    this.send('purchase', {
      transaction_id: orderId,
      currency: 'EUR',
      value,
      items: items.map((i) => this.normalize(i)),
    });
  }

  // ── private plumbing ─────────────────────────────────────────────────────

  private send(event: string, params: Record<string, unknown>): void {
    if (!this.loaded || !window.gtag) return;
    try {
      window.gtag('event', event, params);
    } catch (err) {
      console.warn(`[analytics] gtag '${event}' failed`, err);
    }
  }

  private normalize(item: AnalyticsItem): Record<string, unknown> {
    return {
      item_id: item.id,
      item_name: item.name,
      price: item.price,
      quantity: item.quantity ?? 1,
      ...(item.category ? { item_category: item.category } : {}),
    };
  }

  /**
   * Inject gtag.js + set initial config. Safe to call multiple times —
   * the `loaded` flag short-circuits subsequent calls. Called only after
   * the consent observable says yes.
   */
  private load(): void {
    if (this.loaded || !this.measurementId) return;
    if (typeof document === 'undefined') return; // SSR safety

    window.dataLayer = window.dataLayer || [];
    // gtag is just a thin wrapper that pushes onto dataLayer.
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    window.gtag = function gtag(...args: any[]) {
      (window.dataLayer as unknown[]).push(args);
    };

    // GA4 "consent mode" defaults — flip the analytics-storage flag on
    // because the user has just opted in. Marketing flags stay denied
    // until you add a separate marketing-only category to the banner.
    window.gtag('consent', 'default', {
      analytics_storage: 'granted',
      ad_storage: 'denied',
      ad_user_data: 'denied',
      ad_personalization: 'denied',
    });
    window.gtag('js', new Date());
    window.gtag('config', this.measurementId, {
      // We send page_views manually via trackPageView so SPA navigations
      // are captured — disable auto-emit so we don't double-count.
      send_page_view: false,
      anonymize_ip: true,
    });

    const script = document.createElement('script');
    script.async = true;
    script.src = `https://www.googletagmanager.com/gtag/js?id=${encodeURIComponent(
      this.measurementId,
    )}`;
    document.head.appendChild(script);
    this.loaded = true;
  }

  /**
   * Called when the user revokes consent mid-session. We can't unload
   * gtag.js but `consent: update` tells Google to stop persisting and
   * sending. The flag set here is read on every subsequent event.
   */
  private deny(): void {
    if (!window.gtag) return;
    try {
      window.gtag('consent', 'update', {
        analytics_storage: 'denied',
        ad_storage: 'denied',
      });
    } catch { /* ignore */ }
  }
}
