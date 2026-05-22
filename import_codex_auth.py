#!/usr/bin/env python3
"""Import ChatGPT/Codex auth JSON into CLIProxyAPI auths format."""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def import_auth(source: dict[str, Any], auth_dir: Path, force: bool = False) -> Path:
    record = convert_auth(source)
    auth_dir.mkdir(mode=0o700, parents=True, exist_ok=True)

    filename = credential_filename(record["email"], record.get("plan_type", ""))
    output_path = auth_dir / filename
    if output_path.exists() and not force:
        raise FileExistsError(f"target file already exists: {output_path}")

    write_json_private(output_path, record)
    return output_path


def convert_auth(source: dict[str, Any]) -> dict[str, Any]:
    access_token = clean_string(source.get("accessToken") or source.get("access_token"))
    if not access_token:
        raise ValueError("missing accessToken")

    user = source.get("user") if isinstance(source.get("user"), dict) else {}
    account = source.get("account") if isinstance(source.get("account"), dict) else {}

    email = clean_string(user.get("email") or source.get("email"))
    if not email:
        email = clean_string(jwt_payload(access_token).get("email"))
    if not email:
        raise ValueError("missing user.email")

    account_id = clean_string(account.get("id") or source.get("account_id"))
    if not account_id:
        payload = jwt_payload(access_token)
        auth_info = payload.get("https://api.openai.com/auth")
        if isinstance(auth_info, dict):
            account_id = clean_string(auth_info.get("chatgpt_account_id"))

    plan_type = clean_string(account.get("planType") or account.get("plan_type") or source.get("plan_type"))
    if not plan_type:
        payload = jwt_payload(access_token)
        auth_info = payload.get("https://api.openai.com/auth")
        if isinstance(auth_info, dict):
            plan_type = clean_string(auth_info.get("chatgpt_plan_type"))

    record: dict[str, Any] = {
        "type": "codex",
        "email": email,
        "access_token": access_token,
        "id_token": access_token,
        "expired": expiration_string(source, access_token),
        "last_refresh": now_utc_string(),
        "disabled": False,
    }

    optional_fields = {
        "account_id": account_id,
        "account_structure": clean_string(account.get("structure") or source.get("account_structure")),
        "plan_type": plan_type,
        "user_id": clean_string(user.get("id") or source.get("user_id")),
        "organization_id": clean_string(account.get("organizationID") or source.get("organization_id")),
    }
    for key, value in optional_fields.items():
        if value:
            record[key] = value

    return record


def expiration_string(source: dict[str, Any], access_token: str) -> str:
    explicit = clean_string(source.get("expires") or source.get("expired") or source.get("expiry"))
    if explicit:
        return normalize_datetime(explicit)

    exp = jwt_payload(access_token).get("exp")
    if isinstance(exp, (int, float)):
        return datetime.fromtimestamp(exp, tz=UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

    raise ValueError("missing expires and JWT exp")


def normalize_datetime(value: str) -> str:
    value = value.strip()
    if value.endswith("Z"):
        value = value[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as err:
        raise ValueError(f"invalid expires timestamp: {value}") from err
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def jwt_payload(token: str) -> dict[str, Any]:
    parts = token.split(".")
    if len(parts) != 3:
        return {}
    payload = parts[1]
    payload += "=" * (-len(payload) % 4)
    try:
        raw = base64.urlsafe_b64decode(payload.encode())
        data = json.loads(raw)
    except (ValueError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def credential_filename(email: str, plan_type: str) -> str:
    plan = normalize_plan(plan_type)
    if plan:
        return f"codex-{email}-{plan}.json"
    return f"codex-{email}.json"


def normalize_plan(plan_type: str) -> str:
    plan_type = clean_string(plan_type)
    if not plan_type:
        return ""
    parts = [part.lower() for part in re.split(r"[^A-Za-z0-9]+", plan_type) if part]
    return "-".join(parts)


def write_json_private(path: Path, data: dict[str, Any]) -> None:
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.chmod(tmp_path, 0o600)
        os.replace(tmp_path, path)
        os.chmod(path, 0o600)
    except Exception:
        try:
            tmp_path.unlink()
        except FileNotFoundError:
            pass
        raise


def read_source(path: str | None) -> dict[str, Any]:
    if path:
        raw = Path(path).read_text(encoding="utf-8")
    else:
        raw = sys.stdin.read()
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as err:
        raise ValueError(f"invalid JSON: {err}") from err
    if not isinstance(data, dict):
        raise ValueError("input JSON must be an object")
    return data


def clean_string(value: Any) -> str:
    if isinstance(value, str):
        return value.strip()
    return ""


def now_utc_string() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Convert ChatGPT/Codex auth JSON to CLIProxyAPI auths format.",
    )
    parser.add_argument(
        "input",
        nargs="?",
        help="Input JSON file. Reads stdin when omitted.",
    )
    parser.add_argument(
        "--auth-dir",
        default="auths",
        help="Directory where the converted auth JSON will be written. Default: auths",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite the target file if it already exists.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        source = read_source(args.input)
        path = import_auth(source, Path(args.auth_dir), force=args.force)
    except (OSError, ValueError, FileExistsError) as err:
        print(f"error: {err}", file=sys.stderr)
        return 1

    print(f"wrote {path}")
    print("refresh_token_present=false")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
