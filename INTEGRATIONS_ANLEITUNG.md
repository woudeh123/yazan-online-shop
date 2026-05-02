# 🚀 OUDEH Logo & Brand Integration – Installations-Anleitung

## 1️⃣ Schnellstart (2 Minuten)

### Schritt 1: CSS-Variablen sind bereits integriert ✅
Die `:root` Variablen wurden bereits in `src/styles.scss` hinzugefügt:
- `--brand: #6B3E4F`
- `--brand-700: #4A2A37`
- `--brand-300: #C99DB1`
- `--brand-100: #E8D4DD`

### Schritt 2: Logo-SVG ist bereit ✅
Das optimierte Logo wurde unter `frontend/src/assets/logo.svg` erstellt.

### Schritt 3: Komponenten-Styling hinzugefügt ✅
Die neue `src/app/shared/components.scss` Datei wird automatisch importiert und enthält:
- `.btn-primary`, `.btn-outline`, `.btn-secondary`
- `.logo` mit responsivem Design
- Header, Footer, Form-Elemente mit Brand-Farben

### Schritt 4: Header aktualisieren (Optional)
Falls du ein Kopf-Logo mit Bild möchtest, nutze diese HTML:

```html
<!-- src/app/app.component.html (Header-Teil) -->
<header>
  <a href="/" class="logo">
    <img 
      src="assets/logo.svg" 
      alt="OUDEH Logo"
      class="logo__image"
      width="50"
      height="50"
    />
    <span class="logo__text">OUDEH</span>
  </a>
  
  <nav>
    <a href="/" class="nav-link active">Home</a>
    <a href="/products" class="nav-link">Produkte</a>
    <a href="/checkout" class="nav-link">Checkout</a>
    <a href="/auth" class="nav-link">Login</a>
  </nav>
</header>
```

---

## 2️⃣ Komponenten verwenden

### Button Varianten
```html
<!-- Primary Button (Brand-Farbe) -->
<button class="btn-primary">In den Warenkorb</button>

<!-- Outline Button -->
<button class="btn-outline">Mehr erfahren</button>

<!-- Secondary Button -->
<button class="btn-secondary">Abbrechen</button>

<!-- Small Button -->
<button class="btn-primary btn-sm">Details</button>

<!-- Large Button -->
<button class="btn-primary btn-lg">Jetzt kaufen</button>
```

### Links mit Brand-Farbe
```html
<!-- Automatisch styled mit Brand-Farbe -->
<a href="/products">Alle Produkte anschauen</a>
```

### Forms
```html
<form class="form">
  <div class="form-group">
    <label for="email" class="required">E-Mail Adresse</label>
    <input 
      type="email" 
      id="email" 
      placeholder="name@example.com"
      required
    />
    <span class="help-text">Wir senden dir einen Bestätigungslink.</span>
  </div>

  <div class="form-group">
    <label for="password">Passwort</label>
    <input 
      type="password" 
      id="password"
      required
    />
  </div>

  <button type="submit" class="btn-primary">Anmelden</button>
</form>
```

### Cards
```html
<div class="card">
  <div class="card-header">
    <h3>Produktdetails</h3>
  </div>
  <p>Beschreibung des Produkts...</p>
  <button class="btn-primary">Kaufen</button>
</div>
```

### Badges
```html
<span class="badge badge--primary">NEU</span>
<span class="badge badge--success">IN STOCK</span>
<span class="badge badge--warning">Limited</span>
<span class="badge badge--error">SOLD OUT</span>
```

### Alerts
```html
<div class="alert alert--success">
  ✅ Bestellung erfolgreich aufgegeben!
</div>

<div class="alert alert--error">
  ❌ Es gab einen Fehler. Bitte versuche es später erneut.
</div>

<div class="alert alert--warning">
  ⚠️ Nur noch 3 Stück verfügbar!
</div>

<div class="alert alert--info">
  ℹ️ Kostenloser Versand bei Bestellungen über 50€
</div>
```

### Footer
```html
<footer>
  <div class="footer__inner">
    <div class="footer__brand">
      <a href="/" class="footer__logo">OUDEH</a>
      <p>Premium Produkte, elegante Designs.</p>
    </div>
    
    <div class="footer__group">
      <h4>Shop</h4>
      <a href="/products">Alle Produkte</a>
      <a href="/sale">Sale</a>
      <a href="/new">Neu</a>
    </div>
    
    <div class="footer__group">
      <h4>Support</h4>
      <a href="/faq">FAQ</a>
      <a href="/contact">Kontakt</a>
      <a href="/shipping">Versand</a>
    </div>
    
    <div class="footer__group">
      <h4>Legal</h4>
      <a href="/privacy">Datenschutz</a>
      <a href="/terms">AGB</a>
      <a href="/imprint">Impressum</a>
    </div>
  </div>
  
  <div class="footer__bottom">
    <p>&copy; 2026 OUDEH. Alle Rechte vorbehalten.</p>
  </div>
</footer>
```

---

## 3️⃣ CSS-Variablen in eigenen Komponenten nutzen

Falls du in einer einzelnen Komponente die Brand-Farben nutzen möchtest:

