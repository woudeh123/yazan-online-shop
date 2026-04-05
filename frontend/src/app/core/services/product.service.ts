import { Injectable } from '@angular/core';
import { Observable, of } from 'rxjs';
import { Product } from '../../shared/models/product.model';

@Injectable({
  providedIn: 'root'
})
export class ProductService {

  private readonly STORAGE_KEY = 'oudeh_products';

  private readonly DEFAULT_PRODUCTS: Product[] = [
    {
      id: '1',
      name: 'MacBook Pro 16" M3 Max',
      price: 3499.00,
      image: 'https://images.unsplash.com/photo-1517336714731-489689fd1ca8?w=600&h=400&fit=crop',
      description: 'Apple M3 Max Chip, 36 GB RAM, 1 TB SSD, Liquid Retina XDR Display. Das ultimative Notebook für Profis.',
      category: 'Apple'
    },
    {
      id: '2',
      name: 'ThinkPad X1 Carbon Gen 11',
      price: 1899.00,
      image: 'https://images.unsplash.com/photo-1588872657578-7efd1f1555ed?w=600&h=400&fit=crop',
      description: 'Intel Core i7-1365U, 32 GB RAM, 512 GB SSD. Der Business-Klassiker – ultraleicht und zuverlässig.',
      category: 'Business'
    },
    {
      id: '3',
      name: 'Dell XPS 15 OLED',
      price: 2199.00,
      image: 'https://images.unsplash.com/photo-1593642632559-0c6d3fc62b89?w=600&h=400&fit=crop',
      description: 'Intel Core i9, 32 GB RAM, 1 TB SSD, 3.5K OLED Display. Perfekt für Kreative und Designer.',
      category: 'Creator'
    },
    {
      id: '4',
      name: 'ASUS ROG Zephyrus G16',
      price: 2599.00,
      image: 'https://images.unsplash.com/photo-1603302576837-37561b2e2302?w=600&h=400&fit=crop',
      description: 'Intel Core i9, RTX 4090, 32 GB RAM, 240Hz Display. Gaming-Power ohne Kompromisse.',
      category: 'Gaming'
    },
    {
      id: '5',
      name: 'Microsoft Surface Laptop 5',
      price: 1299.00,
      image: 'https://images.unsplash.com/photo-1625842268584-8f3296236761?w=600&h=400&fit=crop',
      description: 'Intel Core i7, 16 GB RAM, 512 GB SSD, PixelSense Touchscreen. Elegant und leistungsstark.',
      category: 'Ultrabook'
    },
    {
      id: '6',
      name: 'HP Spectre x360 14',
      price: 1599.00,
      image: 'https://images.unsplash.com/photo-1496181133206-80ce9b88a853?w=600&h=400&fit=crop',
      description: 'Intel Core i7, 16 GB RAM, 1 TB SSD, 2-in-1 Convertible mit OLED Touch. Vielseitig und premium.',
      category: '2-in-1'
    }
  ];

  constructor() {
    if (!localStorage.getItem(this.STORAGE_KEY)) {
      localStorage.setItem(this.STORAGE_KEY, JSON.stringify(this.DEFAULT_PRODUCTS));
    }
  }

  private loadProducts(): Product[] {
    const data = localStorage.getItem(this.STORAGE_KEY);
    return data ? JSON.parse(data) : this.DEFAULT_PRODUCTS;
  }

  private saveProducts(products: Product[]): void {
    localStorage.setItem(this.STORAGE_KEY, JSON.stringify(products));
  }

  getProducts(): Observable<Product[]> {
    return of(this.loadProducts());
  }

  getProductById(id: string): Observable<Product | undefined> {
    return of(this.loadProducts().find(p => p.id === id));
  }

  addProduct(product: Omit<Product, 'id'>): Product {
    const products = this.loadProducts();
    const newProduct: Product = {
      ...product,
      id: Date.now().toString()
    };
    products.push(newProduct);
    this.saveProducts(products);
    return newProduct;
  }

  updateProduct(product: Product): void {
    const products = this.loadProducts();
    const idx = products.findIndex(p => p.id === product.id);
    if (idx !== -1) {
      products[idx] = product;
      this.saveProducts(products);
    }
  }

  deleteProduct(id: string): void {
    const products = this.loadProducts().filter(p => p.id !== id);
    this.saveProducts(products);
  }
}
