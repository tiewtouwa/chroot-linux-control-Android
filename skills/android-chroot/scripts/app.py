#!/usr/bin/env python3
"""Resolve app entry points on this device and run package-scoped UI flows."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import time

from phone import PACKAGE, android, foreground
from ui_controls import tap, wait_for

PROFILES = Path(__file__).resolve().parents[1] / "apps"
MAIN = "android.intent.action.MAIN"
LAUNCHER = "android.intent.category.LAUNCHER"


def current_components(package, user):
    return [row["component"] for row in foreground()
            if row["user"] == user and row["component"].startswith(package + "/")]


def canonical(component):
    package, name = component.split("/", 1)
    return package + "/" + (package + name if name.startswith(".") else name)


def launch(package, user, flow):
    action = flow.get("intent", MAIN)
    intent = ["-a", action]
    if action == MAIN:
        intent += ["-c", LAUNCHER]
    if "uri" in flow:
        intent += ["-d", flow["uri"]]
    components = android("cmd", "package", "resolve-activity", "--brief", "--user",
                         user, *intent, "-p", package).splitlines()
    matches = [line.strip() for line in components if line.strip().startswith(package + "/")]
    if len(matches) != 1:
        raise RuntimeError(f"No {action} entry point for {package} under the current user")
    component = matches[0]
    flags = ["-f", "0x10200000"] if action == MAIN else []
    result = android("am", "start", "-W", "--user", user, *intent, "-n", component, *flags)
    if "Error:" in result or "Exception" in result:
        raise RuntimeError(f"Failed to launch {package}")
    deadline = time.monotonic() + 3
    while True:
        resumed = current_components(package, user)
        if resumed and (not flow.get("verify_activity") or
                        any(canonical(c) == canonical(component) for c in resumed)):
            return
        if time.monotonic() >= deadline:
            raise RuntimeError(f"Could not confirm the target activity for {package} in the foreground")
        time.sleep(0.1)


def run(args, flow):
    package = args.package
    user = int(android("am", "get-current-user").strip())
    if args.action in ("open", "click", "select"):
        native = args.action == "open"
    else:
        native = "intent" in flow
        for field in ("text", "id", "expect_text", "expect_id"):
            setattr(args, field, flow.get(field, ""))
    if native:
        launch(package, user, flow)
        if args.expect_id or args.expect_text:
            _, expected = wait_for(args.expect_text, args.expect_id, True, args.wait, package)
            if not expected:
                raise RuntimeError("App opened but the target control was not found")
    else:
        if not current_components(package, user):
            launch(package, user, {})
        _, selected = wait_for(args.text, args.id, True, args.wait, package)
        result = tap(args, selected, package, select=args.action == "select")
        if not result["verified"]:
            print(result.get("error") or result["note"], file=sys.stderr)
            return 3
        if args.action == "select" and not result["tap_sent"]:
            print(f"{package} select OK (already selected)")
            return 0
    print(f"{package} {args.action} OK")
    return 0


def main():
    cli = argparse.ArgumentParser(description="Open an app by package, run a flow, or tap an exact match on the current screen.")
    cli.add_argument("package")
    cli.add_argument("action", nargs="?", default="open", help="open, list, click, select, or the name of an app flow")
    cli.add_argument("--text", default="")
    cli.add_argument("--id", default="")
    cli.add_argument("--expect-text", default="")
    cli.add_argument("--expect-id", default="")
    cli.add_argument("--wait", type=float, default=2, help="Seconds to wait for a control (0-60)")
    args = cli.parse_args()
    args.exact = True
    if not PACKAGE.fullmatch(args.package) or not 0 <= args.wait <= 60:
        cli.error("Check the package name and the --wait range")
    if args.action in ("click", "select") and not (args.text or args.id):
        cli.error(f"{args.action} requires --text or --id")
    if args.action not in ("click", "select") and (args.text or args.id):
        cli.error("Target arguments require click or select")
    if args.action != "click" and (args.expect_text or args.expect_id):
        cli.error("Explicit result selectors require click")
    try:
        path = PROFILES / (args.package + ".json")
        flows = json.loads(path.read_text()) if path.is_file() else {}
        if args.action == "list":
            print(" ".join(("open", "click", "select", *sorted(flows))))
            return 0
        if args.action not in ("open", "click", "select") and args.action not in flows:
            cli.error(f"Unknown flow. Run ./app {args.package} list for available flows")
        return run(args, flows.get(args.action, {}))
    except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired) as error:
        print(str(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
