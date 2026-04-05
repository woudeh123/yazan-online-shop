# OUDEH – Premium Laptop Shop

Full-stack online shop with Angular 17 frontend and AWS Serverless backend (SAM, Lambda, DynamoDB, Cognito, PayPal).

## Architecture

```
┌──────────────┐     ┌───────────────┐     ┌───────────────────┐
│  Angular 17  │────▶│  API Gateway  │────▶│  Lambda (Python)  │
│  CloudFront  │     │  HTTP API     │     │  arm64 / 3.13     │
│  S3          │     │  + Cognito    │     └────────┬──────────┘
└──────────────┘     └───────────────┘              │
                                              ┌─────┴─────┐
                                              │ DynamoDB   │
                                              │ Products   │
                                              │ Orders     │
                                              └───────────┘
```

**Frontend:** Angular 17 · TypeScript · SCSS · amazon-cognito-identity-js
**Backend:** Python 3.13 · AWS SAM · Lambda (arm64) · API Gateway HTTP API · DynamoDB · Cognito
**Payments:** PayPal REST API v2 (server-side create & capture)
**CI/CD:** GitHub Actions with OIDC (PR → dev, merge → prod)

## Project Structure

```
yazan-shop/
├── .github/workflows/
│   ├── deploy-dev.yml       # PR → deploy to dev
│   └── deploy-prod.yml      # merge to main → deploy to prod
├── backend/
│   ├── template.yaml         # SAM infrastructure
│   ├── samconfig.toml         # deployment configs (dev/prod)
│   ├── pyproject.toml         # Python deps (Poetry)
│   ├── layers/shared/         # Lambda Layer (shared Python code)
│   ├── src/lambdas/           # Lambda function handlers
│   └── tests/                 # pytest + moto unit tests
├── frontend/
│   ├── src/app/
│   │   ├── core/services/     # AuthService, ProductService, OrderService, PaypalService
│   │   ├── core/interceptors/ # AuthInterceptor (auto-attach ID token)
│   │   ├── features/          # auth, admin, cart, checkout, products, legal
│   │   └── state/cart/        # Cart state (localStorage)
│   └── src/environments/      # local, dev, prod configs
└── README.md
```

## Quick Start

### Frontend

```bash
cd frontend
npm install
npm start
```

Open http://localhost:4200

### Backend (local with SAM CLI)

```bash
cd backend
poetry install
sam build --template-file template.yaml
sam local start-api --env-vars env.json
```

### Run Backend Tests

```bash
cd backend
poetry run pytest tests/ -v
```

## Environments

| Environment | Frontend | Backend | PayPal |
|-------------|----------|---------|--------|
| **local** | `ng serve` (localhost:4200) | `sam local start-api` | sandbox |
| **dev** | CloudFront (auto-deployed on PR) | SAM stack `yazan-shop-dev` | sandbox |
| **prod** | CloudFront (auto-deployed on merge) | SAM stack `yazan-shop-prod` | live |

## API Endpoints

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/products` | None | List all products |
| GET | `/products/{id}` | None | Get single product |
| POST | `/products` | Admin | Create product |
| PUT | `/products/{id}` | Admin | Update product |
| DELETE | `/products/{id}` | Admin | Delete product |
| POST | `/orders` | User | Create order |
| GET | `/orders` | User | List orders (own / all for admin) |
| POST | `/paypal/create-order` | User | Create PayPal order |
| POST | `/paypal/capture-order` | User | Capture PayPal payment |
| POST | `/paypal/webhook` | None | PayPal webhook handler |
| POST | `/admin/seed` | Admin | Seed default products |

## CI/CD Setup

### Required GitHub Secrets

| Secret | Description |
|--------|-------------|
| `AWS_ROLE_ARN_DEV` | IAM role ARN for dev (OIDC) |
| `AWS_ROLE_ARN_PROD` | IAM role ARN for prod (OIDC) |
| `PAYPAL_CLIENT_ID_DEV` | PayPal sandbox client ID |
| `PAYPAL_CLIENT_SECRET_DEV` | PayPal sandbox secret |
| `PAYPAL_CLIENT_ID_PROD` | PayPal live client ID |
| `PAYPAL_CLIENT_SECRET_PROD` | PayPal live secret |
| `FRONTEND_DOMAIN_PROD` | Production domain (for CORS) |

### Deployment Flow

1. **Create PR** → `deploy-dev.yml` deploys to dev stack
2. **Merge to main** → `deploy-prod.yml` runs tests, deploys to prod stack

### AWS OIDC Setup

Create an IAM OIDC identity provider for `token.actions.githubusercontent.com` and a role with permissions for CloudFormation, S3, Lambda, DynamoDB, API Gateway, Cognito, CloudFront, and IAM.

## Admin Access

Admin access is controlled via Cognito user groups. Add a user to the `admin` group in the Cognito User Pool console to grant admin privileges. The admin panel is accessible via the footer link.

## License

MIT
