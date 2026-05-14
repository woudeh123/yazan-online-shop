import { Component, OnInit } from '@angular/core';
import { TranslateService } from '@ngx-translate/core';
import {
  AdminShopReview,
  ReviewService,
  ShopReview,
} from '../../core/services/review.service';
import { AuthService } from '../../core/services/auth.service';

/**
 * Reviews are loaded as the admin shape when the viewer is an admin (so each
 * card carries the `userId` needed to delete), and as the public shape
 * otherwise. The template only ever reads the common fields plus the
 * admin-only delete affordance.
 */
type DisplayReview = ShopReview & Partial<Pick<AdminShopReview, 'userId'>>;

@Component({
  selector: 'app-shop-reviews',
  templateUrl: './shop-reviews.component.html',
  styleUrls: ['./shop-reviews.component.scss'],
})
export class ShopReviewsComponent implements OnInit {
  reviews: DisplayReview[] = [];
  loading = true;
  error = '';

  // Edit form state — initialised from the user's existing review (if any),
  // so re-submitting feels like editing rather than creating.
  myExisting: AdminShopReview | null = null;
  draftRating = 5;
  draftComment = '';
  formOpen = false;
  submitting = false;
  submitError = '';
  submitSuccess = '';

  // Admin moderation — confirmation modal state.
  pendingDelete: DisplayReview | null = null;
  deleting = false;
  deleteError = '';

  constructor(
    public auth: AuthService,
    private reviewService: ReviewService,
    private t: TranslateService,
  ) {}

  ngOnInit(): void {
    this.loadAll();
    if (this.auth.isLoggedIn) {
      this.loadMine();
    }
  }

  loadAll(): void {
    this.loading = true;
    this.error = '';
    // Admins get the moderation list (includes userId); everyone else gets
    // the public list. Same render path — the union type covers both.
    const source$ = this.auth.isAdmin
      ? this.reviewService.adminList()
      : this.reviewService.list();
    source$.subscribe({
      next: (rs) => {
        this.reviews = rs || [];
        this.loading = false;
      },
      error: () => {
        this.error = 'Bewertungen konnten nicht geladen werden.';
        this.loading = false;
      },
    });
  }

  private loadMine(): void {
    this.reviewService.getMine().subscribe({
      next: (res) => {
        this.myExisting = res.review;
        if (res.review) {
          this.draftRating = res.review.rating;
          this.draftComment = res.review.comment || '';
        }
      },
      error: () => {
        // Silent — if /me fails, the user can still write a fresh review.
      },
    });
  }

  toggleForm(): void {
    this.formOpen = !this.formOpen;
    this.submitError = '';
    this.submitSuccess = '';
  }

  setRating(n: number): void {
    if (this.submitting) return;
    this.draftRating = n;
  }

  submit(): void {
    if (this.submitting) return;
    if (this.draftRating < 1 || this.draftRating > 5) {
      this.submitError = 'Bitte 1–5 Sterne wählen.';
      return;
    }
    this.submitting = true;
    this.submitError = '';
    this.submitSuccess = '';
    this.reviewService.submit(this.draftRating, this.draftComment.trim()).subscribe({
      next: (saved) => {
        this.submitting = false;
        this.submitSuccess = this.t.instant(
          this.myExisting ? 'reviews.thanksUpdate' : 'reviews.thanksNew'
        );
        this.myExisting = {
          userId: '',
          userName: saved.userName,
          rating: saved.rating,
          comment: saved.comment,
          createdAt: saved.createdAt || new Date().toISOString(),
          updatedAt: saved.updatedAt,
        };
        // Reload the public list so the new/updated entry appears immediately
        // (the user's own row is re-fetched along with everyone else's).
        this.loadAll();
      },
      error: (err) => {
        this.submitting = false;
        this.submitError = err?.error?.error || 'Speichern fehlgeschlagen.';
      },
    });
  }

  // ── Admin moderation ────────────────────────────────────────────────────
  askDelete(review: DisplayReview): void {
    this.deleteError = '';
    this.pendingDelete = review;
  }

  cancelDelete(): void {
    if (this.deleting) return;
    this.pendingDelete = null;
  }

  confirmDelete(): void {
    if (!this.pendingDelete || this.deleting) return;
    const userId = this.pendingDelete.userId;
    if (!userId) {
      this.deleteError = 'Diese Bewertung hat keine userId — nicht löschbar.';
      return;
    }
    this.deleting = true;
    this.deleteError = '';
    this.reviewService.adminDelete(userId).subscribe({
      next: () => {
        this.deleting = false;
        this.pendingDelete = null;
        // Auto-refresh the list so the deleted card disappears immediately.
        this.loadAll();
      },
      error: (err) => {
        this.deleting = false;
        this.deleteError = err?.error?.error || 'Löschen fehlgeschlagen.';
      },
    });
  }

  formatStars(rating: number): string {
    const r = Math.max(0, Math.min(5, Math.round(rating)));
    return '★'.repeat(r) + '☆'.repeat(5 - r);
  }

  formatDate(value: string | undefined): string {
    if (!value) return '';
    const d = new Date(value);
    if (isNaN(d.getTime())) return value;
    return d.toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric' });
  }

  get averageRating(): number {
    if (!this.reviews.length) return 0;
    const sum = this.reviews.reduce((s, r) => s + (r.rating || 0), 0);
    return Math.round((sum / this.reviews.length) * 10) / 10;
  }
}
