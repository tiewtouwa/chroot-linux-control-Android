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
        raise RuntimeError(f"{package} 在当前用户下没有可用的 {action} 入口")
    component = matches[0]
    flags = ["-f", "0x10200000"] if action == MAIN else []
    result = android("am", "start", "-W", "--user", user, *intent, "-n", component, *flags)
    if "Error:" in result or "Exception" in result:
        raise RuntimeError(f"启动 {package} 失败")
    deadline = time.monotonic() + 3
    while True:
        resumed = current_components(package, user)
        if resumed and (not flow.get("verify_activity") or
                        any(canonical(c) == canonical(component) for c in resumed)):
            return
        if time.monotonic() >= deadline:
            raise RuntimeError(f"尚未确认 {package} 的目标页面已进入前台")
        time.sleep(0.1)


def run(args, flow):
    package = args.package
    user = int(android("am", "get-current-user").strip())
    if args.action in ("open", "click"):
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
                raise RuntimeError("应用已打开，尚未找到目标页面的控件")
    else:
        if not current_components(package, user):
            launch(package, user, {})
        _, selected = wait_for(args.text, args.id, True, args.wait, package)
        result = tap(args, selected, package)
        if not result["verified"]:
            print(result.get("error") or result["note"], file=sys.stderr)
            return 3
    print(f"{package} {args.action} OK")
    return 0


def main():
    cli = argparse.ArgumentParser(description="按包名打开应用、运行流程或精确点击当前页面。")
    cli.add_argument("package")
    cli.add_argument("action", nargs="?", default="open", help="open、list、click 或应用流程名")
    cli.add_argument("--text", default="")
    cli.add_argument("--id", default="")
    cli.add_argument("--expect-text", default="")
    cli.add_argument("--expect-id", default="")
    cli.add_argument("--wait", type=float, default=2, help="等待控件的秒数（0–60）")
    args = cli.parse_args()
    args.exact = True
    if not PACKAGE.fullmatch(args.package) or not 0 <= args.wait <= 60:
        cli.error("请核对包名和 --wait 范围")
    if args.action == "click" and not (args.text or args.id):
        cli.error("click 需要 --text 或 --id")
    if args.action != "click" and any((args.text, args.id, args.expect_text, args.expect_id)):
        cli.error("控件参数用于 click")
    try:
        path = PROFILES / (args.package + ".json")
        flows = json.loads(path.read_text()) if path.is_file() else {}
        if args.action == "list":
            print(" ".join(("open", "click", *sorted(flows))))
            return 0
        if args.action not in ("open", "click") and args.action not in flows:
            cli.error(f"未知流程，可用 ./app {args.package} list 查询")
        return run(args, flows.get(args.action, {}))
    except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired) as error:
        print(str(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
