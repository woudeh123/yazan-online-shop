import { Component, OnInit } from '@angular/core';

@Component({
  selector: 'app-root',
  templateUrl: './app.component.html',
  styleUrls: ['./app.component.scss']
})
export class AppComponent implements OnInit {
  title = 'OUDEH';
  currentPage: 'products' | 'cart' | 'checkout' | 'impressum' | 'datenschutz' | 'agb' | 'versand' | 'faq' | 'admin' = 'products';
  cartCount = 0;
  showToast = false;
  toastMessage = '';

  ngOnInit(): void {
    this.updateCartCount();
  }

  navigate(page: 'products' | 'cart' | 'checkout' | 'impressum' | 'datenschutz' | 'agb' | 'versand' | 'faq' | 'admin'): void {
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

  toast(message: string): void {
    this.toastMessage = message;
    this.showToast = true;
    setTimeout(() => {
      this.showToast = false;
    }, 2500);
  }
}
