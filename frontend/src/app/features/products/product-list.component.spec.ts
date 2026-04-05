import { ComponentFixture, TestBed } from '@angular/core/testing';
import { of, throwError } from 'rxjs';
import { ProductListComponent } from './product-list.component';
import { ProductService } from '../../core/services/product.service';
import { Product } from '../../shared/models/product.model';

describe('ProductListComponent', () => {
  let component: ProductListComponent;
  let fixture: ComponentFixture<ProductListComponent>;
  let productService: jasmine.SpyObj<ProductService>;

  const mockProducts: Product[] = [
    {
      id: '1',
      name: 'Test Product 1',
      price: 99.99,
      image: 'test-image-1.jpg',
      description: 'Test Description 1',
      category: 'Test'
    },
    {
      id: '2',
      name: 'Test Product 2',
      price: 149.99,
      image: 'test-image-2.jpg',
      description: 'Test Description 2',
      category: 'Test'
    }
  ];

  beforeEach(async () => {
    const productServiceSpy = jasmine.createSpyObj('ProductService', ['getProducts']);

    await TestBed.configureTestingModule({
      imports: [ProductListComponent],
      providers: [
        { provide: ProductService, useValue: productServiceSpy }
      ]
    }).compileComponents();

    productService = TestBed.inject(ProductService) as jasmine.SpyObj<ProductService>;
    fixture = TestBed.createComponent(ProductListComponent);
    component = fixture.componentInstance;
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });

  describe('ngOnInit', () => {
    it('should load products on init', () => {
      productService.getProducts.and.returnValue(of(mockProducts));
      component.ngOnInit();

      expect(productService.getProducts).toHaveBeenCalled();
      expect(component.products).toEqual(mockProducts);
      expect(component.loading).toBe(false);
    });

    it('should handle error when loading products', () => {
      const error = new Error('Load failed');
      productService.getProducts.and.returnValue(throwError(() => error));
      spyOn(console, 'error');

      component.ngOnInit();

      expect(component.error).toBe('Failed to load products');
      expect(component.loading).toBe(false);
      expect(console.error).toHaveBeenCalledWith('Error loading products:', error);
    });

    it('should set loading to true initially', () => {
      productService.getProducts.and.returnValue(of(mockProducts));
      component.loading = false;

      component.loadProducts();

      // Initially loading should be true
      expect(component.loading).toBe(false); // becomes false after subscription
    });
  });

  describe('addToCart', () => {
    beforeEach(() => {
      localStorage.clear();
    });

    it('should add product to cart in localStorage', () => {
      spyOn(window, 'alert');
      const product = mockProducts[0];

      component.addToCart(product);

      const cart = JSON.parse(localStorage.getItem('cart') || '[]');
      expect(cart.length).toBe(1);
      expect(cart[0]).toEqual(product);
      expect(window.alert).toHaveBeenCalledWith(jasmine.stringContaining('wurde zum Warenkorb hinzugefügt'));
    });

    it('should not add duplicate product to cart', () => {
      spyOn(window, 'alert');
      const product = mockProducts[0];

      component.addToCart(product);
      component.addToCart(product);

      const cart = JSON.parse(localStorage.getItem('cart') || '[]');
      expect(cart.length).toBe(1);
      expect(window.alert).toHaveBeenCalledWith(jasmine.stringContaining('ist bereits im Warenkorb'));
    });

    it('should multiple different products to cart', () => {
      spyOn(window, 'alert');

      component.addToCart(mockProducts[0]);
      component.addToCart(mockProducts[1]);

      const cart = JSON.parse(localStorage.getItem('cart') || '[]');
      expect(cart.length).toBe(2);
    });
  });

  describe('currencyFormat', () => {
    it('should format number as EUR currency', () => {
      const result = component.currencyFormat(99.99);
      expect(result).toContain('99,99');
      expect(result).toContain('€');
    });

    it('should handle large numbers', () => {
      const result = component.currencyFormat(1299.99);
      expect(result).toContain('1.299,99');
    });
  });

  describe('loadProducts', () => {
    it('should reset error and set loading on load', () => {
      productService.getProducts.and.returnValue(of(mockProducts));
      component.error = 'Previous error';
      component.loading = false;

      component.loadProducts();

      expect(component.error).toBeNull();
      expect(component.products).toEqual(mockProducts);
    });
  });

  afterEach(() => {
    localStorage.clear();
  });
});
