# UI Inspection, Tapping, and Screenshots

## Package-based navigation

From the repository root, open an app, list its flows, or tap a known control and verify the result in one command.

```sh
./app com.android.chrome
./app com.android.chrome list
./app com.android.chrome menu
./app com.android.chrome click --id 'com.android.chrome:id/menu_button' --expect-id 'com.android.chrome:id/app_menu_list'
```

`click` matches the target and expected result exactly within the specified package. Use `--text`, `--expect-text`, or `--wait SECONDS` as needed. Store reusable flows in `apps/PACKAGE.json` under the skill directory. Prefer a public intent resolved on the current device or a stable resource ID. The [Chrome flow](../apps/com.android.chrome.json) shows a verified menu click.

For a tab or checkbox, use `./app PACKAGE select --text LABEL` or `--id ID`. For example, `./app com.android.vending select --text Games` selects the Games tab when the current screen uses that label. Read the live controls for a different language or layout. Combine text and ID if either matches multiple nodes.

`select` verifies that the same unique control exposes a selected or checked state. It also recognizes a label inside a selected container. An already active target returns success without a tap. When the app exposes no verifiable state after a tap, it returns code 3. Use `click --expect-id` or `--expect-text` for actions verified by a different control appearing.

With Debian's optional `libsmali-java` package installed, the first read assembles a helper in `~/.cache/android-chroot/`. It uses the device's UI Automator XML writer. If the assembler is unavailable or the ROM has incompatible interfaces, the skill uses the system `uiautomator dump` command.

### Reading public posts on X

When the query is known, open the results directly from the repository root. The existing `./app com.twitter.android search` flow opens the search field for interactive input.

```sh
query='from:ACCOUNT KEYWORD'
url=$(python3 -c 'import sys; from urllib.parse import urlencode; print("https://x.com/search?" + urlencode({"q": sys.argv[1]}))' "$query")
./android am start -W --user current -a android.intent.action.VIEW -p com.twitter.android -d "$url"
```

For recent posts, include `since:YYYY-MM-DD` in the query. A link with `f=live` can still open the Top tab. Check the selected tab before describing the feed as chronological. Wait for a result with the requested author and content; the search tabs can appear while posts are still loading. When scrolling, deduplicate overlapping posts and distinguish the date of a recap from the original announcement.

### Chrome account pages

After opening an authenticated URL, wait for the destination host and a page-specific heading or control. Chrome can report a successful launch while the tab still exposes only its toolbar and a progress bar, then redirect to account verification. If verification is required, leave it on the phone for the user and resume from the requested page afterward. Report the host and page state without logging full account URLs, account identifiers, or verification data.

If the Android control tree still shows only the toolbar and a local Chrome DevTools endpoint is already exposed, read only the visible tab on the expected origin and extract only the fields needed. On a dashboard, wait for the relevant table or its empty-state message before reporting that there are no entries.

For a desktop layout, open Chrome's menu on the target site and scroll inside the menu if the Desktop site row is below the fold. Its accessibility description names the available action (for example, "Turn on" or "Turn off" in English; check the live label for other languages). After reload, verify the site and the new toggle state or desktop viewport.

## Finding controls

Run from the skill directory. For app interactions, read the current screen's `uiautomator` control tree first, locate by text or ID, and re-read afterward to verify—do not take repeated screenshots for routine targeting. Take screenshots on demand only when controls are missing, custom-rendered, or visual state cannot be determined from the tree. Never reuse coordinates from another phone or stale screens.

```sh
python3 scripts/phone.py foreground
python3 scripts/ui-controls.py --json
python3 scripts/ui-controls.py --text 'Settings' --exact --json
python3 scripts/ui-controls.py --id 'com.example:id/target' --exact --wait 5 --json
```

Output includes text, ID, package, bounds, center coordinates, and the node's own enabled/clickable/long-clickable/checked flags. A disabled parent container does not recursively alter child states; `tap_center` and `tap_error` report separately whether the hit point is usable. `--text` and `--id` can be combined; matching defaults to substring and `--exact` requires an exact match. Password controls and their subtrees are omitted. Games and custom-drawn views may expose no queryable controls.

## Tapping and Verification

Syntax example below—take text and IDs from the actual live screen:

```sh
python3 scripts/ui-controls.py --text 'Settings' --id 'com.example:id/target' --exact --click --expect-text 'New Page Title' --wait 5
```

Only a single, usable target is allowed; when the text-bearing child node is not clickable, the nearest clickable or long-clickable ancestor is checked. The actual tap target must itself be enabled with valid bounds, and lookup does not cross disabled or long-click-only touch receivers; this command sends a short tap only and never converts it to a long press. Tapping is rejected if the center hit point is overlapped by another clickable or long-clickable control, or if those controls have unknown bounds; textless, disabled, and password controls also participate in occlusion checks without outputting password content. Because occlusion checks do not infer z-order from XML order, some operable screens may be conservatively rejected. The screen is re-dumped and hit-checked right before tapping; if the target's state, package, or coordinates changed, execution stops. The tap is sent once, then polled for newly appearing `--expect-text`/`--expect-id`; when both are combined, they must match the same control.

Tapping is rejected if the expected target already exists before the tap, since that cannot prove the action succeeded. Choose a specific title or ID representing the destination screen; a match proves only that UI condition—verify actual business outcomes (saving, sending, etc.) separately. XML cannot fully represent custom touch handlers, and hit-point checks do not guarantee how an app dispatches events.

Tapping without an expected condition is allowed, reporting `verified: false` with exit code `3`; follow up by re-reading the control tree or querying relevant services, taking a screenshot if needed. Errors or timeouts can occur after the tap was already sent—observe first instead of auto-retrying. Exit codes: `0` query or condition verified; `1` no match; `2` error; `3` tap sent but outcome unverified.

## Live and Saved Screenshots

```sh
python3 scripts/phone.py screenshot
python3 scripts/phone.py screenshot --output /absolute/path/outside/repo/screen.png
```

Defaults to a unique file under `~/.local/state/android-chroot/`, verifying the PNG header and dimensions; inspect the returned path with an image viewer to confirm screen content (protected screens may appear black). The script does not assume a system screenshot album path and never overwrites existing files. Screenshots may contain sensitive data from the current screen—retain or clean up afterward per user preference.

For Compose or custom-rendered screens where `uiautomator` returns only partial chrome (such as a bottom navigation bar without list items or floating action buttons), inspect a fresh screenshot to compute tap coordinates on the current screen resolution, send the tap, and immediately switch back to `ui-controls.py --json` once the flow enters a standard Android screen (such as `DocumentsUI` file pickers or system dialogs). On foldables or multi-display setups, confirm `screencap` and `input tap` target the same display before tapping by screenshot coordinates, then verify the post-tap state.

When asked to read system-saved screenshots, verify local shared-storage visibility and the actual directory first, then select by modification time and inspect; do not assume `/sdcard/Pictures/Screenshots` on every device.

`foreground` lists the user and component of currently resumed Activities; multi-window setups may return multiple entries, and the lock screen may be unrecognizable. It does not prove that app receives all touch events.
