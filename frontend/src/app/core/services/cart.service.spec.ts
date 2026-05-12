import { CartService } from './cart.service';
import { Product } from '../../shared/models/product.model';

const productA: Product = {
  id: 'a',
  name: 'A',
  price: 100,
  images: ['a.jpg'],
  description: '',
  category: 'X',
};
const productB: Product = {
  id: 'b',
  name: 'B',
  price: 200,
  images: ['b.jpg'],
  description: '',
  category: 'X',
};

describe('CartService (pure logic over localStorage)', () => {
  let service: CartService;

  beforeEach(() => {
    localStorage.clear();
    service = new CartService();
  });

  afterEach(() => {
    localStorage.clear();
  });

  describe('add', () => {
    it('adds a new product with default quantity 1', () => {
      const wasNew = service.add(productA);
      const items = service.getItems();
      expect(wasNew).toBe(true);
      expect(items.length).toBe(1);
      expect(items[0].quantity).toBe(1);
    });

    it('increments quantity when product already in cart', () => {
      service.add(productA);
      const wasNew = service.add(productA, 2);
      expect(wasNew).toBe(false);
      expect(service.getItems()[0].quantity).toBe(3);
    });
  });

  describe('remove', () => {
    it('removes product by id', () => {
      service.add(productA);
      service.add(productB);
      service.remove(productA.id);
      const ids = service.getItems().map((i) => i.id);
      expect(ids).toEqual([productB.id]);
    });

    it('is a no-op for unknown id', () => {
      service.add(productA);
      service.remove('does-not-exist');
      expect(service.getItems().length).toBe(1);
    });
  });

  describe('setQuantity', () => {
    it('updates quantity for existing item', () => {
      service.add(productA);
      service.setQuantity(productA.id, 5);
      expect(service.getItems()[0].quantity).toBe(5);
    });

    it('removes item when quantity drops below 1', () => {
      service.add(productA);
      service.setQuantity(productA.id, 0);
      expect(service.getItems().length).toBe(0);
    });
  });

  describe('clear', () => {
    it('empties the cart', () => {
      service.add(productA);
      service.add(productB);
      service.clear();
      expect(service.getItems().length).toBe(0);
    });
  });

  describe('has', () => {
    it('returns true for products in cart', () => {
      service.add(productA);
      expect(service.has(productA.id)).toBe(true);
    });

    it('returns false for products not in cart', () => {
      expect(service.has('missing')).toBe(false);
    });
  });

  describe('count$', () => {
    it('emits the number of distinct products', (done) => {
      const emitted: number[] = [];
      const sub = service.count$.subscribe((n) => emitted.push(n));
      service.add(productA);
      service.add(productB);
      service.add(productA); // duplicate — still 2 distinct
      setTimeout(() => {
        expect(emitted[emitted.length - 1]).toBe(2);
        sub.unsubscribe();
        done();
      });
    });
  });

  describe('malformed storage', () => {
    it('treats invalid JSON as empty cart', () => {
      localStorage.setItem('cart', '{not json');
      expect(service.getItems()).toEqual([]);
    });

    it('defaults missing quantity to 1 on read', () => {
      localStorage.setItem(
        'cart',
        JSON.stringify([{ ...productA }]), // no quantity field
      );
      expect(service.getItems()[0].quantity).toBe(1);
    });
  });
});
