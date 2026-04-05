# Yazan Online Shop

Vollständiger Online-Shop mit Angular Frontend und Serverless Backend (AWS Lambda, DynamoDB, Step Functions, PayPal Integration).

## 📂 Struktur

```
yazan-shop/
├── frontend/        # Angular Frontend (Feature 1: Produktliste)
│   ├── src/
│   ├── package.json
│   ├── angular.json
│   └── README.md
├── backend/         # AWS Serverless Backend (separate Projekt)
└── docs/            # Dokumentation
```

## 🚀 Quick Start

### Frontend (Feature 1: Produktliste)

```bash
cd frontend
npm install
npm start
```

Öffne http://localhost:4200/

**Features:**
- ✅ Responsive Produktliste
- ✅ Grid-Layout
- ✅ "In den Warenkorb" Funktionalität
- ✅ localStorage Integration
- ✅ Unit Tests

Siehe [frontend/README.md](./frontend/README.md) für Details.

### Backend

Backend ist in separatem Projekt. Siehe `../yazan-online-shop/` für AWS Lambda Functions.

## 📚 Dokumentation

- [Frontend README](./frontend/README.md) - Angular Projektstruktur, Setup, Features
- `/docs` - Architektur und Deployment Guides (Backend)

## 🔄 Workflow: Feature by Feature

Wir arbeiten iterativ:
1. ✅ Feature 1: Produktliste (DONE)
2. Feedback abwarten
3. Feature 2: Warenkorb-Komponente
4. Feedback abwarten
5. ... weitere Features

## 📝 Tech Stack

**Frontend:**
- Angular 17
- TypeScript 5.2
- SCSS
- RxJS
- Jasmine/Karma

**Backend:**
- AWS Lambda (Node.js)
- DynamoDB
- API Gateway
- Step Functions
- PayPal SDK

## 📄 Lizenz

MIT
