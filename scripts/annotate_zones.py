"""
Manual zone annotation entry point.

Provides a placeholder workflow for creating and updating store-zone
polygons used by the analytics pipeline. Zone definitions are stored
in `data/store_layout.json`.

Future enhancements may include interactive OpenCV-based polygon
drawing and editing tools.
"""

from __future__ import annotations


def main() -> int:
    print("Use this script as the manual zone-annotation entry point.")
    print("Current repo stores normalized polygons in data/store_layout.json.")
    print("Next step: add OpenCV click-to-draw support when real floor-plan images are available.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
