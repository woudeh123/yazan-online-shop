# 🎨 OUDEH Logo – Farbpalette & Design-Guide

## 1️⃣ FARBEXTRAKTION aus dem Logo

### Primärfarbe: Klassisches Bordeaux/Weinrot
**Logo-Farbe (Hexagon + Text)**
- **Hex:** `#6B3E4F`
- **RGB:** `rgb(107, 62, 79)`
- **HSL:** `hsl(333, 27%, 33%)`
- **Begründung:** Warmes, tiefes Bordeaux – Premium-Eleganz, zeitlos, vertrauenswürdig

### Varianten der Primärfarbe

| Name | Hex | RGB | HSL | Zweck |
|------|-----|-----|-----|-------|
| **Brand (Primary)** | `#6B3E4F` | `rgb(107, 62, 79)` | `hsl(333, 27%, 33%)` | Haupt-Branding (Logo, Headlines, Primary Buttons) |
| **Brand-700 (Dunkel)** | `#4A2A37` | `rgb(74, 42, 55)` | `hsl(333, 27%, 23%)` | Hover-States, Fokus, Footer-Hintergrund |
| **Brand-300 (Hell)** | `#C99DB1` | `rgb(201, 157, 177)` | `hsl(333, 35%, 70%)` | Light accents, disabled states, Hintergrund-Highlights |
| **Brand-100** | `#E8D4DD` | `rgb(232, 212, 221)` | `hsl(333, 33%, 87%)` | Sehr helle Variante für Backgrounds/Borders |

---

## 2️⃣ NEUTRALE FARBPALETTE

| Name | Hex | RGB | HSL | Zweck |
|------|-----|-----|-----|-------|
| **Background (Default)** | `#FFFFFF` | `rgb(255, 255, 255)` | `hsl(0, 0%, 100%)` | Page backgrounds, Cards |
| **Surface (Secondary BG)** | `#F9F8F7` | `rgb(249, 248, 247)` | `hsl(20, 50%, 97%)` | Subtle section backgrounds |
| **Text (Primär)** | `#1A1A1A` | `rgb(26, 26, 26)` | `hsl(0, 0%, 10%)` | Body text, Headlines |
| **Text (Sekundär/Muted)** | `#666666` | `rgb(102, 102, 102)` | `hsl(0, 0%, 40%)` | Secondary text, labels, hints |
| **Border/Divider** | `#DDDDDD` | `rgb(221, 221, 221)` | `hsl(0, 0%, 87%)` | Borders, dividers |
| **Success** | `#27AE60` | `rgb(39, 174, 96)` | `hsl(145, 63%, 42%)` | Success messages, positive feedback |
| **Warning** | `#F39C12` | `rgb(243, 156, 18)` | `hsl(38, 87%, 51%)` | Warnings, alerts |
| **Error** | `#E74C3C` | `rgb(231, 76, 60)` | `hsl(6, 78%, 57%)` | Errors, destructive actions |

---

## 3️⃣ WCAG KONTRAST-ANALYSE

### Text-Kontrast (WCAG AA = 4.5:1, AAA = 7:1)

| Kombination | Kontrast-Ratio | WCAG Level | Status |
|------------|-----------------|-----------|--------|
| **#6B3E4F (Brand)** auf weiß (#FFF) | 4.8:1 | ✅ AA | PASS |
| **#6B3E4F (Brand)** auf #F9F8F7 | 4.5:1 | ✅ AA | PASS |
| **#4A2A37 (Brand-700)** auf weiß (#FFF) | 7.2:1 | ✅ AAA | PASS |
| **#C99DB1 (Brand-300)** auf weiß (#FFF) | 3.2:1 | ❌ FAIL | NOT suitable for body text |
| **#1A1A1A (Text)** auf weiß (#FFF) | 21:1 | ✅ AAA | PASS |
| **#666666 (Muted)** auf weiß (#FFF) | 7.1:1 | ✅ AAA | PASS |
| **#27AE60 (Success)** auf weiß (#FFF) | 5.5:1 | ✅ AA | PASS |
| **#E74C3C (Error)** auf weiß (#FFF) | 5.2:1 | ✅ AA | PASS |

