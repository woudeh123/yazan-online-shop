# Yazan Online Shop - Frontend (Feature 1: Produktliste)

Angular-basiertes Frontend für einen Online-Shop. Feature 1 implementiert die Produktliste mit lokaler Warenkorb-Verwaltung.

## 🚀 Quick Start

### Anforderungen
- Node.js 18+
- npm oder yarn

### Installation

```bash
cd frontend
npm install
```

### Development Server starten

```bash
npm start
```

Öffne http://localhost:4200/ in deinem Browser. Die App wird automatisch neu geladen bei Änderungen.

### Build

```bash
npm run build
```

Output wird im `/dist` Verzeichnis erstellt.

### Tests ausführen

```bash
npm test
```

Tests laufen auf localhost:9876 (Karma).

## 📁 Projektstruktur - Feature 1

```
src/app/
├── core/
│   └── services/
│       └── product.service.ts          # Produktdaten und API-Logik
├── features/
│   └── products/
│       ├── product-list.component.ts   # Hauptkomponente
│       ├── product-list.component.html # Template
│       ├── product-list.component.scss # Styles
│       └── product-list.component.spec.ts # Unit Tests
├── shared/
│   └── models/
│       └── product.model.ts             # TypeScript Interface
├── app.component.ts                     # Root Component
├── app.component.html                   # App Template
├── app.component.scss                   # App Styles
├── app.module.ts                        # Main Module
├── styles.scss                          # Global Styles
└── main.ts                              # Bootstrap
```

## ✨ Feature 1: Produktliste

### Funktionalität
- ✅ Anzeige von 6 Dummy-Produkten
- ✅ Responsive Grid-Layout (mobile, tablet, desktop)
- ✅ "In den Warenkorb" Button
- ✅ Warenkorb in localStorage speichern
- ✅ Duplikatsprüfung im Warenkorb
- ✅ Fehlerbehandlung
- ✅ Loading-State
- ✅ Barrierefreiheit (a11y)

### Komponenten-Details

#### ProductListComponent
- **Inputs**: Keine
- **Outputs**: Keine
- **Service**: ProductService (Injection)
- **State**: products[], loading, error
- **Methods**:
  - `loadProducts()` - Produkte laden
  - `addToCart(product)` - Zu Warenkorb hinzufügen
  - `currencyFormat(value)` - EUR Formatierung

#### ProductService
- `getProducts()` - Observable<Product[]>
- `getProductById(id)` - Observable<Product | undefined>
- Mock-Daten: 6 Produkte

### Styling Features
- SCSS mit verschachtelten Selektoren
- CSS Grid für responsive Layout
- Mobile-first Breakpoints (480px, 768px)
- Hover/Active States
- Fokus-Styles für Accessibility
- CSS Transitions und Transformationen

### Best Practices
- OnDestroy zur Cleanup-Implementierung
- Unsubscribe über takeUntil
- Arrow-Funktionen bei setzen
- TypeScript strict mode
- Input Sanitation
- Error Handling
- Accessible HTML (aria-labels, semantic HTML)

## 🧪 Testing

### Test Coverage - Feature 1

Unit Tests für `ProductListComponent`:
- ✅ Component-Creation
- ✅ ngOnInit Behavior
- ✅ Error Handling
- ✅ addToCart Funktionalität
- ✅ Duplicate Prevention
- ✅ currencyFormat
- ✅ localStorage Integration

Beispiel Test:
```typescript
it('should add product to cart in localStorage', () => {
  const product = mockProducts[0];
  component.addToCart(product);
  
  const cart = JSON.parse(localStorage.getItem('cart') || '[]');
  expect(cart.length).toBe(1);
  expect(cart[0]).toEqual(product);
});
```

Alle Tests ausführen:
```bash
npm test
```

## 📱 Responsive Design

### Breakpoints
- **Desktop**: > 768px (3-spaltig Grid)
- **Tablet**: 480px - 768px (2-spaltig)
- **Mobile**: < 480px (1-spaltig)

### Optimierungen
- Touch-friendly Button Größen
- Lesbare Font-Größen
- Ausreichend Whitespace
- Schnelle Ladezeiten durch Placeholders

## 🔧 Konfiguration

### Environment Variables
Später in `src/environments/`:
- `environment.ts` - Development (API localhost)
- `environment.prod.ts` - Production (API live)

### TypeScript Paths
```json
"@app/*": ["src/app/*"]
"@shared/*": ["src/app/shared/*"]
"@core/*": ["src/app/core/*"]
"@features/*": ["src/app/features/*"]
```

Verwendung:
```typescript
import { Product } from '@shared/models/product.model';
import { ProductService } from '@core/services/product.service';
```

## 📋 Nächste Features (Planned)

1. ✅ **Feature 1**: Produktliste
2. **Feature 2**: Warenkorb-Komponente
3. **Feature 3**: Checkout-Flow
4. **Feature 4**: Authentifizierung
5. **Feature 5**: Order-Management

## 🐛 Debugging

- Browser DevTools:  F12
- Angular DevTools Extension: [Chrome Extension](https://chrome.google.com/webstore/detail/angular-devtools/ienfalfjdbdpebioblfackkekpmne/)
- localStorage anzeigen: DevTools → Application → LocalStorage

## 📚 Ressourcen

- [Angular Docs](https://angular.io/docs)
- [TypeScript Handbook](https://www.typescriptlang.org/docs/)
- [SCSS Documentation](https://sass-lang.com/documentation)
- [Jasmine Testing](https://jasmine.github.io/)

## 📝 Lizenz

MIT
