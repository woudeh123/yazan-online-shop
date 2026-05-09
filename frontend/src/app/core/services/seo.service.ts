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

    // Two helpers because Angular's MetaDefinition type rejects optional
    // attributes — a tag uses EITHER `name` OR `property`, never both.
    this.setNamed('description', p.description);
    this.setNamed('twitter:card', 'summary_large_image');
    this.setNamed('twitter:title', fullTitle);
    this.setNamed('twitter:description', p.description);
    this.setNamed('twitter:image', image);

    this.setProperty('og:title', fullTitle);
    this.setProperty('og:description', p.description);
    this.setProperty('og:type', p.type || 'website');
    this.setProperty('og:url', url);
    this.setProperty('og:image', image);
    this.setProperty('og:site_name', SITE_NAME);
  }

  private setNamed(name: string, content: string): void {
    this.meta.updateTag({ name, content }, `name='${name}'`);
  }

  private setProperty(property: string, content: string): void {
    this.meta.updateTag({ property, content }, `property='${property}'`);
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
