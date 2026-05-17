import { Component, OnInit } from '@angular/core';
import { NavigationEnd, Router } from '@angular/router';
import { filter } from 'rxjs/operators';
import { AnalyticsService } from './core/services/analytics.service';
import { AuthService } from './core/services/auth.service';
import { CartService } from './core/services/cart.service';
import { ThemeService, Theme } from './core/services/theme.service';

@Component({
  selector: 'app-root',
  templateUrl: './app.component.html',
  styleUrls: ['./app.component.scss']
})
export class AppComponent implements OnInit {
  title = 'OUDEH';
  showToast = false;
  toastMessage = '';
  theme: Theme = 'light';
  mobileMenuOpen = false;

  constructor(
    public auth: AuthService,
    public cart: CartService,
    public themeService: ThemeService,
    private router: Router,
    private analytics: AnalyticsService,
  ) {}

  ngOnInit(): void {
    // Subscribe rather than read once: ensures the icon flips immediately
    // when toggled from anywhere (e.g. account page in the future).
    this.themeService.theme$.subscribe(t => this.theme = t);

    // SPA navigations don't emit native page-loads, so we manually feed
    // each route change to GA4. AnalyticsService no-ops when consent
    // hasn't been granted, so this is safe to fire unconditionally.
    this.router.events
      .pipe(filter((e): e is NavigationEnd => e instanceof NavigationEnd))
      .subscribe((e) => this.analytics.trackPageView(e.urlAfterRedirects));
  }

  toggleTheme(): void {
    this.themeService.toggle();
  }

  toggleMobileMenu(): void {
    this.mobileMenuOpen = !this.mobileMenuOpen;
    // Lock body scroll when menu open so background doesn't slide around.
    document.body.style.overflow = this.mobileMenuOpen ? 'hidden' : '';
  }

  closeMobileMenu(): void {
    if (!this.mobileMenuOpen) return;
    this.mobileMenuOpen = false;
    document.body.style.overflow = '';
  }

  toast(message: string): void {
    this.toastMessage = message;
    this.showToast = true;
    setTimeout(() => {
      this.showToast = false;
    }, 2500);
  }
}