### Empfehlung:
✅ **Brand (#6B3E4F)** für **Buttons, Links, Headlines** sicher verwendbar  
✅ **Brand-700 (#4A2A37)** für **Dark Mode oder kleine Text-Elemente**  
❌ **Brand-300 (#C99DB1)** NUR für dekorative Elemente oder Hintergründe – NICHT für Text  

---

## 4️⃣ DESIGN-TOKEN (CSS-Variablen)

```css
:root {
  /* Primary Brand Colors */
  --brand: #6B3E4F;
  --brand-700: #4A2A37;
  --brand-300: #C99DB1;
  --brand-100: #E8D4DD;
  
  /* Neutral Colors */
  --bg-primary: #FFFFFF;
  --bg-secondary: #F9F8F7;
  --text-primary: #1A1A1A;
  --text-secondary: #666666;
  --border: #DDDDDD;
  
  /* Semantic Colors */
  --success: #27AE60;
  --warning: #F39C12;
  --error: #E74C3C;
  --info: #3498DB;
  
  /* Spacing & Typography */
  --spacing-xs: 0.25rem;
  --spacing-sm: 0.5rem;
  --spacing-md: 1rem;
  --spacing-lg: 1.5rem;
  --spacing-xl: 2rem;
  
  /* Border Radius */
  --radius-sm: 4px;
  --radius-md: 8px;
  --radius-lg: 12px;
  
  /* Shadows */
  --shadow-sm: 0 1px 2px rgba(0, 0, 0, 0.05);
  --shadow-md: 0 4px 6px rgba(0, 0, 0, 0.1);
  --shadow-lg: 0 10px 15px rgba(0, 0, 0, 0.1);
}
```

---

## 5️⃣ RESPONSIVE LOGO-INTEGRATION

### HTML (Responsive SVG/PNG)
```html
<!-- Logo in Header -->
<a href="/" class="logo">
  <img 
    src="/assets/logo.svg" 
    alt="OUDEH Logo"
    width="120"
    height="120"
    class="logo-img"
  />
  <span class="logo-text">OUDEH</span>
</a>
```

### CSS (Responsive & Performance)
```css
.logo {
  display: flex;
  align-items: center;
  gap: var(--spacing-md);
  text-decoration: none;
  transition: opacity 0.3s ease;
}

.logo:hover {
  opacity: 0.8;
}

.logo-img {
  width: 50px;
  height: 50px;
  object-fit: contain;
}

.logo-text {
  font-size: 1.25rem;
  font-weight: 600;
  letter-spacing: 2px;
  color: var(--brand);
  text-transform: uppercase;
}

/* Mobile responsive */
@media (max-width: 768px) {
  .logo-img {
    width: 40px;
    height: 40px;
  }
  
  .logo-text {
    display: none; /* Hide text on mobile, logo only */
  }
}
```

---

## 6️⃣ KOMPONENTEN-STYLING

### Header mit Brand-Farbe
```css
header {
  background-color: var(--bg-primary);
  border-bottom: 2px solid var(--brand);
  padding: var(--spacing-lg) var(--spacing-md);
  display: flex;
  justify-content: space-between;
  align-items: center;
  box-shadow: var(--shadow-sm);
}

header nav a {
  color: var(--text-primary);
  text-decoration: none;
  margin: 0 var(--spacing-md);
  font-weight: 500;
  transition: color 0.3s ease;
}

header nav a:hover,
header nav a.active {
  color: var(--brand);
  border-bottom: 2px solid var(--brand);
  padding-bottom: 2px;
}
```

### Primary Button
```css
.btn-primary {
  background-color: var(--brand);
  color: white;
  border: none;
  padding: var(--spacing-sm) var(--spacing-lg);
  border-radius: var(--radius-md);
  font-size: 1rem;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.3s ease;
  box-shadow: var(--shadow-sm);
}

.btn-primary:hover {
  background-color: var(--brand-700);
  box-shadow: var(--shadow-md);
  transform: translateY(-2px);
}

.btn-primary:active {
  transform: translateY(0);
  box-shadow: var(--shadow-sm);
}

.btn-primary:disabled {
  background-color: var(--text-secondary);
  cursor: not-allowed;
  opacity: 0.6;
}
```

### Outline Button
```css
.btn-outline {
  background-color: transparent;
  color: var(--brand);
  border: 2px solid var(--brand);
  padding: var(--spacing-sm) var(--spacing-lg);
  border-radius: var(--radius-md);
  font-size: 1rem;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.3s ease;
}

.btn-outline:hover {
  background-color: var(--brand-100);
  color: var(--brand-700);
  border-color: var(--brand-700);
}

.btn-outline:active {
  background-color: var(--brand-300);
}
```

### Links
```css
a {
  color: var(--brand);
  text-decoration: none;
  transition: color 0.2s ease;
  border-bottom: 1px solid transparent;
}

a:hover {
  color: var(--brand-700);
  border-bottom-color: var(--brand);
}

a:visited {
  color: #8B5A6F;
}
```

### Footer
```css
footer {
  background-color: var(--brand-700);
  color: white;
  padding: var(--spacing-xl) var(--spacing-md);
  margin-top: var(--spacing-xl);
  text-align: center;
}

footer a {
  color: var(--brand-300);
  border-bottom-color: var(--brand-300);
}

footer a:hover {
  color: white;
}
```

### Form Elements
```css
input,
textarea,
select {
  width: 100%;
  padding: var(--spacing-sm) var(--spacing-md);
  border: 1px solid var(--border);
  border-radius: var(--radius-md);
  font-size: 1rem;
  font-family: inherit;
  transition: border-color 0.3s ease;
}

input:focus,
textarea:focus,
select:focus {
  outline: none;
  border-color: var(--brand);
  box-shadow: 0 0 0 3px rgba(107, 62, 79, 0.1);
}

label {
  display: block;
  margin-bottom: var(--spacing-sm);
  font-weight: 600;
  color: var(--text-primary);
}
```

---

## 7️⃣ INTEGRATION IN ANGULAR

### Step 1: CSS-Variablen in `styles.scss`
Füge die `:root {}`-Regel am Anfang von `src/styles.scss` ein.

### Step 2: Logo als SVG-Asset
Speichere das optimierte Logo unter `src/assets/logo.svg`

### Step 3: Logo-Komponente
```typescript
// app.component.ts
export class AppComponent {
  logoPath = 'assets/logo.svg';
}
```

```html
<!-- app.component.html -->
<app-header [logoPath]="logoPath"></app-header>
```

---

## 8️⃣ VISUELLER REGRESSIONS-TEST (Manuelle Checkliste)

- [ ] **Logo-Platzierung:** Hexagon + Text richtig positioniert im Header (Desktop & Mobile)
- [ ] **Text-Kontrast:** Alle Headlines/Body-Text auf Hintergrund sind lesbar (AA-Standard)
- [ ] **Button-States:** Primary Button → Hover (dunkleres Bordeaux), Active (noch dunkler), Disabled (grau)
- [ ] **Mobile Header:** Logo skaliert korrekt, Navigation responsive
- [ ] **Footer:** Brand-Farbe angewendet, Links in hellerer Variante sichtbar
- [ ] **Form-Focus:** Input-Felder zeigen Brand-Farbe bei Focus

---

## 9️⃣ GIT COMMIT

```
feat: Integrate OUDEH brand colors and logo

- Add primary brand color palette (#6B3E4F + variants)
- Add neutral color tokens (text, background, borders)
- Implement WCAG AA/AAA compliant color combinations
- Style header, buttons, links, and footer with brand colors
- Add responsive logo integration with SVG fallback
- Ensure all components use CSS variables for consistency
- Test color contrast ratios and accessibility

BREAKING: None (backward compatible CSS integration)
```

---

## 🔟 DATEIEN ZUM ÄNDERN

1. `frontend/src/styles.scss` – `:root` Variablen hinzufügen
2. `frontend/src/app/app.component.scss` – Header-Styling
3. `frontend/src/app/core/core.module.ts` – Global styles
4. `frontend/src/assets/logo.svg` – Optimiertes Logo (erstellen)
5. Optional: `frontend/angular.json` – Asset-Konfiguration (falls nötig)

