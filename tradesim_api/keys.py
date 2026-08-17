"""CLI helper to manage TradeSim API keys.

Usage:
    python -m tradesim_api.keys create [--tier free|pro|enterprise] [--name LABEL]
    python -m tradesim_api.keys list
    python -m tradesim_api.keys revoke <key_id>
"""
from __future__ import annotations

import argparse
import secrets
import sys
from datetime import datetime, timezone

from .store import SQLiteStore


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def cmd_create(args: argparse.Namespace) -> None:
    store = SQLiteStore()
    raw = "ts_" + secrets.token_urlsafe(24)
    key_id = store.create_key(
        raw_key=raw,
        tier=args.tier,
        name=args.name,
    )
    print(f"Created API key (id={key_id}, tier={args.tier})")
    print(f"  Key: {raw}")
    print("  Store this now — the raw value is shown only once.")


def cmd_list(args: argparse.Namespace) -> None:
    store = SQLiteStore()
    keys = store.list_keys()
    if not keys:
        print("No API keys.")
        return
    print(f"{'ID':<6} {'NAME':<20} {'TIER':<10} {'CREATED':<22} {'LAST_USED':<22}")
    for k in keys:
        print(
            f"{k['id']:<6} {(k['name'] or '')[:20]:<20} "
            f"{k['tier']:<10} {(k['created_at'] or '')[:22]:<22} "
            f"{(k['last_used_at'] or '')[:22]:<22}"
        )


def cmd_revoke(args: argparse.Namespace) -> None:
    store = SQLiteStore()
    ok = store.revoke_key(args.key_id)
    print("Revoked." if ok else f"No active key with id={args.key_id}.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="tradesim_api.keys")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_create = sub.add_parser("create", help="Create a new API key")
    p_create.add_argument("--tier", choices=("free", "pro", "enterprise"),
                          default="free")
    p_create.add_argument("--name", default=None)
    p_create.set_defaults(func=cmd_create)

    p_list = sub.add_parser("list", help="List all API keys")
    p_list.set_defaults(func=cmd_list)

    p_revoke = sub.add_parser("revoke", help="Revoke a key by id")
    p_revoke.add_argument("key_id", type=int)
    p_revoke.set_defaults(func=cmd_revoke)

    args = parser.parse_args(argv)
    args.func(args)
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
