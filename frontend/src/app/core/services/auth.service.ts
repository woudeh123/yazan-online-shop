import { Injectable, NgZone, OnDestroy } from '@angular/core';
import { BehaviorSubject, Observable, Subscription, fromEvent, merge } from 'rxjs';
import { auditTime } from 'rxjs/operators';
import {
  CognitoUserPool,
  CognitoUser,
  AuthenticationDetails,
  CognitoUserAttribute,
  CognitoUserSession,
  ICognitoStorage,
} from 'amazon-cognito-identity-js';
import { environment } from '../../../environments/environment';

export interface AuthUser {
  email: string;
  name?: string;
  groups: string[];
  idToken: string;
  accessToken: string;
}

const REMEMBER_FLAG_KEY = 'auth.remember';
const IDLE_LOGOUT_MS = 30 * 60 * 1000; // 30 min inactivity

/**
 * Custom storage that the Cognito SDK uses for cached tokens.
 *
 * - "remember me" ON  -> writes to localStorage (survives browser restart, capped
 *   at 1 day by the Cognito refresh-token validity).
 * - "remember me" OFF -> writes to sessionStorage (cleared when the tab closes).
 *
 * The mode is decided once per browser session by reading REMEMBER_FLAG_KEY from
 * localStorage so we stay consistent across page reloads inside the same session.
 */
class SwitchableCognitoStorage implements ICognitoStorage {
  private get backend(): Storage {
    const remember = localStorage.getItem(REMEMBER_FLAG_KEY) === '1';
    return remember ? localStorage : sessionStorage;
  }
  setItem(key: string, value: string): void {
    this.backend.setItem(key, value);
  }
  getItem(key: string): string | null {
    // Read from both stores so a token written in either mode is still found
    // after the user toggles the checkbox or reopens the tab.
    return sessionStorage.getItem(key) ?? localStorage.getItem(key);
  }
  removeItem(key: string): void {
    sessionStorage.removeItem(key);
    localStorage.removeItem(key);
  }
  clear(): void {
    // Only clear our Cognito keys, not the user's whole storage (which would
    // also wipe the cart, etc.).
    [sessionStorage, localStorage].forEach((store) => {
      Object.keys(store)
        .filter((k) => k.startsWith('CognitoIdentityServiceProvider.'))
        .forEach((k) => store.removeItem(k));
    });
  }
}

@Injectable({
  providedIn: 'root',
})
export class AuthService implements OnDestroy {
  private userPool: CognitoUserPool | null = null;
  private storage = new SwitchableCognitoStorage();
  private currentUserSubject = new BehaviorSubject<AuthUser | null>(null);
  currentUser$: Observable<AuthUser | null> = this.currentUserSubject.asObservable();

  private idleTimer: ReturnType<typeof setTimeout> | null = null;
  private activitySub: Subscription | null = null;

  constructor(private zone: NgZone) {
    if (this.isConfigured) {
      this.userPool = new CognitoUserPool({
        UserPoolId: environment.cognitoUserPoolId,
        ClientId: environment.cognitoClientId,
        Storage: this.storage,
      });
      this.restoreSession();
    } else {
      console.warn('Cognito not configured — auth disabled.');
    }
  }

  /** --- Getters --- */
  get currentUser(): AuthUser | null {
    return this.currentUserSubject.value;
  }

  get isLoggedIn(): boolean {
    return !!this.currentUser;
  }

  get isAdmin(): boolean {
    return this.currentUser?.groups.includes('admin') ?? false;
  }

  get idToken(): string | null {
    return this.currentUser?.idToken ?? null;
  }

  get accessToken(): string | null {
    return this.currentUser?.accessToken ?? null;
  }

  get rememberMe(): boolean {
    return localStorage.getItem(REMEMBER_FLAG_KEY) === '1';
  }

  private get isConfigured(): boolean {
    return !!(
      environment.cognitoUserPoolId &&
      !environment.cognitoUserPoolId.includes('PLACEHOLDER') &&
      environment.cognitoClientId &&
      !environment.cognitoClientId.includes('PLACEHOLDER')
    );
  }

  /** --- Sign Up --- */
  signUp(email: string, password: string, name: string): Promise<void> {
    if (!this.isConfigured) return Promise.reject(new Error('Cognito not configured.'));

    return new Promise((resolve, reject) => {
      const attributes = [
        new CognitoUserAttribute({ Name: 'email', Value: email }),
        new CognitoUserAttribute({ Name: 'name', Value: name }),
      ];

      this.userPool!.signUp(email, password, attributes, [], (err) => {
        if (err) reject(err);
        else resolve();
      });
    });
  }

  /** --- Confirm Sign Up --- */
  confirmSignUp(email: string, code: string): Promise<void> {
    if (!this.isConfigured) return Promise.reject(new Error('Cognito not configured.'));

    return new Promise((resolve, reject) => {
      const cognitoUser = new CognitoUser({
        Username: email,
        Pool: this.userPool!,
        Storage: this.storage,
      });

      cognitoUser.confirmRegistration(code, true, (err: Error | null) => {
        if (err) reject(err);
        else resolve();
      });
    });
  }

