import { Component } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { environment } from '../../../environments/environment';

@Component({
  selector: 'app-newsletter-form',
  templateUrl: './newsletter-form.component.html',
  styleUrls: ['./newsletter-form.component.scss'],
})
export class NewsletterFormComponent {
  email = '';
  loading = false;
  successMessage = '';
  errorMessage = '';

  constructor(private http: HttpClient) {}

  submit(): void {
    if (this.loading) return;
    const email = (this.email || '').trim();
    if (!email) {
      this.errorMessage = 'Bitte E-Mail eingeben.';
      return;
    }
    this.loading = true;
    this.errorMessage = '';
    this.successMessage = '';
    this.http.post<{ message: string }>(`${environment.apiUrl}/newsletter/subscribe`, { email })
      .subscribe({
        next: (res) => {
          this.loading = false;
          this.successMessage = res?.message || 'Schau in dein Postfach!';
          this.email = '';
        },
        error: (err) => {
          this.loading = false;
          this.errorMessage = err?.error?.error || 'Anmeldung fehlgeschlagen.';
        },
      });
  }
}
