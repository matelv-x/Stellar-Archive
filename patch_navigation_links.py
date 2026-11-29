#!/usr/bin/env python3
"""Add the Stand-alone Stellar Archive link to existing SG1_v4 navigation."""

import argparse
import re
from pathlib import Path


MARKER = "STELLAR_ARCHIVE_STANDALONE_LINK"
ORIGINAL_LINK = '''          <!-- STELLAR_ARCHIVE_STANDALONE_LINK -->
          <li class="nav-item stellar-archive-standalone-link">
            <a class="nav-link" href="/stellar-archive/">Stellar Archive</a>
          </li>
'''
RETRO_LINK = '''        <a href="/stellar-archive/" class="stellar-archive-standalone-link">Stellar Archive</a><!-- STELLAR_ARCHIVE_STANDALONE_LINK -->
'''


ORIGINAL_BLOCK = re.compile(
    r'^[ \t]*<!--\s*STELLAR_ARCHIVE_STANDALONE_LINK\s*-->[ \t]*\r?\n'
    r'[ \t]*<li\b(?=[^>]*class=["\'][^"\']*\bstellar-archive-standalone-link\b[^"\']*["\'])[^>]*>\s*'
    r'<a\b(?=[^>]*href=["\']/stellar-archive/["\'])[^>]*>\s*Stellar Archive\s*</a>\s*'
    r'</li>[ \t]*(?:\r?\n)?',
    re.I | re.M,
)
ORIGINAL_NAVBAR = re.compile(
    r'(<ul\b[^>]*class=["\'][^"\']*navbar-nav[^"\']*["\'][^>]*>)(.*?)(</ul>)', re.I | re.S
)
NAV_BLANK_LINES = re.compile(r'(?<=>)(\r?\n)(?:[ \t]*\r?\n)+(?=[ \t]*<)')


def managed_original_matches(path, snapshot):
    def without_archive_link(text):
        # Ignore empty lines between tags only inside the navigation, where
        # removing/reinserting the owned list item can leave an empty line.
        def normalize_navbar(match):
            navbar = ORIGINAL_BLOCK.sub("", match[0])
            return NAV_BLANK_LINES.sub(r"\1", navbar)

        return ORIGINAL_NAVBAR.sub(normalize_navbar, text, count=1)

    active, expected = (item.read_bytes().decode("utf-8") for item in (path, snapshot))
    for text in (active, expected):
        if text.count(MARKER) != len(ORIGINAL_BLOCK.findall(text)) or text.count(MARKER) > 1:
            return False
    return without_archive_link(active) == without_archive_link(expected)


def patch_original(path):
    text = path.read_text(encoding="utf-8", errors="replace")
    if MARKER in text:
        return False
    help_item = re.compile(
        r'(?P<item>\s*<li\b[^>]*class=["\'][^"\']*nav-item[^"\']*["\'][^>]*>\s*'
        r'<a\b[^>]*href=["\']/?help\.htm["\'][^>]*>.*?</a>\s*</li>)',
        re.I | re.S,
    )
    match = help_item.search(text)
    if match:
        text = text[:match.start()] + "\n" + ORIGINAL_LINK + text[match.start():]
    else:
        navbar = ORIGINAL_NAVBAR.search(text)
        if not navbar:
            return False
        text = text[:navbar.end(2)] + "\n" + ORIGINAL_LINK + text[navbar.end(2):]
    path.write_text(text, encoding="utf-8")
    return True


def patch_retro(path):
    text = path.read_text(encoding="utf-8", errors="replace")
    if MARKER in text:
        return False
    address_link = re.search(
        r'(?P<link><a\s+\$\{isActive\(["\']/retro/address_book\.html["\']\)\}>\s*Address Book\s*</a>)',
        text,
        re.I,
    )
    if not address_link:
        return False
    text = text[:address_link.end()] + "\n" + RETRO_LINK.rstrip("\n") + text[address_link.end():]
    path.write_text(text, encoding="utf-8")
    return True


def remove_link(path, kind):
    text = path.read_text(encoding="utf-8", errors="replace")
    if kind == "retro":
        updated = re.sub(
            r'\s*<a\b[^>]*class=["\'][^"\']*stellar-archive-standalone-link[^"\']*["\'][^>]*>.*?</a>\s*'
            r'<!--\s*STELLAR_ARCHIVE_STANDALONE_LINK\s*-->\s*',
            "\n",
            text,
            flags=re.I | re.S,
        )
    else:
        updated, matches = ORIGINAL_BLOCK.subn("", text)
        if MARKER in text and matches != 1:
            raise SystemExit(f"could not safely remove {kind} navigation marker from {path}")
    if updated == text and MARKER in text:
        raise SystemExit(f"could not safely remove {kind} navigation marker from {path}")
    if updated != text:
        path.write_text(updated, encoding="utf-8")
        return True
    return False


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--kind", choices=("original", "retro"), required=True)
    parser.add_argument("--file", type=Path, required=True)
    parser.add_argument("--remove", action="store_true")
    parser.add_argument("--matches-managed", type=Path)
    args = parser.parse_args()
    if not args.file.is_file():
        raise SystemExit(f"navigation file missing: {args.file}")
    if args.matches_managed:
        if args.kind != "original" or args.remove:
            parser.error("--matches-managed requires --kind original")
        try:
            return 0 if managed_original_matches(args.file, args.matches_managed) else 1
        except (OSError, UnicodeError):
            return 1
    if args.remove:
        changed = remove_link(args.file, args.kind)
        print(f"Stellar Archive link removed: {args.file}")
        return
    changed = patch_original(args.file) if args.kind == "original" else patch_retro(args.file)
    if not changed and MARKER not in args.file.read_text(encoding="utf-8", errors="replace"):
        raise SystemExit(f"could not locate {args.kind} navigation in {args.file}")
    print(f"Stellar Archive link ready: {args.file}")


if __name__ == "__main__":
    raise SystemExit(main())
