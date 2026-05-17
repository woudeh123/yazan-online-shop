import { Component, OnDestroy, OnInit } from '@angular/core';
import { Subscription } from 'rxjs';
import { ConsentService } from '../../core/services/consent.service';

/**
 * Minimal GDPR/TTDSG cookie banner.
 *
 * The actual consent state lives in {@link ConsentService} — this component
 * only renders the prompt and forwards button clicks. That keeps a single
 * source of truth so analytics / marketing scripts can subscribe to the
 * service and react instantly when the user (de)cides.
 */
@Component({
  selector: 'app-cookie-banner',
  templateUrl: './cookie-banner.component.html',
  styleUrls: ['./cookie-banner.component.scss'],
})
export class CookieBannerComponent implements OnInit, OnDestroy {
  visible = false;
  private sub?: Subscription;

  constructor(private consent: ConsentService) {}

  ngOnInit(): void {
    // Show the banner only while no decision exists. Re-evaluates if the
    // user resets their choice from the legal page (consent.reset()).
    this.sub = this.consent.consent$.subscribe((rec) => {
      this.visible = rec === null;
    });
  }

  ngOnDestroy(): void {
    this.sub?.unsubscribe();
  }

  acceptAll(): void {
    this.consent.acceptAll();
  }

  acceptEssential(): void {
    this.consent.acceptEssential();
  }
}
