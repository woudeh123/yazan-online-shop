export interface Product {
  id: string;
  name: string;
  price: number;
  cost?: number;
  images: string[];
  description: string;
  category?: string;
  stock?: number;
}
