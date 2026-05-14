import { NgModule } from '@angular/core';
import { RouterModule, Routes } from '@angular/router';
import { ProductListComponent } from './features/products/product-list.component';
import { ProductDetailComponent } from './features/products/product-detail.component';
import { CartComponent } from './features/cart/cart.component';
import { CheckoutComponent } from './features/checkout/checkout.component';
import { LegalComponent } from './features/legal/legal.component';
import { AdminComponent } from './features/admin/admin.component';
import { AuthComponent } from './features/auth/auth.component';
import { MyOrdersComponent } from './features/orders/my-orders.component';
import { WishlistComponent } from './features/wishlist/wishlist.component';
import { AccountComponent } from './features/account/account.component';
import { DashboardComponent } from './features/dashboard/dashboard.component';
import { AdminInventoryComponent } from './features/admin-inventory/admin-inventory.component';
import { AdminTodosComponent } from './features/admin-todos/admin-todos.component';
import { SupportComponent } from './features/support/support.component';
import { AdminTicketsComponent } from './features/admin-tickets/admin-tickets.component';
import { AdminGuard } from './admin.guard';
import { AuthGuard } from './auth.guard';
import { CustomerGuard } from './customer.guard';

const routes: Routes = [
  { path: '', redirectTo: 'products', pathMatch: 'full' },
  { path: 'products', component: ProductListComponent },
  { path: 'products/:id', component: ProductDetailComponent },
  { path: 'cart', component: CartComponent },
  // Guest checkout: no AuthGuard. A logged-out customer can reach checkout;
  // the component provisions a passwordless account from their email on
  // order placement (see CheckoutComponent + AuthService.startGuestSession).
  { path: 'checkout', component: CheckoutComponent },
  { path: 'legal', component: LegalComponent },
  { path: 'impressum', component: LegalComponent, data: { page: 'impressum' } },
  { path: 'datenschutz', component: LegalComponent, data: { page: 'datenschutz' } },
  { path: 'agb', component: LegalComponent, data: { page: 'agb' } },
  { path: 'versand', component: LegalComponent, data: { page: 'versand' } },
  { path: 'faq', component: LegalComponent, data: { page: 'faq' } },
  { path: 'admin', component: AdminComponent, canActivate: [AdminGuard] },
  { path: 'admin/dashboard', component: DashboardComponent, canActivate: [AdminGuard] },
  { path: 'admin/inventory', component: AdminInventoryComponent, canActivate: [AdminGuard] },
  { path: 'admin/todos', component: AdminTodosComponent, canActivate: [AdminGuard] },
  { path: 'admin/tickets', component: AdminTicketsComponent, canActivate: [AdminGuard] },
  // Customer support portal — logged-in NON-admins only. CustomerGuard
  // bounces admins to /admin/tickets so the two roles never cross over.
  { path: 'support', component: SupportComponent, canActivate: [CustomerGuard] },
  { path: 'orders', component: MyOrdersComponent, canActivate: [AuthGuard] },
  { path: 'wishlist', component: WishlistComponent, canActivate: [AuthGuard] },
  { path: 'konto', component: AccountComponent, canActivate: [AuthGuard] },
  { path: 'auth', component: AuthComponent },
  { path: '**', redirectTo: 'products' }
];

@NgModule({
  imports: [RouterModule.forRoot(routes)],
  exports: [RouterModule]
})
export class AppRoutingModule {}
