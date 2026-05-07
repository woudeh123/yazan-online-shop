import { Injectable } from '@angular/core';
import {
  ActivatedRouteSnapshot,
  CanActivate,
  Router,
  RouterStateSnapshot,
  UrlTree,
} from '@angular/router';
import { AuthService } from './core/services/auth.service';

@Injectable({ providedIn: 'root' })
export class AdminGuard implements CanActivate {
  constructor(private auth: AuthService, private router: Router) {}

  canActivate(
    _route: ActivatedRouteSnapshot,
    state: RouterStateSnapshot,
  ): boolean | UrlTree {
    if (this.auth.isAdmin) {
      return true;
    }
    // Not an admin (or not logged in): send to /auth, preserving the original
    // URL incl. query params so the deep-link from a notification mail
    // (e.g. /admin?order=abc-123) survives the login round-trip.
    if (!this.auth.isLoggedIn) {
      return this.router.createUrlTree(['/auth'], {
        queryParams: { returnUrl: state.url },
      });
    }
    // Logged in but not an admin: regular customers go to the shop.
    return this.router.createUrlTree(['/products']);
  }
}
