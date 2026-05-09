import { Component, OnInit } from '@angular/core';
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
  ) {}

  ngOnInit(): void {
    // Subscribe rather than read once: ensures the icon flips immediately
    // when toggled from anywhere (e.g. account page in the future).
    this.themeService.theme$.subscribe(t => this.theme = t);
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
