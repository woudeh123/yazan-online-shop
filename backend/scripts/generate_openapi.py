"""Generate an OpenAPI 3.1 spec from the SAM template + handler sources.

Reads:
  - backend/template.yaml               (route + auth discovery)
  - backend/src/lambdas/**/<handler>.py (docstring → fallback description,
                                         `is_admin` / `get_user_id` → auth)
  - docs-portal/openapi-base.yaml        (info, servers, components,
                                         securitySchemes)
  - backend/scripts/operation_metadata.py
                                        (per-operation request/response shape)

Writes:
  - docs-portal/dist/openapi.yaml
  - docs-portal/dist/openapi.json

CI gates on the validator at the bottom (`openapi_spec_validator`). Local run:

    cd backend
    python scripts/generate_openapi.py

Exit code is non-zero if:
  - the template can't be parsed,
  - a discovered route has no matching entry in `operation_metadata.OPERATIONS`
    (gentle warning, not fatal — the spec still emits a stub),
  - or `openapi-spec-validator` rejects the produced spec.

The generator is intentionally pure-Python with only PyYAML as a hard dep so
it can run in any CI sandbox without `sam` / AWS credentials.
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:  # pragma: no cover
    print("ERROR: PyYAML is required. `pip install pyyaml`.", file=sys.stderr)
    sys.exit(2)

# --------------------------------------------------------------------------- #
# Paths
# --------------------------------------------------------------------------- #
ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT / "backend"
SAM_TEMPLATE = BACKEND_DIR / "template.yaml"
HANDLERS_ROOT = BACKEND_DIR / "src" / "lambdas"
BASE_SPEC = ROOT / "docs-portal" / "openapi-base.yaml"
DIST_DIR = ROOT / "docs-portal" / "dist"
DIST_YAML = DIST_DIR / "openapi.yaml"
DIST_JSON = DIST_DIR / "openapi.json"

sys.path.insert(0, str(BACKEND_DIR / "scripts"))
from operation_metadata import OPERATIONS  # noqa: E402

# --------------------------------------------------------------------------- #
# Folder → tag map. Matches `CodeUri: src/lambdas/<group>/` in template.yaml.
# --------------------------------------------------------------------------- #
GROUP_TAGS: dict[str, str] = {
    "products": "Products",
    "orders": "Orders",
    "paypal": "Payments",
    "coupons": "Coupons",
    "reviews": "Reviews",
    "wishlist": "Wishlist",
    "newsletter": "Newsletter",
    "gdpr": "Account",
    "public": "Public",
    "admin": "Admin",
    # `workflow/*` Lambdas have no HTTP events — they are Step Functions
    # workers — so they never reach `iter_routes`.
}

# Admin routes default to the Admin tag regardless of code folder.
ADMIN_PATH_RE = re.compile(r"^/admin(/|$)")


# --------------------------------------------------------------------------- #
# CloudFormation YAML loader: tolerate `!Sub`, `!Ref`, etc.
# --------------------------------------------------------------------------- #
def _cfn_constructor(loader, tag_suffix, node):
    # We never evaluate intrinsics; we just need to walk the tree.
    if isinstance(node, yaml.ScalarNode):
        return {tag_suffix: loader.construct_scalar(node)}
    if isinstance(node, yaml.SequenceNode):
        return {tag_suffix: loader.construct_sequence(node)}
    return {tag_suffix: loader.construct_mapping(node)}


yaml.SafeLoader.add_multi_constructor("!", _cfn_constructor)


# --------------------------------------------------------------------------- #
# Route discovery
# --------------------------------------------------------------------------- #
def load_template() -> dict:
    with SAM_TEMPLATE.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def iter_routes(template: dict):
    """Yield (method, path, fn_logical_id, fn_props, event_props) for every
    `AWS::Serverless::Function` event whose `Type == HttpApi`.
    """
    for logical_id, resource in (template.get("Resources") or {}).items():
        if resource.get("Type") != "AWS::Serverless::Function":
            continue
        props = resource.get("Properties") or {}
        events = props.get("Events") or {}
        for _event_name, event in events.items():
            if (event or {}).get("Type") != "HttpApi":
                continue
            ev_props = (event or {}).get("Properties") or {}
            path = ev_props.get("Path")
            method = (ev_props.get("Method") or "").upper()
            if not path or not method:
                continue
            yield method, path, logical_id, props, ev_props


# --------------------------------------------------------------------------- #
# Handler inspection
# --------------------------------------------------------------------------- #
def handler_path(fn_props: dict) -> Path | None:
    """Resolve `CodeUri` + `Handler` to an absolute Python file path."""
    code_uri = fn_props.get("CodeUri") or ""
    handler = fn_props.get("Handler") or ""
    if not code_uri or not handler:
        return None
    module = handler.rsplit(".", 1)[0]
    candidate = BACKEND_DIR / code_uri / f"{module}.py"
    return candidate if candidate.is_file() else None


def inspect_handler(file_path: Path) -> dict:
    """Pull the module docstring + a few heuristics from the handler source.

    Returns:
        {
          "docstring":   first line of the module docstring (one-line summary)
          "description": full module docstring
          "uses_is_admin": bool   ← `is_admin(event)` check present
          "uses_get_user_id": bool ← any `get_user_id(event)` call
        }
    """
    try:
        tree = ast.parse(file_path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError) as e:
        print(f"  warn: could not parse {file_path}: {e}", file=sys.stderr)
        return {}

    doc = ast.get_docstring(tree) or ""
    docstring = doc.strip().split("\n", 1)[0] if doc else ""

    source = file_path.read_text(encoding="utf-8")
    return {
        "docstring": docstring,
        "description": doc,
        "uses_is_admin": "is_admin(event)" in source,
        "uses_get_user_id": "get_user_id(event)" in source,
    }


def tag_for(fn_props: dict, path: str) -> str:
    if ADMIN_PATH_RE.match(path):
        return "Admin"
    code_uri = (fn_props.get("CodeUri") or "").rstrip("/")
    group = code_uri.split("/")[-1] if code_uri else ""
    return GROUP_TAGS.get(group, "Misc")


def auth_is_public(ev_props: dict) -> bool:
    """True if the route has `Auth.Authorizer: NONE` in template.yaml."""
    auth = (ev_props.get("Auth") or {})
    return (auth.get("Authorizer") or "").upper() == "NONE"


def operation_id(method: str, path: str) -> str:
    """Stable, URL-safe operationId derived from method + path."""
    safe = re.sub(r"[{}/]+", "_", path).strip("_")
    safe = re.sub(r"[^A-Za-z0-9_]", "", safe) or "root"
    return f"{method.lower()}_{safe}"


# --------------------------------------------------------------------------- #
# Spec assembly
# --------------------------------------------------------------------------- #
def merge_operation(
    method: str,
    path: str,
    fn_props: dict,
    ev_props: dict,
    inspect: dict,
) -> dict:
    metadata: dict[str, Any] = dict(OPERATIONS.get((method, path), {}))

    auto_tag = tag_for(fn_props, path)
    metadata.setdefault("tags", [auto_tag])

    summary = metadata.get("summary") or inspect.get("docstring") or f"{method} {path}"
    metadata["summary"] = summary

    if "description" not in metadata and inspect.get("description"):
        metadata["description"] = inspect["description"]

    metadata["operationId"] = operation_id(method, path)

    # Security override:
    #   - public routes → []
    #   - everything else → bearerAuth (inherited from top-level `security`)
    if "security" not in metadata:
        if auth_is_public(ev_props):
            metadata["security"] = []

    # Ensure a sensible default response set when none is hand-curated.
    if "responses" not in metadata:
        responses: dict[str, Any] = {
            "200": {"description": "Success."},
        }
        if not auth_is_public(ev_props):
            responses["401"] = {"$ref": "#/components/responses/Unauthorized"}
            if inspect.get("uses_is_admin"):
                responses["403"] = {"$ref": "#/components/responses/Forbidden"}
        responses["500"] = {"$ref": "#/components/responses/ServerError"}
        metadata["responses"] = responses

    # Helpful x-amazon-style annotations for AI / future-engineer consumers.
    metadata["x-yazan"] = {
        "lambdaPhysicalNamePattern": _physical_name(fn_props),
        "handler": fn_props.get("Handler"),
        "codeUri": fn_props.get("CodeUri"),
        "memorySize": fn_props.get("MemorySize"),
        "timeout": fn_props.get("Timeout"),
        "writesToTables": _writes_to_tables(fn_props),
        "publicRoute": auth_is_public(ev_props),
    }

    return metadata


def _physical_name(fn_props: dict) -> str | None:
    fn_name = fn_props.get("FunctionName")
    if isinstance(fn_name, dict):
        return fn_name.get("Fn::Sub")
    return fn_name


def _writes_to_tables(fn_props: dict) -> list[str]:
    """Best-effort scan of `Policies:` for SAM-managed table policies."""
    out: list[str] = []
    for policy in fn_props.get("Policies") or []:
        if not isinstance(policy, dict):
            continue
        for key, value in policy.items():
            if key in ("DynamoDBCrudPolicy", "DynamoDBReadPolicy") and isinstance(value, dict):
                table = value.get("TableName")
                if isinstance(table, dict):
                    ref = table.get("Ref") or table.get("Fn::Sub")
                    if ref:
                        out.append(str(ref))
                elif isinstance(table, str):
                    out.append(table)
    return out


def build_spec(template: dict) -> dict:
    spec = yaml.safe_load(BASE_SPEC.read_text(encoding="utf-8"))
    paths: dict[str, dict] = defaultdict(dict)

    missing_metadata: list[str] = []
    discovered = 0

    for method, path, _logical_id, fn_props, ev_props in iter_routes(template):
        discovered += 1
        inspect = {}
        hp = handler_path(fn_props)
        if hp:
            inspect = inspect_handler(hp)

        operation = merge_operation(method, path, fn_props, ev_props, inspect)
        paths[path][method.lower()] = operation

        if (method, path) not in OPERATIONS:
            missing_metadata.append(f"{method} {path}")

    spec["paths"] = dict(sorted(paths.items()))

    if missing_metadata:
        print(
            "\nwarn: the following routes have no entry in "
            "`backend/scripts/operation_metadata.py` and use stub schemas:",
            file=sys.stderr,
        )
        for item in missing_metadata:
            print(f"  - {item}", file=sys.stderr)

    print(f"\nDiscovered {discovered} routes, {len(OPERATIONS)} hand-curated metadata entries.")
    return spec


# --------------------------------------------------------------------------- #
# Validation
# --------------------------------------------------------------------------- #
def validate(spec: dict) -> None:
    try:
        from openapi_spec_validator import validate as _validate
    except ImportError:
        print(
            "\nnote: `openapi-spec-validator` not installed — skipping validation. "
            "Install it for CI: `pip install openapi-spec-validator`.",
            file=sys.stderr,
        )
        return
    _validate(spec)
    print("OpenAPI spec validates against 3.1.0.")


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--out-dir",
        default=str(DIST_DIR),
        help="Where to write openapi.yaml + openapi.json (default: docs-portal/dist).",
    )
    parser.add_argument(
        "--no-validate",
        action="store_true",
        help="Skip the openapi-spec-validator check.",
    )
    args = parser.parse_args(argv)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    template = load_template()
    spec = build_spec(template)

    yaml_path = out_dir / "openapi.yaml"
    json_path = out_dir / "openapi.json"

    yaml_path.write_text(
        yaml.safe_dump(spec, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )
    json_path.write_text(
        json.dumps(spec, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"Wrote {yaml_path}")
    print(f"Wrote {json_path}")

    if not args.no_validate:
        try:
            validate(spec)
        except Exception as e:
            print(f"\nERROR: OpenAPI validation failed: {e}", file=sys.stderr)
            return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
