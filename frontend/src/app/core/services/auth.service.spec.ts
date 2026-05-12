/**
 * Unit tests for AuthService — pure getters and the remember-me flag.
 *
 * The Cognito SDK is NOT exercised here. The default `environment.ts`
 * contains 'PLACEHOLDER' values, so `isConfigured` returns false and
 * the constructor skips creating a CognitoUserPool. That keeps these
 * tests fully offline. The signIn/signUp/confirm flows are tested
 * manually against a real user pool during dev — they are not safe
 * to unit-test without the SDK on a real network.
 */

import { TestBed } from '@angular/core/testing';
import { NgZone } from '@angular/core';

import { AuthService, AuthUser } from './auth.service';

describe('AuthService (pure getters)', () => {
  let service: AuthService;

  beforeEach(() => {
    localStorage.clear();
    sessionStorage.clear();
    TestBed.configureTestingModule({ providers: [AuthService, NgZone] });
    service = TestBed.inject(AuthService);
  });

  afterEach(() => {
    localStorage.clear();
    sessionStorage.clear();
  });

  function pretendLoggedIn(overrides: Partial<AuthUser> = {}): AuthUser {
    const user: AuthUser = {
      email: 'max@test.de',
      name: 'Max',
      groups: [],
      idToken: 'id-tok',
      accessToken: 'acc-tok',
      ...overrides,
    };
    // currentUserSubject is private — push via the observable's BehaviorSubject.
    (service as unknown as {
      currentUserSubject: { next: (u: AuthUser | null) => void };
    }).currentUserSubject.next(user);
    return user;
  }

  describe('isLoggedIn / currentUser', () => {
    it('starts logged out', () => {
      expect(service.isLoggedIn).toBe(false);
      expect(service.currentUser).toBeNull();
    });

    it('reflects pushed user', () => {
      pretendLoggedIn();
      expect(service.isLoggedIn).toBe(true);
      expect(service.currentUser?.email).toBe('max@test.de');
    });
  });

  describe('isAdmin', () => {
    it('false when no groups', () => {
      pretendLoggedIn({ groups: [] });
      expect(service.isAdmin).toBe(false);
    });

    it('false when logged out', () => {
      expect(service.isAdmin).toBe(false);
    });

    it('true when admin group present', () => {
      pretendLoggedIn({ groups: ['admin'] });
      expect(service.isAdmin).toBe(true);
    });

    it('false when only other groups', () => {
      pretendLoggedIn({ groups: ['users'] });
      expect(service.isAdmin).toBe(false);
    });
  });

  describe('tokens', () => {
    it('exposes idToken / accessToken when logged in', () => {
      pretendLoggedIn({ idToken: 'X', accessToken: 'Y' });
      expect(service.idToken).toBe('X');
      expect(service.accessToken).toBe('Y');
    });

    it('returns null when logged out', () => {
      expect(service.idToken).toBeNull();
      expect(service.accessToken).toBeNull();
    });
  });

  describe('rememberMe', () => {
    it('false when flag absent', () => {
      expect(service.rememberMe).toBe(false);
    });

    it('true when flag set to "1"', () => {
      localStorage.setItem('auth.remember', '1');
      expect(service.rememberMe).toBe(true);
    });

    it('false for any other value', () => {
      localStorage.setItem('auth.remember', '0');
      expect(service.rememberMe).toBe(false);
    });
  });

  describe('signOut (offline path)', () => {
    it('clears current user', () => {
      pretendLoggedIn();
      service.signOut();
      expect(service.currentUser).toBeNull();
    });

    it('removes the remember flag', () => {
      localStorage.setItem('auth.remember', '1');
      service.signOut();
      expect(localStorage.getItem('auth.remember')).toBeNull();
    });
  });
});
