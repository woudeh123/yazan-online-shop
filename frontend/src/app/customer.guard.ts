import { Injectable } from '@angular/core';
import {
  ActivatedRouteSnapshot,
  CanActivate,
  Router,
  RouterStateSnapshot,
  UrlTree,
} from '@angular/router';
import { AuthService } from './core/services/auth.service';

/**
 * Allows logged-in NON-admin users only — used for the customer support
 * portal (`/support`).
 *
 * Architectural intent: customers ask for support; admins manage support
 * operations. An admin must never land on the customer-facing ticket page
 * (no "admin opening tickets against himself"), so we bounce them to their
 * own dashboard at /admin/tickets instead.
 */
@Injectable({ providedIn: 'root' })
export class CustomerGuard implements CanActivate {
  constructor(private auth: AuthService, private router: Router) {}

  canActivate(
    _route: ActivatedRouteSnapshot,
    state: RouterStateSnapshot,
  ): boolean | UrlTree {
    if (!this.auth.isLoggedIn) {
      // Not logged in → login, preserving the deep link.
      return this.router.createUrlTree(['/auth'], {
        queryParams: { returnUrl: state.url },
      });
    }
    if (this.auth.isAdmin) {
      // Admins belong in the operations dashboard, not the customer portal.
      return this.router.createUrlTree(['/admin/tickets']);
    }
    return true;
  }
}
