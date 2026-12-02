#!/usr/bin/env python3
"""Locate current Android controls and optionally tap one verified target."""
import argparse
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

from phone import android


def bounds(value):
    match = re.fullmatch(r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]", value)
    if not match:
        return None
    left, top, right, bottom = map(int, match.groups())
    if min(left, top) < 0 or right <= left or bottom <= top:
        return None
    return [left, top, right, bottom]


def center(box):
    return [(box[0] + box[2]) // 2, (box[1] + box[3]) // 2]


def contains(box, point):
    return box[0] <= point[0] < box[2] and box[1] <= point[1] < box[3]


def controls(xml):
    result = []
    nodes = []
    candidates = []

    def visit(node, path=(), touch_parent=None, private=False, parent_selected=False):
        attrs = node.attrib
        if attrs.get("visible-to-user") == "false":
            return
        private = private or attrs.get("password") == "true"
        box = bounds(attrs.get("bounds", ""))
        # A disabled container can still dispatch touches to enabled children.
        enabled = attrs.get("enabled") == "true"
        clickable = attrs.get("clickable") == "true"
        long_clickable = attrs.get("long-clickable") == "true"
        checked = attrs.get("checked") == "true"
        selected = attrs.get("selected") == "true"
        # A tab may put its label on a child and its state on the container.
        # An independently actionable child owns its own selection state.
        owns_action = clickable or long_clickable or attrs.get("checkable") == "true"
        selection_active = selected or checked or (parent_selected and not owns_action)
        info = {"path": path, "bounds": box, "enabled": enabled,
                "clickable": clickable, "long_clickable": long_clickable,
                "id": attrs.get("resource-id", ""),
                "package": attrs.get("package", "")}
        nodes.append(info)
        # Keep the closest touch-consuming ancestor even if disabled/invalid:
        # skipping it would incorrectly redirect the touch to an outer control.
        target = info if clickable or long_clickable else touch_parent
        label = attrs.get("text") or attrs.get("content-desc") or attrs.get("resource-id")
        if box and label and not private:
            row = {
                "text": label, "description": attrs.get("content-desc", ""),
                "id": attrs.get("resource-id", ""), "package": attrs.get("package", ""),
                "bounds": box, "center": center(box), "enabled": enabled,
                "clickable": clickable, "long_clickable": long_clickable, "tap_center": None,
                "checked": checked, "selected": selected, "selection_active": selection_active,
            }
            result.append(row)
            candidates.append((row, target))
        for index, child in enumerate(node):
            same_package = child.get("package") == attrs.get("package")
            visit(child, path + (index,), target, private, selection_active and same_package)

    try:
        visit(ET.fromstring(xml))
    except ET.ParseError as error:
        raise RuntimeError(f"Failed to parse UI XML: {error}") from error

    # Check against clickable and long-clickable nodes, including unlabeled, disabled and
    # password nodes. Their text is never exposed by the blocker check.
    for row, target in candidates:
        if not row["enabled"]:
            row["tap_error"] = "Selected node is disabled"
            continue
        if target is None or not target["enabled"] or target["bounds"] is None:
            row["tap_error"] = "Tap target is missing, disabled, or has invalid bounds"
            continue
        if not target["clickable"]:
            row["tap_error"] = "Nearest touch target is long-clickable only; refusing to skip it for an outer control"
            continue
        point = center(target["bounds"])
        for other in nodes:
            if not (other["clickable"] or other["long_clickable"]):
                continue
            # The target and its ancestors are on the same event path;
            # siblings and touch-consuming descendants can intercept the landing point.
            if target["path"][:len(other["path"])] == other["path"]:
                continue
            if other["bounds"] is None or contains(other["bounds"], point):
                row["tap_error"] = "Tap point may be intercepted by another clickable or long-clickable control; refusing to guess"
                break
        else:
            row["tap_center"] = point
            row["tap_target"] = target
    return result


@lru_cache(maxsize=1)
def fast_window_dex():
    source = Path(__file__).with_name("FastWindow.smali")
    if not Path("/system/framework/uiautomator.jar").is_file():
        return None
    key = hashlib.sha256(source.read_bytes()).hexdigest()[:20]
    cache = Path.home() / ".cache/android-chroot"
    dex = cache / f"FastWindow-{key}.dex"
    if dex.is_file():
        return dex
    assembler = shutil.which("smali")
    if not assembler:
        return None
    cache.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=cache) as directory:
        built = Path(directory) / "window.dex"
        subprocess.run([assembler, "assemble", str(source), "-o", str(built)],
                       check=True, capture_output=True, timeout=30)
        built.chmod(0o444)
        os.replace(built, dex)
    return dex


def dump_controls():
    with tempfile.TemporaryDirectory(prefix="android-ui-", dir="/data/local/tmp") as directory:
        output = Path(directory) / "window.xml"
        try:
            dex = fast_window_dex()
            if dex:
                classpath = f"{dex}:/system/framework/android.test.runner.jar:/system/framework/uiautomator.jar"
                android("env", f"CLASSPATH={classpath}", "app_process", "/system/bin",
                        "FastWindow", str(output), timeout=4)
                if output.is_file():
                    return controls(output.read_bytes())
        except (OSError, RuntimeError, subprocess.SubprocessError):
            pass  # Older ROMs can have different internal uiautomator classes.
        output.unlink(missing_ok=True)
        message = android("uiautomator", "dump", str(output), timeout=30)
        if not output.is_file():
            raise RuntimeError("uiautomator did not create the UI dump; check permissions and /data/local/tmp mapping: " + message.strip()[-500:])
        return controls(output.read_bytes())


