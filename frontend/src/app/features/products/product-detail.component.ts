import { Component, OnInit } from '@angular/core';
import { ActivatedRoute, Router } from '@angular/router';
import { ProductService } from '../../core/services/product.service';
import { Product } from '../../shared/models/product.model';

@Component({
  selector: 'app-product-detail',
  templateUrl: './product-detail.component.html',
  styleUrls: ['./product-detail.component.scss']
})
export class ProductDetailComponent implements OnInit {
  product: Product | null = null;
  loading = true;
  error: string | null = null;
  selectedImageIndex = 0;

  constructor(
    private route: ActivatedRoute,
    private router: Router,
    private productService: ProductService
  ) {}

  ngOnInit(): void {
    const id = this.route.snapshot.paramMap.get('id');
    if (!id) {
      this.router.navigate(['/products']);
      return;
    }
    this.productService.getProductById(id).subscribe({
      next: (product) => {
        this.product = product;
        this.loading = false;
      },
      error: () => {
        this.error = 'Produkt konnte nicht geladen werden.';
        this.loading = false;
      }
    });
  }

  selectImage(index: number): void {
    this.selectedImageIndex = index;
  }

  prevImage(): void {
    if (!this.product) return;
    this.selectedImageIndex =
      (this.selectedImageIndex - 1 + this.product.images.length) % this.product.images.length;
  }

  nextImage(): void {
    if (!this.product) return;
    this.selectedImageIndex =
      (this.selectedImageIndex + 1) % this.product.images.length;
  }

  get stock(): number {
    return this.product?.stock ?? 0;
  }

  get isSoldOut(): boolean {
    return this.stock <= 0;
  }

  addToCart(): void {
    if (!this.product || this.isSoldOut) return;
    const cartStr = localStorage.getItem('cart');
    const cart: Product[] = cartStr ? JSON.parse(cartStr) : [];
    if (!cart.find(p => p.id === this.product!.id)) {
      cart.push(this.product);
      localStorage.setItem('cart', JSON.stringify(cart));
    }
  }

  isInCart(): boolean {
    if (!this.product) return false;
    const cartStr = localStorage.getItem('cart');
    const cart: Product[] = cartStr ? JSON.parse(cartStr) : [];
    return cart.some(p => p.id === this.product!.id);
  }

  goBack(): void {
    this.router.navigate(['/products']);
  }

  formatPrice(value: number): string {
    return new Intl.NumberFormat('de-DE', {
      style: 'currency',
      currency: 'EUR'
    }).format(value);
  }
}
