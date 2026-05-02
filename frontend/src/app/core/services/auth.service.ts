import { Injectable } from '@angular/core';
import { BehaviorSubject, Observable } from 'rxjs';
import {
  CognitoUserPool,
  CognitoUser,
  AuthenticationDetails,
  CognitoUserAttribute,
  CognitoUserSession,
} from 'amazon-cognito-identity-js';
import { environment } from '../../../environments/environment';

export interface AuthUser {
  email: string;
  name?: string;
  groups: string[];
  idToken: string;
  accessToken: string;
}

@Injectable({
  providedIn: 'root',
})
export class AuthService {
  private userPool: CognitoUserPool | null = null;
  private currentUserSubject = new BehaviorSubject<AuthUser | null>(null);
  currentUser$: Observable<AuthUser | null> = this.currentUserSubject.asObservable();

  constructor() {
    if (this.isConfigured) {
      this.userPool = new CognitoUserPool({
        UserPoolId: environment.cognitoUserPoolId,
        ClientId: environment.cognitoClientId,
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
      });

      cognitoUser.confirmRegistration(code, true, (err: Error | null) => {
        if (err) reject(err);
        else resolve();
      });
    });
  }

  /** --- Sign In --- */
  signIn(email: string, password: string): Promise<AuthUser> {
    if (!this.isConfigured) return Promise.reject(new Error('Cognito not configured.'));

    return new Promise((resolve, reject) => {
      const cognitoUser = new CognitoUser({
        Username: email,
        Pool: this.userPool!,
      });

      const authDetails = new AuthenticationDetails({
        Username: email,
        Password: password,
      });

      cognitoUser.authenticateUser(authDetails, {
        onSuccess: (session: CognitoUserSession) => {
          const user = this.extractUser(session);
          this.currentUserSubject.next(user);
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
    this.currentUserSubject.next(null);
  }

  /** --- Refresh Session --- */
  refreshSession(): Promise<AuthUser | null> {
    if (!this.isConfigured) return Promise.resolve(null);

    return new Promise((resolve) => {
      const cognitoUser = this.userPool!.getCurrentUser();
      if (!cognitoUser) return resolve(null);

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

  /** --- Restore Session --- */
  private restoreSession(): void {
    if (!this.isConfigured) return;

    const cognitoUser = this.userPool!.getCurrentUser();
    if (!cognitoUser) return;

    cognitoUser.getSession((err: Error | null, session: CognitoUserSession | null) => {
      if (!err && session && session.isValid()) {
        const user = this.extractUser(session);
        this.currentUserSubject.next(user);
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
}