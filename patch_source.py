#!/usr/bin/env python3
"""3105 "patches-only" source patcher.

Usage: python3 patch_source.py <source-root> <backend-sources.json-url>

Applies, and verifies, every modification the custom build needs:

  1. only the Patches tab survives (FeatureVisibility.isVisible)
  2. tab selection falls back to Patches instead of Home
  3. the "+" menu (New Patch / Import / Import Wallpaper) is removed
  4. the threeoneosfive:// import deep link is removed
  5. document types + file sharing are stripped, so a .3105 cannot be imported
  6. the repository catalog points at the operator's backend
  7. onboarding is skipped and the upstream update prompt is disabled

Every edit asserts its marker first. A missing marker aborts the build instead of
producing a half-patched IPA.
"""

import plistlib
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else "src")
BACKEND = (
    sys.argv[2]
    if len(sys.argv) > 2
    else "https://3105-api.up.railway.app/sources.json"
)

CHECKS = []


def read(rel):
    path = ROOT / rel
    if not path.is_file():
        raise SystemExit(f"[fail] missing file: {rel}")
    return path.read_text(encoding="utf-8")


def write(rel, text):
    (ROOT / rel).write_text(text, encoding="utf-8")


def substitute(rel, old, new, label):
    text = read(rel)
    if old not in text:
        raise SystemExit(f"[fail] marker not found in {rel}: {label}")
    if text.count(old) != 1:
        raise SystemExit(f"[fail] marker not unique in {rel}: {label}")
    write(rel, text.replace(old, new, 1))
    CHECKS.append(label)


def cut_between(rel, start_marker, end_marker, label):
    text = read(rel)
    start = text.find(start_marker)
    if start < 0:
        raise SystemExit(f"[fail] start marker not found in {rel}: {label}")
    end = text.find(end_marker, start)
    if end < 0:
        raise SystemExit(f"[fail] end marker not found in {rel}: {label}")
    write(rel, text[:start] + text[end:])
    CHECKS.append(label)


TABS = "ThreeOneOSFive/helpers/AppTabNavigationState.swift"
INSTALLED = "ThreeOneOSFive/views/PatchProjectsView.swift"
APP = "ThreeOneOSFive/App.swift"
PLIST = "ThreeOneOSFive/Info.plist"
REPO = "ThreeOneOSFive/helpers/PackageRepositoryModels.swift"

# 1. one tab, always
substitute(
    TABS,
    """    func isVisible(_ section: AppSection) -> Bool {
        switch section {
        case .files:
            return developerModeEnabled
        default:
            return true
        }
    }""",
    """    func isVisible(_ section: AppSection) -> Bool {
        section == .installed
    }""",
    "tabs: only Patches is visible",
)

# 2. never fall back to a hidden section
substitute(
    TABS,
    "selectedTab = AppSection.home.rawValue",
    "selectedTab = AppSection.installed.rawValue",
    "tabs: selection falls back to Patches",
)

# 3. no "+" menu: New Patch, Import package, Import wallpaper
cut_between(
    INSTALLED,
    "                ToolbarItem(placement: .navigationBarTrailing) {",
    "                AppUtilityToolbar(",
    "patches: '+' menu removed",
)

# 4. no deep-link import
substitute(
    APP,
    """            .onOpenURL { url in
                patchDraftCoordinator.presentImport(url)
            }
""",
    "",
    "app: threeoneosfive:// import hook removed",
)

# 5. onboarding skipped (upstream walks the user into exploit setup screens)
substitute(
    APP,
    "@State private var showOnboarding = OnboardingStore.shouldShow()",
    "@State private var showOnboarding = false",
    "app: onboarding skipped",
)

# 6. no upstream update prompt (it would push users to the stock app)
substitute(
    APP,
    "        guard let offer = await AppUpdateChecker.check() else { return }",
    """        if !ProcessInfo.processInfo.arguments.contains("--allow-update-check") {
            return
        }
        guard let offer = await AppUpdateChecker.check() else { return }""",
    "app: upstream update prompt disabled",
)

# 7. repository catalog -> operator backend
substitute(
    REPO,
    '        string: "https://raw.githubusercontent.com/YangJiiii/3105-repo/main/sources.json"',
    f'        string: "{BACKEND}"',
    "repository: catalog points at the backend",
)

# 8. no document types, no file sharing, no URL scheme
with (ROOT / PLIST).open("rb") as handle:
    info = plistlib.load(handle)
for key in (
    "CFBundleDocumentTypes",
    "CFBundleURLTypes",
    "UIFileSharingEnabled",
    "LSSupportsOpeningDocumentsInPlace",
    "LSApplicationQueriesSchemes",
):
    info.pop(key, None)
with (ROOT / PLIST).open("wb") as handle:
    plistlib.dump(info, handle, sort_keys=False)
CHECKS.append("info.plist: import surfaces stripped")

print("[ok] patched {} file(s)".format(len(CHECKS)))
for item in CHECKS:
    print("     -", item)
print("[ok] repository catalog:", BACKEND)
