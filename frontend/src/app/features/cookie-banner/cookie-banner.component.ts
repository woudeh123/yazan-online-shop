import { Component, OnInit } from '@angular/core';

const STORAGE_KEY = 'cookie.consent';

interface ConsentRecord {
  decidedAt: string;
  acceptedAll: boolean;
}

/**
 * Minimal GDPR/TTDSG cookie banner. The shop only uses functional cookies (cart,
 * auth tokens), so we present a single binary "Akzeptieren" / "Nur notwendige".
 * Both choices persist a record so the banner doesn't reappear, and the choice
 * is honoured by any analytics added later.
 */
@Component({
  selector: 'app-cookie-banner',
  templateUrl: './cookie-banner.component.html',
  styleUrls: ['./cookie-banner.component.scss'],
})
export class CookieBannerComponent implements OnInit {
  visible = false;

  ngOnInit(): void {
    this.visible = !this.hasConsent();
  }

  acceptAll(): void {
    this.persist({ decidedAt: new Date().toISOString(), acceptedAll: true });
  }

  acceptEssential(): void {
    this.persist({ decidedAt: new Date().toISOString(), acceptedAll: false });
  }

  private persist(rec: ConsentRecord): void {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(rec));
    this.visible = false;
  }

  private hasConsent(): boolean {
    return !!localStorage.getItem(STORAGE_KEY);
  }
}
