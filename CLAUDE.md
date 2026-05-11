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
always adjust /docs after everything you add

## Expectations

* Explain architectural impacts before major changes
* Warn about scalability risks
* Suggest cost optimizations
* Preserve existing AWS patterns
