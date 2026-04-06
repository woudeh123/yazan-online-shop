import { Component, OnInit, Output, EventEmitter } from '@angular/core';
import { ProductService } from '../../core/services/product.service';
import { AuthService } from '../../core/services/auth.service';
import { Product } from '../../shared/models/product.model';

@Component({
  selector: 'app-admin',
  templateUrl: './admin.component.html',
  styleUrls: ['./admin.component.scss']
})
export class AdminComponent implements OnInit {
  @Output() goBack = new EventEmitter<void>();

  products: Product[] = [];
  editingProduct: Product | null = null;

  // Form fields
  formName = '';
  formPrice: number | null = null;
  formImage = '';
  formDescription = '';
  formCategory = '';
  formError = '';
  uploadingImage = false;
  saving = false;

  constructor(
    private productService: ProductService,
    public auth: AuthService
  ) {}

  ngOnInit(): void {
    if (this.auth.isAdmin) {
      this.loadProducts();
    }
  }

  loadProducts(): void {
    this.productService.getProducts().subscribe(p => this.products = p);
  }

  resetForm(): void {
    this.formName = '';
    this.formPrice = null;
    this.formImage = '';
    this.formDescription = '';
    this.formCategory = '';
    this.formError = '';
    this.editingProduct = null;
  }

  addProduct(): void {
    if (!this.validateForm()) return;

    this.saving = true;
    this.productService.addProduct({
      name: this.formName.trim(),
      price: this.formPrice!,
      image: this.formImage.trim(),
      description: this.formDescription.trim(),
      category: this.formCategory.trim()
    }).subscribe({
      next: () => {
        this.saving = false;
        this.resetForm();
        this.loadProducts();
      },
      error: () => {
        this.saving = false;
        this.formError = 'Fehler beim Speichern.';
      }
    });
  }

  startEdit(product: Product): void {
    this.editingProduct = product;
    this.formName = product.name;
    this.formPrice = product.price;
    this.formImage = product.image;
    this.formDescription = product.description;
    this.formCategory = product.category || '';
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  saveEdit(): void {
    if (!this.editingProduct || !this.validateForm()) return;

    this.saving = true;
    this.productService.updateProduct({
      id: this.editingProduct.id,
      name: this.formName.trim(),
      price: this.formPrice!,
      image: this.formImage.trim(),
      description: this.formDescription.trim(),
      category: this.formCategory.trim()
    }).subscribe({
      next: () => {
        this.saving = false;
        this.resetForm();
        this.loadProducts();
      },
      error: () => {
        this.saving = false;
        this.formError = 'Fehler beim Speichern.';
      }
    });
  }

  cancelEdit(): void {
    this.resetForm();
  }

  onFileSelected(event: Event): void {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    if (!file) return;

    if (!file.type.startsWith('image/')) {
      this.formError = 'Bitte nur Bilddateien auswählen (JPG, PNG, WebP).';
      return;
    }

    if (file.size > 2 * 1024 * 1024) {
      this.formError = 'Das Bild darf maximal 2 MB groß sein.';
      return;
    }

    this.uploadingImage = true;
    const reader = new FileReader();
    reader.onload = () => {
      this.formImage = reader.result as string;
      this.uploadingImage = false;
      this.formError = '';
    };
    reader.readAsDataURL(file);
  }

  deleteProduct(id: string): void {
    if (confirm('Dieses Produkt wirklich löschen?')) {
      this.productService.deleteProduct(id).subscribe({
        next: () => this.loadProducts(),
        error: () => this.formError = 'Fehler beim Löschen.'
      });
    }
  }

  formatPrice(value: number): string {
    return new Intl.NumberFormat('de-DE', {
      style: 'currency',
      currency: 'EUR'
    }).format(value);
  }

  private validateForm(): boolean {
    if (!this.formName.trim()) {
      this.formError = 'Bitte einen Produktnamen eingeben.';
      return false;
    }
    if (!this.formPrice || this.formPrice <= 0) {
      this.formError = 'Bitte einen gültigen Preis eingeben.';
      return false;
    }
    if (!this.formImage.trim()) {
      this.formError = 'Bitte eine Bild-URL eingeben.';
      return false;
    }
    if (!this.formDescription.trim()) {
      this.formError = 'Bitte eine Beschreibung eingeben.';
      return false;
    }
    this.formError = '';
    return true;
  }
}
