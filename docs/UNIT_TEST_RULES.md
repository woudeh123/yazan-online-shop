# Unit Test Rules

Hard rules. Break one and the test does not belong in this suite — move it to a future integration tier or delete it.

## Hard constraints

1. **No network calls.** Any test that opens a real socket is wrong. Use mocks (`unittest.mock.patch`, `HttpTestingController`, `moto`).
2. **No real AWS.** No real DynamoDB, no real S3, no real SES, no real Step Functions, no real Cognito. `moto`'s `@mock_aws` is the only AWS code that runs.
3. **No real database.** Not even a local DynamoDB. `moto` is the line.
4. **No external APIs.** PayPal `requests` calls must be patched. SES sends must be patched. Cognito SDK calls (frontend) must be replaced with spies.
5. **No filesystem writes** except temporary, per-test files cleaned up automatically by pytest.
6. **No `time.sleep`, no real timers.** If something depends on time, inject a clock or freeze it (`freezegun`).
7. **One function or one method per test.** A test name should fit the pattern `test_<unit>_<scenario>_<expected>`.
8. **Deterministic.** No random data without a seed. No `datetime.now()` assertions without freezing.
9. **Fast.** Target ≤ 5 seconds per test file. The entire backend unit suite finishes in under 10 seconds.
10. **Offline.** `pytest backend/tests/unit/ -q` and `ng test --watch=false` must pass with the network cable unplugged.

## Style

- One assertion concept per test. Multiple `assert` lines for the same scenario are fine; separate scenarios go in separate tests.
- Tests must be readable top-to-bottom: arrange, act, assert. No shared mutable state between tests.
- Fixtures live in [backend/tests/conftest.py](../backend/tests/conftest.py) (backend) and `*.spec.ts` test setup (frontend). Don't import test helpers from production code.
- Test names spell out the scenario in English: `test_create_order_rejects_unauthorized_user` beats `test_401`.

## What does NOT belong in this suite

- Anything that asserts "the Step Function reaches state X" end-to-end.
- Anything that runs the SAM CLI.
- Anything that boots Angular's full router or animations.
- Anything that talks to a browser (E2E — Cypress/Playwright). Use Jasmine + `HttpTestingController` only.
- Snapshot tests of HTML output. We are not testing rendering at the unit level.

## What to do when a unit test gets hard to write

A unit test that needs five layers of mocks is telling you the production code has a seam in the wrong place. Two acceptable responses:

1. Refactor the production code so the pure logic is callable without all the I/O. Add the test on the extracted function.
2. Drop the test. Note in the PR description that the case is intentionally untested at the unit level — it belongs in a future integration test.

Do **not** keep piling on mocks. A test with more setup than assertion is worse than no test.
