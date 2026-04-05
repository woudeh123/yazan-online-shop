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
}

@Injectable({
  providedIn: 'root',
})
export class AuthService {
  private userPool: CognitoUserPool;
  private currentUserSubject = new BehaviorSubject<AuthUser | null>(null);

  currentUser$: Observable<AuthUser | null> = this.currentUserSubject.asObservable();

  get currentUser(): AuthUser | null {
    return this.currentUserSubject.value;
  }

  get isLoggedIn(): boolean {
    return this.currentUser !== null;
  }

  get isAdmin(): boolean {
    return this.currentUser?.groups?.includes('admin') ?? false;
  }

  get idToken(): string | null {
    return this.currentUser?.idToken ?? null;
  }

  private get isConfigured(): boolean {
    return !!(
      environment.cognitoUserPoolId &&
      !environment.cognitoUserPoolId.includes('PLACEHOLDER') &&
      environment.cognitoClientId &&
      !environment.cognitoClientId.includes('PLACEHOLDER')
    );
  }

  constructor() {
    if (this.isConfigured) {
      this.userPool = new CognitoUserPool({
        UserPoolId: environment.cognitoUserPoolId,
        ClientId: environment.cognitoClientId,
      });
      this.restoreSession();
    } else {
      this.userPool = null as any;
      console.warn('Cognito not configured — auth disabled. Set cognitoUserPoolId and cognitoClientId in environment.ts');
    }
  }

  signUp(email: string, password: string, name: string): Promise<void> {
    if (!this.isConfigured) return Promise.reject(new Error('Cognito nicht konfiguriert.'));
    return new Promise((resolve, reject) => {
      const attributes = [
        new CognitoUserAttribute({ Name: 'email', Value: email }),
        new CognitoUserAttribute({ Name: 'name', Value: name }),
      ];

      this.userPool.signUp(email, password, attributes, [], (err: any, result: any) => {
        if (err) {
          reject(err);
        } else {
          resolve();
        }
      });
    });
  }

  confirmSignUp(email: string, code: string): Promise<void> {
    if (!this.isConfigured) return Promise.reject(new Error('Cognito nicht konfiguriert.'));
    return new Promise((resolve, reject) => {
      const cognitoUser = new CognitoUser({
        Username: email,
        Pool: this.userPool,
      });

      cognitoUser.confirmRegistration(code, true, (err: any, result: any) => {
        if (err) {
          reject(err);
        } else {
          resolve();
        }
      });
    });
  }

  signIn(email: string, password: string): Promise<AuthUser> {
    if (!this.isConfigured) return Promise.reject(new Error('Cognito nicht konfiguriert.'));
    return new Promise((resolve, reject) => {
      const cognitoUser = new CognitoUser({
        Username: email,
        Pool: this.userPool,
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
        onFailure: (err: any) => {
          reject(err);
        },
      });
    });
  }

  signOut(): void {
    if (this.isConfigured) {
      const cognitoUser = this.userPool.getCurrentUser();
      if (cognitoUser) {
        cognitoUser.signOut();
      }
    }
    this.currentUserSubject.next(null);
  }

  refreshSession(): Promise<AuthUser | null> {
    if (!this.isConfigured) return Promise.resolve(null);
    return new Promise((resolve) => {
      const cognitoUser = this.userPool.getCurrentUser();
      if (!cognitoUser) {
        resolve(null);
        return;
      }

      cognitoUser.getSession((err: Error | null, session: CognitoUserSession | null) => {
        if (err || !session || !session.isValid()) {
          this.currentUserSubject.next(null);
          resolve(null);
          return;
        }

        const user = this.extractUser(session);
        this.currentUserSubject.next(user);
        resolve(user);
      });
    });
  }

  private restoreSession(): void {
    if (!this.isConfigured) return;
    const cognitoUser = this.userPool.getCurrentUser();
    if (!cognitoUser) return;

    cognitoUser.getSession((err: Error | null, session: CognitoUserSession | null) => {
      if (!err && session && session.isValid()) {
        const user = this.extractUser(session);
        this.currentUserSubject.next(user);
      }
    });
  }

  private extractUser(session: CognitoUserSession): AuthUser {
    const idToken = session.getIdToken();
    const payload = idToken.decodePayload();

    return {
      email: payload['email'] || '',
      name: payload['name'] || '',
      groups: payload['cognito:groups'] || [],
      idToken: idToken.getJwtToken(),
    };
  }
}
