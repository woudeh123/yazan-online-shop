import { NgModule } from '@angular/core';
import { BrowserModule } from '@angular/platform-browser';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { HttpClient } from '@angular/common/http';
import { TranslateLoader, TranslateModule } from '@ngx-translate/core';
import { TranslateHttpLoader } from '@ngx-translate/http-loader';

import { AppComponent } from './app.component';
import { ProductListComponent } from './features/products/product-list.component';
import { ProductDetailComponent } from './features/products/product-detail.component';
import { CartComponent } from './features/cart/cart.component';
import { CheckoutComponent } from './features/checkout/checkout.component';
import { LegalComponent } from './features/legal/legal.component';
import { AdminComponent } from './features/admin/admin.component';
import { AuthComponent } from './features/auth/auth.component';
import { MyOrdersComponent } from './features/orders/my-orders.component';
import { ShopReviewsComponent } from './features/reviews/shop-reviews.component';
import { WishlistComponent } from './features/wishlist/wishlist.component';
import { CookieBannerComponent } from './features/cookie-banner/cookie-banner.component';
import { AccountComponent } from './features/account/account.component';
import { DashboardComponent } from './features/dashboard/dashboard.component';
import { AdminInventoryComponent } from './features/admin-inventory/admin-inventory.component';
import { AdminTodosComponent } from './features/admin-todos/admin-todos.component';
import { SupportComponent } from './features/support/support.component';
import { AdminTicketsComponent } from './features/admin-tickets/admin-tickets.component';
import { SocialProofComponent } from './features/social-proof/social-proof.component';
import { TrustBadgesComponent } from './features/trust-badges/trust-badges.component';
import { NewsletterFormComponent } from './features/newsletter/newsletter-form.component';
import { RecentlyViewedComponent } from './features/recently-viewed/recently-viewed.component';
import { LanguageSwitcherComponent } from './features/language-switcher/language-switcher.component';
import { CoreModule } from './core/core.module';
import { SharedModule } from './shared/shared.module';
import { AppRoutingModule } from './app-routing.module';
import { AdminGuard } from './admin.guard';
import { AuthGuard } from './auth.guard';
import { CustomerGuard } from './customer.guard';

// Load translation JSONs from /assets/i18n/<lang>.json — bundled via the
// `assets` glob in angular.json so they ship with the build.
//
// IMPORTANT: append a per-session timestamp so neither the browser nor
// CloudFront serves a stale dictionary after a deploy. Without this, the
// shop's "Cache-Control: max-age=31536000, immutable" on /assets/* would
// pin the old translations for up to a year and any newly added keys
// render as raw "footer.copyright"-style placeholders for visitors who
// were on the site before the deploy.
const I18N_CACHE_BUST = Date.now();
export function HttpLoaderFactory(http: HttpClient) {
  return new TranslateHttpLoader(http, './assets/i18n/', `.json?v=${I18N_CACHE_BUST}`);
}

@NgModule({
  declarations: [
    AppComponent,
    ProductListComponent,
    ProductDetailComponent,
    CartComponent,
    CheckoutComponent,
    LegalComponent,
    AdminComponent,
    AuthComponent,
    MyOrdersComponent,
    ShopReviewsComponent,
    WishlistComponent,
    CookieBannerComponent,
    AccountComponent,
    DashboardComponent,
    AdminInventoryComponent,
    AdminTodosComponent,
    SupportComponent,
    AdminTicketsComponent,
    SocialProofComponent,
    TrustBadgesComponent,
    NewsletterFormComponent,
    RecentlyViewedComponent,
    LanguageSwitcherComponent
  ],
  imports: [
    BrowserModule,
    CommonModule,
    FormsModule,
    CoreModule,
    SharedModule,
    AppRoutingModule,
    TranslateModule.forRoot({
      defaultLanguage: localStorage.getItem('lang') || 'de',
      loader: {
        provide: TranslateLoader,
        useFactory: HttpLoaderFactory,
        deps: [HttpClient],
      },
    })
  ],
  providers: [AdminGuard, AuthGuard, CustomerGuard],
  bootstrap: [AppComponent]
})
export class AppModule { }
