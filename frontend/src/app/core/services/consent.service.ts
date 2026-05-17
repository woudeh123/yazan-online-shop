import { Injectable } from '@angular/core';
import { BehaviorSubject, Observable } from 'rxjs';
import { map, distinctUntilChanged } from 'rxjs/operators';

const STORAGE_KEY = 'cookie.consent';

export interface ConsentRecord {
  decidedAt: string;
  acceptedAll: boolean;
}

/**
 * Single source of truth for GDPR cookie consent.
 *
 * The cookie banner writes here; any feature that wants to load a
 * non-essential script (Google Analytics, Meta Pixel, TikTok, …) reads
 * here and subscribes to `analytics$` so it can hot-toggle when the
 * user changes their choice.
 *
 * Storage shape is intentionally identical to the legacy localStorage
 * key the cookie banner already used, so existing visitors don't see
 * the banner reappear after this lands.
 */
@Injectable({ providedIn: 'root' })
export class ConsentService {
  private readonly subject = new BehaviorSubject<ConsentRecord | null>(this.read());

  /** Emits the full consent record (null if the user hasn't decided yet). */
  readonly consent$: Observable<ConsentRecord | null> = this.subject.asObservable();

  /**
   * Emits a boolean for the analytics/marketing category.
   * `true` only after the user explicitly accepted ALL cookies.
   * `distinctUntilChanged` so subscribers don't re-fire on no-op writes.
   */
  readonly analytics$: Observable<boolean> = this.subject.pipe(
    map((r) => !!r && r.acceptedAll),
    distinctUntilChanged(),
  );

  /** True once the user has clicked either button on the banner. */
  hasDecided(): boolean {
    return this.subject.value !== null;
  }

  /** True iff the user accepted all cookies. */
  analyticsAllowed(): boolean {
    return !!this.subject.value && this.subject.value.acceptedAll;
  }

  current(): ConsentRecord | null {
    return this.subject.value;
  }

  acceptAll(): void {
    this.persist({ decidedAt: new Date().toISOString(), acceptedAll: true });
  }

  acceptEssential(): void {
    this.persist({ decidedAt: new Date().toISOString(), acceptedAll: false });
  }

  /** Wipe the stored choice — used by the "withdraw consent" link in the legal page. */
  reset(): void {
    try { localStorage.removeItem(STORAGE_KEY); } catch { /* SSR / private mode */ }
    this.subject.next(null);
  }

  private persist(rec: ConsentRecord): void {
    try { localStorage.setItem(STORAGE_KEY, JSON.stringify(rec)); } catch { /* ignore */ }
    this.subject.next(rec);
  }

  private read(): ConsentRecord | null {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (!raw) return null;
      const parsed = JSON.parse(raw);
      if (typeof parsed?.acceptedAll === 'boolean') return parsed as ConsentRecord;
      return null;
    } catch {
      return null;
    }
  }
}
