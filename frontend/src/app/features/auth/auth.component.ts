import { Component, Output, EventEmitter } from '@angular/core';
import { ActivatedRoute, Router } from '@angular/router';
import { AuthService } from '../../core/services/auth.service';

@Component({
  selector: 'app-auth',
  templateUrl: './auth.component.html',
  styleUrls: ['./auth.component.scss'],
})
export class AuthComponent {
  @Output() goBack = new EventEmitter<void>();
  @Output() loggedIn = new EventEmitter<void>();

  mode: 'login' | 'register' | 'confirm' | 'forgot' | 'reset' = 'login';
  email = '';
  password = '';
  passwordConfirm = '';
  name = '';
  confirmCode = '';
  newPassword = '';
  rememberMe = false;
  errorMessage = '';
  loading = false;
  successMessage = '';

  constructor(
    private auth: AuthService,
    private router: Router,
    private route: ActivatedRoute,
  ) {}

  async onLogin(): Promise<void> {
    if (!this.email.trim() || !this.password.trim()) {
      this.errorMessage = 'Bitte E-Mail und Passwort eingeben.';
      return;
    }

    this.loading = true;
    this.errorMessage = '';

    try {
      await this.auth.signIn(this.email.trim(), this.password, this.rememberMe);
      const user = this.auth.currentUser;
      // If a guard sent us here with ?returnUrl=..., honour it (e.g. admin
      // landed via a deep-link mail like /admin?order=abc-123).
      const returnUrl = this.route.snapshot.queryParamMap.get('returnUrl');
      if (returnUrl && returnUrl.startsWith('/')) {
        await this.router.navigateByUrl(returnUrl);
      } else if (user?.groups?.includes('admin')) {
        await this.router.navigate(['/admin']);
      } else {
        await this.router.navigate(['/products']);
      }
    } catch (err: any) {
      if (err.code === 'UserNotConfirmedException') {
        this.mode = 'confirm';
        this.errorMessage = 'Bitte bestätige zuerst deine E-Mail.';
      } else if (err.code === 'NotAuthorizedException') {
        this.errorMessage = 'Falsche E-Mail oder falsches Passwort.';
      } else {
        this.errorMessage = err.message || 'Anmeldung fehlgeschlagen.';
      }
    } finally {
      this.loading = false;
    }
  }

  async onRegister(): Promise<void> {
    if (!this.email.trim() || !this.password.trim() || !this.name.trim()) {
      this.errorMessage = 'Bitte alle Felder ausfüllen.';
      return;
    }
    if (this.password !== this.passwordConfirm) {
      this.errorMessage = 'Die Passwörter stimmen nicht überein.';
      return;
    }

    this.loading = true;
    this.errorMessage = '';

    try {
      await this.auth.signUp(this.email.trim(), this.password, this.name.trim());
      this.passwordConfirm = '';
      this.mode = 'confirm';
      this.successMessage = 'Registrierung erfolgreich! Prüfe deine E-Mails für den Bestätigungscode.';
    } catch (err: any) {
      if (err.code === 'UsernameExistsException') {
        this.errorMessage = 'Diese E-Mail ist bereits registriert.';
      } else if (err.code === 'InvalidPasswordException') {
        this.errorMessage = 'Passwort muss min. 8 Zeichen, Groß-/Kleinbuchstaben und Zahlen enthalten.';
      } else {
        this.errorMessage = err.message || 'Registrierung fehlgeschlagen.';
      }
    } finally {
      this.loading = false;
    }
  }

  async onConfirm(): Promise<void> {
    if (!this.confirmCode.trim()) {
      this.errorMessage = 'Bitte den Bestätigungscode eingeben.';
      return;
    }

    this.loading = true;
    this.errorMessage = '';

    try {
      await this.auth.confirmSignUp(this.email.trim(), this.confirmCode.trim());
      this.successMessage = 'E-Mail bestätigt! Du kannst dich jetzt anmelden.';
      this.mode = 'login';
      this.confirmCode = '';
    } catch (err: any) {
      this.errorMessage = err.message || 'Bestätigung fehlgeschlagen.';
    } finally {
      this.loading = false;
    }
  }

  async onForgotPassword(): Promise<void> {
    if (!this.email.trim()) {
      this.errorMessage = 'Bitte E-Mail eingeben.';
      return;
    }

    this.loading = true;
    this.errorMessage = '';
    this.successMessage = '';

    try {
      await this.auth.forgotPassword(this.email.trim());
      this.mode = 'reset';
      this.successMessage = 'Wir haben dir einen Code per E-Mail geschickt.';
    } catch (err: any) {
      if (err.code === 'UserNotFoundException') {
        this.errorMessage = 'Kein Konto mit dieser E-Mail gefunden.';
      } else if (err.code === 'LimitExceededException') {
        this.errorMessage = 'Zu viele Versuche. Bitte später erneut versuchen.';
      } else {
        this.errorMessage = err.message || 'Anfrage fehlgeschlagen.';
      }
    } finally {
      this.loading = false;
    }
  }

  async onResetPassword(): Promise<void> {
    if (!this.confirmCode.trim() || !this.newPassword.trim()) {
      this.errorMessage = 'Bitte Code und neues Passwort eingeben.';
      return;
    }

    this.loading = true;
    this.errorMessage = '';

    try {
      await this.auth.confirmForgotPassword(
        this.email.trim(),
        this.confirmCode.trim(),
        this.newPassword,
      );
      this.successMessage = 'Passwort geändert! Du kannst dich jetzt anmelden.';
      this.mode = 'login';
      this.confirmCode = '';
      this.newPassword = '';
      this.password = '';
    } catch (err: any) {
      if (err.code === 'CodeMismatchException') {
        this.errorMessage = 'Ungültiger Code.';
      } else if (err.code === 'ExpiredCodeException') {
        this.errorMessage = 'Code abgelaufen. Bitte neuen Code anfordern.';
      } else if (err.code === 'InvalidPasswordException') {
        this.errorMessage = 'Passwort muss min. 8 Zeichen, Groß-/Kleinbuchstaben und Zahlen enthalten.';
      } else {
        this.errorMessage = err.message || 'Zurücksetzen fehlgeschlagen.';
      }
    } finally {
      this.loading = false;
    }
  }

  switchToRegister(): void {
    this.mode = 'register';
    this.errorMessage = '';
    this.successMessage = '';
    this.passwordConfirm = '';
  }

  switchToLogin(): void {
    this.mode = 'login';
    this.errorMessage = '';
    this.successMessage = '';
    this.passwordConfirm = '';
  }

  switchToForgot(): void {
    this.mode = 'forgot';
    this.errorMessage = '';
    this.successMessage = '';
  }
}
