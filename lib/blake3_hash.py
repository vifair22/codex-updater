#!/usr/bin/env python3
"""
Calculate BLAKE3 hash of a file.

Usage: blake3_hash.py <file_path>

Exit Codes:
    0 - Success: outputs hex digest to stdout
    1 - File not found or read error
    2 - blake3 Python module not available
"""

import sys


def main():
    if len(sys.argv) != 2:
        print("Usage: blake3_hash.py <file_path>", file=sys.stderr)
        sys.exit(1)

    file_path = sys.argv[1]

    # Try to import blake3
    try:
        import blake3  # type: ignore
    except ImportError:
        print("blake3 Python module not available", file=sys.stderr)
        sys.exit(2)

    # Try to read and hash the file
    try:
        with open(file_path, "rb") as f:
            h = blake3.blake3()
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                h.update(chunk)
        print(h.hexdigest())
        sys.exit(0)
    except FileNotFoundError:
        print(f"File not found: {file_path}", file=sys.stderr)
        sys.exit(1)
    except PermissionError:
        print(f"Permission denied: {file_path}", file=sys.stderr)
        sys.exit(1)
    except IOError as e:
        print(f"Error reading file: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
