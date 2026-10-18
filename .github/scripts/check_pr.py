#!/usr/bin/env python3
"""Enforce the marketplace's PR policy against a git diff.

Rules (each failure is printed, and the script exits 1 if any fired):
  1. A PR touches at most one plugins/<name>/ folder. The one exception is an
     admin PR that adds new plugins: every touched folder is new on the base
     branch and marketplace.json lists it.
  2. Every touched plugin that already exists on the base branch changes the
     `version` in its .claude-plugin/plugin.json. Without a bump, users with
     the plugin installed never receive the change, because Claude Code
     compares versions to decide whether to refresh its cache.

Prints the touched plugin names, one per line, to the file named by
--changed-out so the workflow can run `claude plugin validate` on each.

Stdlib only, so the workflow needs no install step to run it.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys

MARKETPLACE_JSON = ".claude-plugin/marketplace.json"


def git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout


def show(ref: str, path: str) -> str | None:
    result = subprocess.run(["git", "show", f"{ref}:{path}"], capture_output=True, text=True)
    return result.stdout if result.returncode == 0 else None


def plugin_version(ref: str, plugin: str) -> tuple[bool, str | None]:
    """Return (exists, version) for plugins/<plugin>/.claude-plugin/plugin.json at ref."""
    raw = show(ref, f"plugins/{plugin}/.claude-plugin/plugin.json")
    if raw is None:
        return False, None
    try:
        return True, json.loads(raw).get("version")
    except json.JSONDecodeError:
        # Reported by `claude plugin validate`; here it only means "no usable version".
        return True, None


def marketplace_entries(ref: str) -> set[str]:
    raw = show(ref, MARKETPLACE_JSON)
    if raw is None:
        return set()
    try:
        return {p["name"] for p in json.loads(raw).get("plugins", []) if "name" in p}
    except (json.JSONDecodeError, TypeError, KeyError):
        return set()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", required=True, help="base commit (merge base side)")
    parser.add_argument("--head", required=True, help="PR head commit")
    parser.add_argument("--author-is-admin", action="store_true")
    parser.add_argument("--changed-out", required=True)
    args = parser.parse_args()

    merge_base = git("merge-base", args.base, args.head).strip()
    changed = [line for line in git("diff", "--name-only", merge_base, args.head).splitlines() if line]

    touched = sorted({p.split("/")[1] for p in changed if p.startswith("plugins/") and p.count("/") >= 2})
    errors: list[str] = []

    if len(touched) > 1:
        base_entries = marketplace_entries(merge_base)
        head_entries = marketplace_entries(args.head)
        all_new = all(not plugin_version(merge_base, p)[0] for p in touched)
        all_listed = all(p in head_entries and p not in base_entries for p in touched)
        if not (args.author_is_admin and MARKETPLACE_JSON in changed and all_new and all_listed):
            errors.append(
                f"PR touches {len(touched)} plugin folders ({', '.join(touched)}); a PR may change only one. "
                "Only an admin PR that adds new plugins to marketplace.json may touch several."
            )

    for plugin in touched:
        base_exists, base_version = plugin_version(merge_base, plugin)
        head_exists, head_version = plugin_version(args.head, plugin)
        if not base_exists or not head_exists:
            continue  # new plugin, or a removal: nothing to bump
        if head_version is None:
            errors.append(f"plugins/{plugin}: plugin.json has no readable `version`.")
        elif head_version == base_version:
            errors.append(
                f"plugins/{plugin}: `version` is still {base_version!r}, same as the base branch. "
                "Bump it, or installed copies will never update."
            )

    with open(args.changed_out, "w") as fh:
        fh.writelines(f"{p}\n" for p in touched if plugin_version(args.head, p)[0])

    print(f"Changed files: {len(changed)}; plugin folders touched: {touched or 'none'}")
    for err in errors:
        print(f"::error::{err}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
