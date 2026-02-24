#!/usr/bin/env python3
"""
Fetch the latest Codex release from GitHub and determine the best asset for this platform.

Exit Codes:
    0 - Success: outputs TAG URL NAME FORMAT HASH DIGEST (space-separated)
    1 - Network error (failed to reach GitHub API)
    2 - No compatible asset found for this platform
    3 - Invalid/malformed API response
"""

import json
import platform
import sys
import urllib.request
from urllib.error import URLError, HTTPError
from urllib.parse import urlparse

API_URL = "https://api.github.com/repos/openai/codex/releases/latest"
TIMEOUT = 5


def get_platform_info():
    """Return normalized (sysname, arch) tuple."""
    sysname = platform.system()
    arch = platform.machine().lower()

    # Normalize arch names
    if arch in ("x86_64", "amd64"):
        arch = "x86_64"
    elif arch in ("aarch64", "arm64"):
        arch = "aarch64"

    return sysname, arch


def get_preferred_assets(sysname, arch):
    """Return list of (asset_name, format) tuples in order of preference."""
    if sysname == "Darwin" and arch == "aarch64":
        return [
            ("codex-aarch64-apple-darwin.tar.gz", "tar.gz"),
            ("codex-aarch64-apple-darwin.zst", "zst"),
        ]
    elif sysname == "Darwin" and arch == "x86_64":
        return [
            ("codex-x86_64-apple-darwin.tar.gz", "tar.gz"),
            ("codex-x86_64-apple-darwin.zst", "zst"),
        ]
    elif sysname == "Linux" and arch == "aarch64":
        return [
            ("codex-aarch64-unknown-linux-gnu.tar.gz", "tar.gz"),
            ("codex-aarch64-unknown-linux-musl.tar.gz", "tar.gz"),
            ("codex-aarch64-unknown-linux-gnu.zst", "zst"),
            ("codex-aarch64-unknown-linux-musl.zst", "zst"),
        ]
    elif sysname == "Linux" and arch == "x86_64":
        return [
            ("codex-x86_64-unknown-linux-gnu.tar.gz", "tar.gz"),
            ("codex-x86_64-unknown-linux-musl.tar.gz", "tar.gz"),
            ("codex-x86_64-unknown-linux-gnu.zst", "zst"),
            ("codex-x86_64-unknown-linux-musl.zst", "zst"),
        ]
    elif sysname == "Windows":
        return [
            ("codex-x86_64-pc-windows-msvc.exe", "bin"),
            ("codex-aarch64-pc-windows-msvc.exe", "bin"),
        ]
    return []


def get_platform_key(sysname, arch):
    """Return the dotslash manifest platform key."""
    mapping = {
        ("Darwin", "aarch64"): "macos-aarch64",
        ("Darwin", "x86_64"): "macos-x86_64",
        ("Linux", "x86_64"): "linux-x86_64",
        ("Linux", "aarch64"): "linux-aarch64",
        ("Windows", "x86_64"): "windows-x86_64",
    }
    return mapping.get((sysname, arch))


def pick_from_dotslash(asset_by_name, sysname, arch):
    """Try to find asset from dotslash manifest."""
    if "codex" not in asset_by_name:
        return None

    manifest_url = asset_by_name["codex"].get("browser_download_url", "")
    if not manifest_url:
        return None

    try:
        with urllib.request.urlopen(manifest_url, timeout=TIMEOUT) as r:
            content = r.read().decode("utf-8", "replace")
    except (URLError, HTTPError):
        return None

    # First line is shebang, JSON starts on line 2.
    lines = content.splitlines()
    if len(lines) < 2:
        return None

    try:
        manifest = json.loads("\n".join(lines[1:]))
    except json.JSONDecodeError:
        return None

    platforms = manifest.get("platforms", {})
    platform_key = get_platform_key(sysname, arch)

    if not platform_key or platform_key not in platforms:
        return None

    entry = platforms[platform_key]
    providers = entry.get("providers", [])
    url = ""
    for p in providers:
        if isinstance(p, dict) and p.get("url"):
            url = p["url"]
            break

    if not url:
        return None

    fmt = entry.get("format", "")
    # Try to infer name from URL when possible.
    name = entry.get("path", "codex")
    try:
        parsed = urlparse(url)
        if parsed.path:
            name = parsed.path.rsplit("/", 1)[-1] or name
    except Exception:
        pass

    digest = entry.get("digest", "")
    hash_alg = entry.get("hash", "")

    return (url, name, fmt, hash_alg, digest)


def get_digest_from_manifest(asset_by_name, sysname, arch):
    """Fetch digest/hash from dotslash manifest for a given platform."""
    if "codex" not in asset_by_name:
        return "", ""

    manifest_url = asset_by_name["codex"].get("browser_download_url", "")
    if not manifest_url:
        return "", ""

    try:
        with urllib.request.urlopen(manifest_url, timeout=TIMEOUT) as r:
            content = r.read().decode("utf-8", "replace")
    except (URLError, HTTPError):
        return "", ""

    lines = content.splitlines()
    if len(lines) < 2:
        return "", ""

    try:
        manifest = json.loads("\n".join(lines[1:]))
    except json.JSONDecodeError:
        return "", ""

    platforms = manifest.get("platforms", {})
    platform_key = get_platform_key(sysname, arch)

    if not platform_key or platform_key not in platforms:
        return "", ""

    entry = platforms[platform_key]
    return entry.get("hash", ""), entry.get("digest", "")


def main():
    sysname, arch = get_platform_info()

    # Fetch release data from GitHub API
    try:
        with urllib.request.urlopen(API_URL, timeout=TIMEOUT) as r:
            data = json.load(r)
    except (URLError, HTTPError) as e:
        print(f"Failed to fetch release data: {e}", file=sys.stderr)
        sys.exit(1)
    except json.JSONDecodeError as e:
        print(f"Invalid JSON response from GitHub API: {e}", file=sys.stderr)
        sys.exit(3)

    assets = data.get("assets", [])
    tag = data.get("tag_name", "") or ""

    if not tag:
        print("No tag_name found in release data", file=sys.stderr)
        sys.exit(3)

    asset_by_name = {a.get("name"): a for a in assets}

    # Try to find a matching asset from preferred list
    selected = None
    preferred = get_preferred_assets(sysname, arch)

    for name, fmt in preferred:
        if name in asset_by_name:
            a = asset_by_name[name]
            url = a.get("browser_download_url", "")
            selected = (url, name, fmt, "", "")
            break

    # If no direct match, try dotslash manifest
    if not selected:
        result = pick_from_dotslash(asset_by_name, sysname, arch)
        if result:
            selected = result

    if not selected:
        print(
            f"No compatible asset found for platform: {sysname} {arch}",
            file=sys.stderr,
        )
        sys.exit(2)

    url, name, fmt, hash_alg, digest = selected

    # If we selected a .zst from preferred list (not dotslash), try to get digest from manifest
    if not digest and url.endswith(".zst"):
        hash_alg, digest = get_digest_from_manifest(asset_by_name, sysname, arch)

    print(tag, url, name, fmt, hash_alg, digest)
    sys.exit(0)


if __name__ == "__main__":
    main()
