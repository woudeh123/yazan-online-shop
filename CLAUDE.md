# Yazan Shop AI Instructions

## Stack

* Angular frontend
* Python Lambda backend
* AWS SAM
* DynamoDB
* Cognito
* Step Functions
* CloudFront + S3

## Rules

* Prefer serverless patterns
* Avoid duplicated business logic
* Keep Lambdas focused
* Prefer reusable services/utilities
* Use typed DTOs when possible
* Keep DynamoDB access centralized
* Avoid tight coupling between workflows

## Documentation

Always reference /docs before making architectural decisions.
Always adjust /docs after everything you add
Always make it simple and human understandable, Keep everything minimal, and No overengineering
Always make like even junior can understand it

## Expectations

* Explain architectural impacts before major changes
* Warn about scalability risks
* Suggest cost optimizations
* Preserve existing AWS patterns

## Git Workflow

After every development step: double-check the current branch, then `git add -A`.
Commit as `AB#<feature-number> <one-line summary>` — branch `feature/10-ticket-system` → `AB#10`.
Then `git push origin <current-branch>`.
