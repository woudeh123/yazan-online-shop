"""Passwordless guest checkout — auto-provision a Cognito account.

`POST /auth/guest-session` (PUBLIC — no JWT authoriser).

The customer never sees a login/registration screen. They enter their
email at checkout; this Lambda silently provisions a real Cognito user
behind the scenes and returns a token set, so the rest of the order /
PayPal / email / ticket flow runs through the *normal* authenticated
path with zero special-casing. "Optional account creation" later just
means the customer sets a password via the standard forgot-password
flow (their account already exists).

Flow:
  1. Email already belongs to a Cognito user  -> 409 {accountExists:true}
     (we never silently hijack an existing account — the SPA tells the
     customer to log in instead).
  2. Email is new -> admin_create_user (invite mail suppressed) +
     admin_set_user_password (permanent, random) -> the account is
     immediately usable, no email-confirmation step.
  3. admin_initiate_auth (ADMIN_USER_PASSWORD_AUTH) -> return the
     Id/Access/Refresh tokens for the SPA to adopt as its session.

Security notes:
  - Public endpoint: rate-limited by the API Gateway stage throttle
    (same as every other route). Only side effect is creating a user
    with a random unknown-to-anyone password — low blast radius.
  - The generated password is never returned to the client; only the
    resulting Cognito tokens are. The customer "claims" the account
    later with forgot-password.
"""

import os
import re
import secrets
import string

import boto3
from botocore.exceptions import ClientError

from shared.rate_limit import enforce_default
from shared.response import error, parse_body, success
from shared.validation import header_safe

USER_POOL_ID = os.environ["USER_POOL_ID"]
USER_POOL_CLIENT_ID = os.environ["USER_POOL_CLIENT_ID"]

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MAX_NAME_LEN = 80

_cognito = None


def _client():
    global _cognito
    if _cognito is None:
        _cognito = boto3.client("cognito-idp")
    return _cognito


def _random_password() -> str:
    """Strong random password that satisfies the pool policy (>=8 chars,
    lower + upper + digit). Symbols are not required by the pool, so we
    skip them to avoid any escaping edge cases."""
    alphabet = string.ascii_letters + string.digits
    # 24 chars of entropy, then force-include one of each required class.
    body = "".join(secrets.choice(alphabet) for _ in range(24))
    return (
        body
        + secrets.choice(string.ascii_lowercase)
        + secrets.choice(string.ascii_uppercase)
        + secrets.choice(string.digits)
    )


def _user_exists(email: str) -> bool:
    try:
        _client().admin_get_user(UserPoolId=USER_POOL_ID, Username=email)
        return True
    except ClientError as e:
        if e.response.get("Error", {}).get("Code") == "UserNotFoundException":
            return False
        raise


def handler(event, context):
    body = parse_body(event) or {}
    email = str(body.get("email") or "").strip().lower()
    # `name` ends up as a Cognito attribute; scrub control chars so a
    # crafted name can't poison downstream emails (`name=foo\r\nBcc:...`).
    name = header_safe(body.get("name"), max_len=MAX_NAME_LEN)

    if not EMAIL_RE.match(email) or len(email) > 254:
        return error("A valid email is required", 400)

    # Rate-limit BOTH by source IP and by email — stops one IP brute-forcing
    # many addresses AND stops a distributed swarm hammering one address.
    rl = enforce_default(event, bucket="auth")
    if rl is not None:
        return rl
    rl = enforce_default(event, bucket="auth", extra=email)
    if rl is not None:
        return rl

    # 1. Existing account → do not hijack. Tell the SPA to route to login.
    if _user_exists(email):
        return success(
            {
                "accountExists": True,
                "message": "This email already has an account — please log in.",
            },
            409,
        )

    cognito = _client()
    password = _random_password()

    # 2. Provision the user. MessageAction=SUPPRESS → no Cognito invite mail
    #    (the customer experience is "no account step", so no mail).
    try:
        cognito.admin_create_user(
            UserPoolId=USER_POOL_ID,
            Username=email,
            MessageAction="SUPPRESS",
            UserAttributes=[
                {"Name": "email", "Value": email},
                {"Name": "email_verified", "Value": "true"},
                *([{"Name": "name", "Value": name}] if name else []),
            ],
        )
        # Permanent password → account is FORCE_CHANGE_PASSWORD otherwise.
        cognito.admin_set_user_password(
            UserPoolId=USER_POOL_ID,
            Username=email,
            Password=password,
            Permanent=True,
        )
    except ClientError as e:
        # A race (two checkouts, same email, same instant) can land here as
        # UsernameExistsException — treat it as "account exists".
        if e.response.get("Error", {}).get("Code") == "UsernameExistsException":
            return success({"accountExists": True}, 409)
        print(f"[guest-session] provisioning failed: {e}")
        return error("Could not start guest session", 500)

    # 3. Authenticate as the freshly-created user → token set for the SPA.
    try:
        auth = cognito.admin_initiate_auth(
            UserPoolId=USER_POOL_ID,
            ClientId=USER_POOL_CLIENT_ID,
            AuthFlow="ADMIN_USER_PASSWORD_AUTH",
            AuthParameters={"USERNAME": email, "PASSWORD": password},
        )
    except ClientError as e:
        print(f"[guest-session] auth failed: {e}")
        return error("Could not start guest session", 500)

    result = auth.get("AuthenticationResult") or {}
    return success(
        {
            "idToken": result.get("IdToken"),
            "accessToken": result.get("AccessToken"),
            "refreshToken": result.get("RefreshToken"),
            "expiresIn": result.get("ExpiresIn"),
            "email": email,
            "isNewGuest": True,
        },
        201,
    )
