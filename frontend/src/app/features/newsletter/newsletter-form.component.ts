import { Component } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { TranslateService } from '@ngx-translate/core';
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

  constructor(private http: HttpClient, private t: TranslateService) {}

  submit(): void {
    if (this.loading) return;
    const email = (this.email || '').trim();
    if (!email) {
      this.errorMessage = this.t.instant('footer.newsletterEmptyEmail');
      return;
    }
    this.loading = true;
    this.errorMessage = '';
    this.successMessage = '';
    this.http.post<{ message: string }>(`${environment.apiUrl}/newsletter/subscribe`, { email })
      .subscribe({
        next: () => {
          this.loading = false;
          this.successMessage = this.t.instant('footer.newsletterSent');
          this.email = '';
        },
        error: (err) => {
          this.loading = false;
          // Backend returns localized German error strings; fall back to generic key
          this.errorMessage = err?.error?.error || this.t.instant('footer.newsletterError');
        },
      });
  }
}
