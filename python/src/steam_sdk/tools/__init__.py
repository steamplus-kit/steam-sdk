"""Pure utility functions migrated from ``steam-python-tools`` (MIT License).

See ``python/LICENSE.steam-python-tools`` for the upstream license and attribution.
"""

from .library_analyzer import LibraryReport, analyze_library, build_prompt
from .price_tools import (
    analyze_price_history,
    collect_appids,
    first_discount_days,
    format_price,
    parse_date,
    read_appids_from_csv,
)
from .steamdb_html import collect_html_files, parse_steamdb_html, write_csv

__all__ = [
    "LibraryReport",
    "analyze_library",
    "build_prompt",
    "format_price",
    "parse_date",
    "first_discount_days",
    "analyze_price_history",
    "read_appids_from_csv",
    "collect_appids",
    "parse_steamdb_html",
    "collect_html_files",
    "write_csv",
]
