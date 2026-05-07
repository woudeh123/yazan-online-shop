import { Component, Input } from '@angular/core';

interface Badge {
  icon: string;
  title: string;
  subtitle: string;
}

/**
 * Static, reusable trust-badge strip. Slim/full variants because the same
 * badges appear in the footer (slim, monochrome) and the checkout sidebar
 * (full, coloured). No props beyond `variant` to keep the call sites tidy.
 */
@Component({
  selector: 'app-trust-badges',
  templateUrl: './trust-badges.component.html',
  styleUrls: ['./trust-badges.component.scss'],
})
export class TrustBadgesComponent {
  @Input() variant: 'full' | 'slim' = 'full';

  readonly badges: Badge[] = [
    {
      icon: 'truck',
      title: 'Schnelle Lieferung',
      subtitle: '1–3 Werktage per DHL',
    },
    {
      icon: 'undo',
      title: '30 Tage Rückgabe',
      subtitle: 'Risikofrei testen',
    },
    {
      icon: 'shield',
      title: 'SSL-verschlüsselt',
      subtitle: 'Sichere Datenübertragung',
    },
    {
      icon: 'card',
      title: 'Sichere Zahlung',
      subtitle: 'PayPal · SEPA-Überweisung',
    },
  ];
}