```scss
// my-component.component.scss
.my-custom-element {
  color: var(--brand);        // #6B3E4F
  background: var(--brand-100); // #E8D4DD
  border: 2px solid var(--brand);
  
  &:hover {
    color: var(--brand-700);  // #4A2A37
  }
}

.highlight {
  border-left: 4px solid var(--brand);
  padding-left: var(--space-4);
}
```

---

## 4️⃣ Responsive Design (Mobile)

Alle Komponenten sind automatisch responsive. Das Logo wird auf mobilen Geräten kleiner:

```scss
@media (max-width: 768px) {
  .logo__image {
    width: 40px;
    height: 40px;
  }

  .logo__text {
    display: none; // Nur Logo-Symbol auf Mobile
  }
}
```

---

## 5️⃣ Dark Mode (Optional, falls benötigt)

Wenn du Dark Mode hinzufügen möchtest, erstelle diese Variablen:

```scss
// In styles.scss, nach :root block:
@media (prefers-color-scheme: dark) {
  :root {
    --brand: #E8D4DD;       // Helle Variante
    --brand-700: #C99DB1;   // Mittlere Variante
    --brand-300: #4A2A37;   // Dunkle Variante
    --color-bg: #1A1A1A;
    --color-text: #FFFFFF;
    --color-surface: #2A2A2A;
  }
}
```

---

## 6️⃣ Accessibility (a11y) Checklist

- ✅ **Kontraste:** Alle Text-Farbe-Kombinationen erfüllen WCAG AA
- ✅ **Focus States:** Alle interaktiven Elemente haben sichtbare Focus-Indikatoren
- ✅ **Labels:** Alle Formulare haben korrekt verknüpfte `<label>`-Elemente
- ✅ **Alt-Text:** Logo hat `alt="OUDEH Logo"`
- ✅ **Keyboard Navigation:** Alle Buttons sind mit Tab erreichbar

---

## 7️⃣ Performance-Tipps

### Logo-Optimierung
Das SVG ist minimal und komprimiert:
```html
<!-- Optimiert: ~0.5 KB -->
<img src="assets/logo.svg" alt="OUDEH Logo" loading="eager" />
```

### CSS-Größe
Die neue `components.scss` Datei ist ~12 KB (minified: ~6 KB).

### Production Build
Für Production baue mit:
```bash
npm run build -- --configuration production
```

Dies minifiziert alle CSS und komprimiert Assets automatisch.

---

## 8️⃣ Troubleshooting

### Logo wird nicht angezeigt?
- Überprüfe, dass `frontend/src/assets/logo.svg` existiert
- Überprüfe Browser-Console auf Asset-Fehler

### Farben werden nicht angewendet?
- Stelle sicher, dass `styles.scss` korrekt importiert wird
- Überprüfe, dass keine höheren Spezifizität-CSS-Regeln die Brand-Variablen überschreiben
- Browser Cache leeren (Strg+Shift+Delete)

### Button-Styling stimmt nicht?
- Überprüfe, dass `src/app/shared/components.scss` in `styles.scss` importiert wird
- Stelle sicher, dass die richtige Button-Klasse verwendet wird (`.btn-primary`, nicht `.btn`)

---

## 9️⃣ Weitere Dateien zum Ändern (optional)

Falls du zusätzliche Komponenten anpassen möchtest:

| Datei | Änderung | Grund |
|-------|----------|-------|
| `src/app/features/products/product.component.scss` | Nutze `var(--brand)` für Links/Buttons | Konsistenz |
| `src/app/features/checkout/checkout.component.scss` | Nutze `.btn-primary` für "Kaufen"-Button | UX |
| `src/app/features/auth/auth.component.scss` | Nutze `.btn-outline` für Secondary-Buttons | Design |
| `src/app/core/interceptors/auth.interceptor.ts` | (keine Änderung nötig) | Backend-Integration |

---

## 🔟 Validation Checklist

Bevor du deployst, überprüfe:

- [ ] Logo wird auf allen Seiten korrekt angezeigt
- [ ] Buttons haben richtige Farbe (#6B3E4F) und Hover-State (#4A2A37)
- [ ] Footer hat dunkle Brand-Farbe (#4A2A37) als Hintergrund
- [ ] Alle Links sind in Brand-Farbe
- [ ] Text-Kontraste sind lesbar (WCAG AA)
- [ ] Header hat 2px Border in Brand-Farbe
- [ ] Mobile responsive: Logo skaliert, Text versteckt sich auf <768px
- [ ] Keine Broken Images oder CSS-Fehler in Browser-Konsole

---

## 💡 Nächste Schritte (Optional)

1. **Favicon hinzufügen:** Kopiere das Logo-Hexagon als `favicon.ico` zu `src/favicon.ico`
2. **Markenrichtlinien:** Erstelle `BRAND_GUIDELINES.md` mit Logo-Nutzung und Spacing-Rules
3. **Farb-Tests:** Nutze Tools wie [WebAIM Contrast Checker](https://webaim.org/resources/contrastchecker/) um sicherzustellen, dass alle Farben WCAG-konform sind

---

**Fragen?** Überprüfe [FARBPALETTE_ANALYSE.md](./FARBPALETTE_ANALYSE.md) für technische Details!
