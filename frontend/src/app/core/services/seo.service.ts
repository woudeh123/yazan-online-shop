import { Injectable } from '@angular/core';
import { Meta, Title } from '@angular/platform-browser';
import { Product } from '../../shared/models/product.model';

const SITE_NAME = 'OUDEH';
const SITE_BASE = 'https://shop.oudehonline.com';

interface PageMeta {
  title: string;
  description: string;
  imageUrl?: string;
  url?: string;
  type?: 'website' | 'product';
}

/**
 * Centralised <title>, <meta>, OpenGraph, Twitter-Card and JSON-LD updates.
 *
 * This is a SPA (no SSR), but Google now executes JS so the runtime updates
 * are picked up. Social-media scrapers (WhatsApp, Facebook) read static HTML
 * and won't see these — for that we'd need pre-rendering or Angular Universal.
 */
@Injectable({ providedIn: 'root' })
export class SeoService {
  constructor(private title: Title, private meta: Meta) {}

  setPage(p: PageMeta): void {
    const fullTitle = `${p.title} | ${SITE_NAME}`;
    this.title.setTitle(fullTitle);

    const url = p.url || (typeof window !== 'undefined' ? window.location.href : SITE_BASE);
    const image = p.imageUrl || `${SITE_BASE}/assets/og-default.jpg`;

    const tags = [
      { name: 'description', content: p.description },
      { property: 'og:title', content: fullTitle },
      { property: 'og:description', content: p.description },
      { property: 'og:type', content: p.type || 'website' },
      { property: 'og:url', content: url },
      { property: 'og:image', content: image },
      { property: 'og:site_name', content: SITE_NAME },
      { name: 'twitter:card', content: 'summary_large_image' },
      { name: 'twitter:title', content: fullTitle },
      { name: 'twitter:description', content: p.description },
      { name: 'twitter:image', content: image },
    ];
    for (const t of tags) {
      const sel = (t as any).property
        ? `property='${(t as any).property}'`
        : `name='${(t as any).name}'`;
      this.meta.updateTag(t, sel);
    }
  }

  /** Inject a Product JSON-LD block — picked up by Google's product search. */
  setProductSchema(product: Product): void {
    const data = {
      '@context': 'https://schema.org/',
      '@type': 'Product',
      name: product.name,
      description: product.description,
      image: product.images,
      sku: product.id,
      ...(product.category ? { category: product.category } : {}),
      offers: {
        '@type': 'Offer',
        priceCurrency: 'EUR',
        price: product.price.toFixed(2),
        availability: (product.stock ?? 0) > 0
          ? 'https://schema.org/InStock'
          : 'https://schema.org/OutOfStock',
        url: typeof window !== 'undefined' ? window.location.href : SITE_BASE,
      },
    };
    this.upsertJsonLd('product-schema', data);
  }

  removeProductSchema(): void {
    this.removeJsonLd('product-schema');
  }

  private upsertJsonLd(id: string, data: object): void {
    if (typeof document === 'undefined') return;
    let el = document.getElementById(id) as HTMLScriptElement | null;
    if (!el) {
      el = document.createElement('script');
      el.id = id;
      el.type = 'application/ld+json';
      document.head.appendChild(el);
    }
    el.textContent = JSON.stringify(data);
  }

  private removeJsonLd(id: string): void {
    if (typeof document === 'undefined') return;
    const el = document.getElementById(id);
    if (el && el.parentNode) el.parentNode.removeChild(el);
  }
}
