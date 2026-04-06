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

  addProduct(product: Omit<Product, 'id'>): Observable<Product> {
    return this.http.post<Product>(this.apiUrl, product);
  }

  updateProduct(product: Product): Observable<Product> {
    return this.http.put<Product>(`${this.apiUrl}/${product.id}`, product);
  }

  deleteProduct(id: string): Observable<void> {
    return this.http.delete<void>(`${this.apiUrl}/${id}`);
  }

  getUploadUrl(filename: string, contentType: string): Observable<{ uploadUrl: string; imageUrl: string }> {
    return this.http.post<{ uploadUrl: string; imageUrl: string }>(
      `${this.apiUrl}/upload-url`,
      { filename, contentType }
    );
  }

  uploadToS3(uploadUrl: string, file: File): Observable<void> {
    // Use HttpClient directly — the auth interceptor skips non-API URLs,
    // so no Authorization header is added to the presigned S3 request.
    return this.http.put<void>(uploadUrl, file, {
      headers: { 'Content-Type': file.type }
    });
  }
}
