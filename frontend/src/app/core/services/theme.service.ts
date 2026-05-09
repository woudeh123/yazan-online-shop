import { Injectable } from '@angular/core';
import { BehaviorSubject, Observable } from 'rxjs';

export type Theme = 'light' | 'dark';

const STORAGE_KEY = 'theme';

/**
 * Light/dark theme switcher. Setting `data-theme` on <html> is enough to
 * flip the CSS custom properties defined in styles.scss — no per-component
 * change needed.
 *
 * Initial value: explicit user choice in localStorage > OS preference > light.
 */
@Injectable({ providedIn: 'root' })
export class ThemeService {
  private subject: BehaviorSubject<Theme>;
  /** Current theme as observable so the toggle can re-render on change. */
  theme$: Observable<Theme>;

  constructor() {
    const initial = this.detectInitial();
    this.apply(initial);
    this.subject = new BehaviorSubject<Theme>(initial);
    this.theme$ = this.subject.asObservable();
  }

  get current(): Theme { return this.subject.value; }

  toggle(): void {
    this.set(this.current === 'dark' ? 'light' : 'dark');
  }

  set(theme: Theme): void {
    this.apply(theme);
    localStorage.setItem(STORAGE_KEY, theme);
    this.subject.next(theme);
  }

  private detectInitial(): Theme {
    const saved = localStorage.getItem(STORAGE_KEY) as Theme | null;
    if (saved === 'light' || saved === 'dark') return saved;
    if (typeof window !== 'undefined' && window.matchMedia &&
        window.matchMedia('(prefers-color-scheme: dark)').matches) {
      return 'dark';
    }
    return 'light';
  }

  private apply(theme: Theme): void {
    if (typeof document === 'undefined') return;
    document.documentElement.setAttribute('data-theme', theme);
  }
}
