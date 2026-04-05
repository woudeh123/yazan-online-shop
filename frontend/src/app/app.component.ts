import { Component, OnInit } from '@angular/core';
import { AuthService } from './core/services/auth.service';

type PageType = 'products' | 'cart' | 'checkout' | 'impressum' | 'datenschutz' | 'agb' | 'versand' | 'faq' | 'admin' | 'auth' | 'orders';

@Component({
  selector: 'app-root',
  templateUrl: './app.component.html',
  styleUrls: ['./app.component.scss']
})
export class AppComponent implements OnInit {
  title = 'OUDEH';
  currentPage: PageType = 'products';
  cartCount = 0;
  showToast = false;
  toastMessage = '';

  constructor(public auth: AuthService) {}

  ngOnInit(): void {
    this.updateCartCount();
  }

  navigate(page: PageType): void {
    // Guard checkout and orders — require login
    if ((page === 'checkout' || page === 'orders') && !this.auth.isLoggedIn) {
      this.currentPage = 'auth';
      this.toast('Bitte melde dich an, um fortzufahren.');
      window.scrollTo({ top: 0, behavior: 'smooth' });
      return;
    }
    // Guard admin — require admin role
    if (page === 'admin' && !this.auth.isAdmin) {
      if (!this.auth.isLoggedIn) {
        this.currentPage = 'auth';
        this.toast('Bitte melde dich als Admin an.');
      } else {
        this.toast('Kein Admin-Zugriff.');
      }
      window.scrollTo({ top: 0, behavior: 'smooth' });
      return;
    }

    this.currentPage = page;
    this.updateCartCount();
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  updateCartCount(): void {
    const cartStr = localStorage.getItem('cart');
    const cart = cartStr ? JSON.parse(cartStr) : [];
    this.cartCount = cart.length;
  }

  onAddedToCart(): void {
    this.updateCartCount();
    this.toast('Zum Warenkorb hinzugefügt');
  }

  onOrderPlaced(): void {
    localStorage.removeItem('cart');
    this.updateCartCount();
    this.navigate('products');
    this.toast('Bestellung erfolgreich aufgegeben!');
  }

  onLoggedIn(): void {
    this.navigate('products');
    this.toast('Erfolgreich angemeldet!');
  }

  onLogout(): void {
    this.auth.signOut();
    this.navigate('products');
    this.toast('Abgemeldet.');
  }

  toast(message: string): void {
    this.toastMessage = message;
    this.showToast = true;
    setTimeout(() => {
      this.showToast = false;
    }, 2500);
  }
}