def matching(rows, text="", resource_id="", exact=False, package=""):
    def match(value, query):
        return not query or (value == query if exact else query.casefold() in value.casefold())
    return [r for r in rows if (not package or r["package"] == package)
            and match(r["text"], text) and match(r["id"], resource_id)]


def selection_verified(matches):
    return len(matches) == 1 and matches[0]["selection_active"]


def wait_for(text, resource_id, exact, seconds, package="", *, selected_only=False):
    deadline = time.monotonic() + seconds
    while True:
        rows = dump_controls()
        selected = matching(rows, text, resource_id, exact, package)
        if selected_only and not selection_verified(selected):
            selected = []
        if selected or time.monotonic() >= deadline:
            return rows, selected
        time.sleep(min(0.1, max(0, deadline - time.monotonic())))


def unique_target(rows):
    if len(rows) != 1:
        raise RuntimeError(f"Matched {len(rows)} controls; narrow down to a single target using text and ID.")
    target = rows[0]
    if not target["enabled"] or target["tap_center"] is None:
        raise RuntimeError(target.get("tap_error", "Target is disabled or has no clickable control or ancestor."))
    return target


def tap(args, selected, package="", *, select=False):
    if select and selection_verified(selected):
        return {"tap_sent": False, "target": selected[0], "verified": True}
    target = unique_target(selected)
    # Re-read immediately before the only tap. Never retry a sent tap.
    fresh = dump_controls()
    matches = matching(fresh, args.text, args.id, args.exact, package)
    if select and selection_verified(matches):
        return {"tap_sent": False, "target": matches[0], "verified": True}
    current = unique_target(matches)
    if current != target:
        raise RuntimeError("Target changed before tap; no tap sent. Re-inspect the screen.")
    if package and current["tap_target"]["package"] != package:
        raise RuntimeError("The touch target belongs to a different package.")
    expected_before = matching(fresh, args.expect_text, args.expect_id, args.exact, package) if (args.expect_text or args.expect_id) else []
    if expected_before:
        raise RuntimeError("Expected result already exists before tap; choose a different expectation.")
    try:
        android("input", "tap", *current["tap_center"])
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as error:
        raise RuntimeError(f"Tap command failed or timed out and may have executed; inspect the screen before retrying: {error}") from error
    try:
        if select:
            after, expected = wait_for(args.text, args.id, args.exact, args.wait, package, selected_only=True)
            verified = bool(expected)
        elif args.expect_text or args.expect_id:
            after, expected = wait_for(args.expect_text, args.expect_id, args.exact, args.wait, package)
            verified = bool(expected)
        else:
            after, expected = dump_controls(), []
            verified = False
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as error:
        return {"tap_sent": True, "target": current, "verified": False,
                "error": str(error), "note": "Tap sent, but post-tap UI read failed; inspect the screen before retrying."}
    return {"tap_sent": True, "target": current, "ui_changed": after != fresh,
            "verified": verified, "expected_matches": len(expected),
            "note": "Expected UI condition met." if verified else "Tap sent, but result is unverified; inspect the screen before retrying."}


def main():
    parser = argparse.ArgumentParser(description="Inspect UI controls and optionally tap one unique target with post-tap verification.")
    parser.add_argument("--text", default="", help="Match by label text")
    parser.add_argument("--id", default="", help="Match by resource-id")
    parser.add_argument("--package", default="", help="Restrict both the target and the result to this package")
    parser.add_argument("--exact", action="store_true", help="Require exact match for text and ID")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--wait", type=float, default=0, help="Seconds to wait for a match (0-60); each UI dump also has a 30s timeout")
    parser.add_argument("--click", action="store_true", help="Re-locate and tap the unique target once")
    parser.add_argument("--expect-text", default="", help="Label text expected to appear after tapping")
    parser.add_argument("--expect-id", default="", help="Resource ID expected to appear after tapping")
    args = parser.parse_args()
    if not 0 <= args.wait <= 60:
        parser.error("--wait must be between 0 and 60")
    if args.click and not (args.text or args.id):
        parser.error("--click requires --text or --id")
    if (args.expect_text or args.expect_id) and not args.click:
        parser.error("--expect-text and --expect-id require --click")
    try:
        _, rows = wait_for(args.text, args.id, args.exact, args.wait, args.package)
        if args.click:
            result = tap(args, rows, args.package)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0 if result["verified"] else 3
        if args.json:
            print(json.dumps(rows, ensure_ascii=False))
        else:
            for row in rows:
                state = " [disabled]" if not row["enabled"] else ""
                print(f'{json.dumps(row["text"], ensure_ascii=False)}\t{tuple(row["center"])}{state}')
        if not rows:
            print("No matching controls.", file=sys.stderr)
            return 1
        return 0
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as error:
        print(f"UI operation failed: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
