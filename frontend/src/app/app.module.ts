import { NgModule } from '@angular/core';
import { BrowserModule } from '@angular/platform-browser';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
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
import { SocialProofComponent } from './features/social-proof/social-proof.component';
import { CoreModule } from './core/core.module';
import { SharedModule } from './shared/shared.module';
import { AppRoutingModule } from './app-routing.module';
import { AdminGuard } from './admin.guard';
import { AuthGuard } from './auth.guard';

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
    SocialProofComponent
  ],
  imports: [
    BrowserModule,
    CommonModule,
    FormsModule,
    CoreModule,
    SharedModule,
    AppRoutingModule
  ],
  providers: [AdminGuard, AuthGuard],
  bootstrap: [AppComponent]
})
export class AppModule { }
