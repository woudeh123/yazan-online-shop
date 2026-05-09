import { Component, Input } from '@angular/core';

interface Badge {
  icon: string;
  /** Translation key for the title — resolved via the `translate` pipe in the
   *  template, so switching language updates the labels without a re-render. */
  titleKey: string;
  subtitleKey: string;
}

/**
 * Static, reusable trust-badge strip. Slim/full variants because the same
 * badges appear in the footer (slim, monochrome) and the checkout sidebar
 * (full, coloured).
 */
@Component({
  selector: 'app-trust-badges',
  templateUrl: './trust-badges.component.html',
  styleUrls: ['./trust-badges.component.scss'],
})
export class TrustBadgesComponent {
  @Input() variant: 'full' | 'slim' = 'full';

  readonly badges: Badge[] = [
    { icon: 'truck',  titleKey: 'trust.shipping', subtitleKey: 'trust.shippingSub' },
    { icon: 'undo',   titleKey: 'trust.returns',  subtitleKey: 'trust.returnsSub'  },
    { icon: 'shield', titleKey: 'trust.ssl',      subtitleKey: 'trust.sslSub'      },
    { icon: 'card',   titleKey: 'trust.payment',  subtitleKey: 'trust.paymentSub'  },
  ];
}
