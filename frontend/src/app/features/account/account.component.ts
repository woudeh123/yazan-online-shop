import { Component } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { TranslateService } from '@ngx-translate/core';
import { AuthService } from '../../core/services/auth.service';
import { environment } from '../../../environments/environment';

@Component({
  selector: 'app-account',
  templateUrl: './account.component.html',
  styleUrls: ['./account.component.scss'],
})
export class AccountComponent {
  exporting = false;
  exportError = '';

  constructor(
    public auth: AuthService,
    private http: HttpClient,
    private t: TranslateService,
  ) {}

  /** GDPR Art. 15 export — fetch all data, build a downloadable .json blob. */
  exportData(): void {
    if (this.exporting) return;
    this.exporting = true;
    this.exportError = '';
    this.http.get(`${environment.apiUrl}/account/export`).subscribe({
      next: (data) => {
        const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `oudeh-shop-data-${new Date().toISOString().slice(0,10)}.json`;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        URL.revokeObjectURL(url);
        this.exporting = false;
      },
      error: (err) => {
        this.exporting = false;
        this.exportError = err?.error?.error || this.t.instant('account.exportError');
      }
    });
  }
}
