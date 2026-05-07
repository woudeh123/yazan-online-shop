import { Injectable } from '@angular/core';
import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { Observable, retry, timer } from 'rxjs';
import { Product } from '../../shared/models/product.model';
import { environment } from '../../../environments/environment';

const networkRetry = {
  count: 2,
  delay: (err: HttpErrorResponse, retryCount: number) => {
    if (err.status >= 400) throw err; // don't retry 4xx/5xx
    return timer(retryCount * 1000);
  }
};

export interface PresignedUpload {
  uploadUrl: string;
  fields: Record<string, string>;
  imageUrl: string;
  maxBytes: number;
}

@Injectable({
  providedIn: 'root'
})
export class ProductService {
  private readonly apiUrl = `${environment.apiUrl}/products`;

  constructor(private http: HttpClient) {}

  getProducts(): Observable<Product[]> {
    return this.http.get<Product[]>(this.apiUrl).pipe(retry(networkRetry));
  }

  getProductById(id: string): Observable<Product> {
    return this.http.get<Product>(`${this.apiUrl}/${id}`).pipe(retry(networkRetry));
  }

  /** Up to 4 related products (same category, excludes the source). */
  getRelatedProducts(id: string): Observable<Product[]> {
    return this.http.get<Product[]>(`${this.apiUrl}/${id}/related`)
      .pipe(retry(networkRetry));
  }

  addProduct(product: Omit<Product, 'id'>): Observable<Product> {
    return this.http.post<Product>(this.apiUrl, product);
  }

  updateProduct(product: Product): Observable<Product> {
    return this.http.put<Product>(`${this.apiUrl}/${product.id}`, product);
  }

  deleteProduct(id: string): Observable<void> {
    return this.http.delete<void>(`${this.apiUrl}/${id}`);
  }

  /**
   * Backend now returns a presigned POST (not PUT) — that lets S3 enforce
   * Content-Type and a max content-length-range at the storage layer.
   */
  getUploadUrl(filename: string, contentType: string): Observable<PresignedUpload> {
    return this.http.post<PresignedUpload>(
      `${this.apiUrl}/upload-url`,
      { filename, contentType },
    );
  }

  /**
   * Multipart POST to S3. The auth interceptor skips non-API URLs so no
   * Authorization header leaks into the cross-origin S3 request.
   */
  uploadToS3(presigned: PresignedUpload, file: File): Observable<void> {
    const form = new FormData();
    Object.entries(presigned.fields).forEach(([k, v]) => form.append(k, v));
    // The "file" field name is what S3 expects for presigned POST uploads.
    form.append('file', file, file.name);
    return this.http.post<void>(presigned.uploadUrl, form);
  }
}
