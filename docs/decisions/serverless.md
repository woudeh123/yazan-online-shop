# Why Serverless (SAM + Lambda)

## Decision

The entire backend is AWS Lambda, packaged via SAM, with no containers and no always-on compute.

## Benefits

- **No idle cost**. Shop traffic is bursty (peak around marketing campaigns, near-zero overnight). Pay only for invocations.
- **No infra ops**. No EC2 patching, no ECS task drift, no autoscaling tuning.
- **Single artefact = single template**. `sam deploy` updates Lambda, IAM, API GW, DynamoDB, Step Functions atomically.
- **Tight blast radius per function**. A bug in `refund_order.py` cannot crash `list_products`.
- **Built-in observability**. CloudWatch Logs per function out of the box.
- **OIDC-driven CI/CD**. No long-lived AWS keys in GitHub.

## Tradeoffs

- **Cold starts**. arm64 Python 3.13 cold start is ~300–500 ms; checkout endpoints can blip on the first invocation after a quiet period. Acceptable today — no warm-up wired.
- **No persistent connections**. Every Lambda reopens DynamoDB / SES clients (mitigated by module-level singletons in `shared.dynamodb` / `shared.mail`).
- **15-min execution cap**. Not a concern — slowest Lambda is `update_order_status` (PDF build), well under 30 s.
- **Bound to AWS**. Lift-and-shift to another cloud would mean rewriting the whole template + Lambda packaging.

## Operational implications

- Logs and metrics live in CloudWatch per function. There's no central log aggregation — adding Sentry / Datadog is a future cost decision.
- Function packaging picks up the shared layer. The layer's `python/` folder is built into the Lambda runtime path automatically.
- arm64 means the layer must be built on arm64-compatible deps (works fine in CI on ubuntu-latest with pure-python deps; non-pure packages need `pip install --platform`).

## Limitations / when to revisit

- If traffic ever becomes **constant and high** (>1 invoke/sec/function 24/7), provisioned concurrency or moving to a container with reserved capacity becomes cheaper.
- If we add long-running operations (ML inference, video transcoding), containers or Step Functions Standard with longer waits are the answer — not bigger Lambdas.