  /** --- Sign In ---
   * @param remember when false, the SDK caches tokens in sessionStorage so they
   *                 are wiped on tab close. When true, localStorage is used.
   */
  signIn(email: string, password: string, remember = false): Promise<AuthUser> {
    if (!this.isConfigured) return Promise.reject(new Error('Cognito not configured.'));

    // Decide storage mode BEFORE the Cognito SDK writes any token caches.
    if (remember) localStorage.setItem(REMEMBER_FLAG_KEY, '1');
    else localStorage.removeItem(REMEMBER_FLAG_KEY);
    // Wipe any leftover tokens from a previous session so they don't bleed into
    // the new (possibly opposite) storage mode.
    this.storage.clear();

    return new Promise((resolve, reject) => {
      const cognitoUser = new CognitoUser({
        Username: email,
        Pool: this.userPool!,
        Storage: this.storage,
      });

      const authDetails = new AuthenticationDetails({
        Username: email,
        Password: password,
      });

      cognitoUser.authenticateUser(authDetails, {
        onSuccess: (session: CognitoUserSession) => {
          const user = this.extractUser(session);
          this.currentUserSubject.next(user);
          this.startIdleWatch();
          resolve(user);
        },
        onFailure: (err) => reject(err),
      });
    });
  }

  /** --- Forgot Password (request code) --- */
  forgotPassword(email: string): Promise<void> {
    if (!this.isConfigured) return Promise.reject(new Error('Cognito not configured.'));

    return new Promise((resolve, reject) => {
      const cognitoUser = new CognitoUser({
        Username: email,
        Pool: this.userPool!,
        Storage: this.storage,
      });

      cognitoUser.forgotPassword({
        onSuccess: () => resolve(),
        onFailure: (err) => reject(err),
      });
    });
  }

  /** --- Confirm New Password (with code) --- */
  confirmForgotPassword(email: string, code: string, newPassword: string): Promise<void> {
    if (!this.isConfigured) return Promise.reject(new Error('Cognito not configured.'));

    return new Promise((resolve, reject) => {
      const cognitoUser = new CognitoUser({
        Username: email,
        Pool: this.userPool!,
        Storage: this.storage,
      });

      cognitoUser.confirmPassword(code, newPassword, {
        onSuccess: () => resolve(),
        onFailure: (err) => reject(err),
      });
    });
  }

  /** --- Sign Out --- */
  signOut(): void {
    if (this.isConfigured) {
      const cognitoUser = this.userPool!.getCurrentUser();
      if (cognitoUser) cognitoUser.signOut();
    }
    this.storage.clear();
    localStorage.removeItem(REMEMBER_FLAG_KEY);
    this.stopIdleWatch();
    this.currentUserSubject.next(null);
  }

  /** --- Refresh Session ---
   * Returns the latest user, refreshing the session via the cached refresh token
   * if needed. Returns null if the refresh token has expired (caller should
   * route to /auth).
   */
  refreshSession(): Promise<AuthUser | null> {
    if (!this.isConfigured) return Promise.resolve(null);

    return new Promise((resolve) => {
      const cognitoUser = this.userPool!.getCurrentUser();
      if (!cognitoUser) {
        this.currentUserSubject.next(null);
        return resolve(null);
      }

      cognitoUser.getSession((err: Error | null, session: CognitoUserSession | null) => {
        if (err || !session || !session.isValid()) {
          this.currentUserSubject.next(null);
          return resolve(null);
        }

        const user = this.extractUser(session);
        this.currentUserSubject.next(user);
        resolve(user);
      });
    });
  }

  /** --- Restore Session ---
   * Called once on app boot. If the cached session is valid we revive it and
   * start the idle watcher; if the refresh token is gone we silently stay
   * logged out.
   */
  private restoreSession(): void {
    if (!this.isConfigured) return;

    const cognitoUser = this.userPool!.getCurrentUser();
    if (!cognitoUser) return;

    cognitoUser.getSession((err: Error | null, session: CognitoUserSession | null) => {
      if (!err && session && session.isValid()) {
        const user = this.extractUser(session);
        this.currentUserSubject.next(user);
        this.startIdleWatch();
      } else {
        // Stale tokens — purge so we don't read them again later.
        this.storage.clear();
      }
    });
  }

  /** --- Extract AuthUser from CognitoUserSession --- */
  private extractUser(session: CognitoUserSession): AuthUser {
    const idToken = session.getIdToken();
    const accessToken = session.getAccessToken();
    const payload = idToken.decodePayload();

    return {
      email: payload['email'] || '',
      name: payload['name'] || '',
      groups: payload['cognito:groups'] || [],
      idToken: idToken.getJwtToken(),
      accessToken: accessToken.getJwtToken(),
    };
  }

  /** --- Idle watcher ---
   * Auto-logs out after IDLE_LOGOUT_MS without a mouse/key/touch event. Runs
   * outside Angular's zone so we don't kick a change-detection storm on every
   * mouse move.
   */
  private startIdleWatch(): void {
    this.stopIdleWatch();
    this.zone.runOutsideAngular(() => {
      this.activitySub = merge(
        fromEvent(window, 'mousemove'),
        fromEvent(window, 'keydown'),
        fromEvent(window, 'touchstart'),
        fromEvent(window, 'click'),
      )
        .pipe(auditTime(1000))
        .subscribe(() => this.bumpIdleTimer());
      this.bumpIdleTimer();
    });
  }

  private stopIdleWatch(): void {
    if (this.activitySub) {
      this.activitySub.unsubscribe();
      this.activitySub = null;
    }
    if (this.idleTimer) {
      clearTimeout(this.idleTimer);
      this.idleTimer = null;
    }
  }

  private bumpIdleTimer(): void {
    if (this.idleTimer) clearTimeout(this.idleTimer);
    this.idleTimer = setTimeout(() => {
      this.zone.run(() => {
        console.info('[auth] auto-logout after inactivity');
        this.signOut();
      });
    }, IDLE_LOGOUT_MS);
  }

  ngOnDestroy(): void {
    this.stopIdleWatch();
  }
}
