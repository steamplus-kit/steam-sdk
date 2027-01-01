"""Parse saved SteamDB table HTML pages into game lists (migrated from steam-python-tools, MIT License)."""

from __future__ import annotations

import csv
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

MIN_RELEASE_TS = 631_152_000  # 1990-01-01 UTC
MAX_RELEASE_TS = 4_102_444_800  # 2100-01-01 UTC


class _SteamDbTableParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[dict] = []
        self._row_appid: str | None = None
        self._cells: list[tuple[str | None, str]] = []
        self._cell_sort: str | None = None
        self._cell_parts: list[str] | None = None
        self._in_name_link = False
        self._name_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = dict(attrs)
        if tag == "tr" and self._row_appid is None:
            appid = attr.get("data-appid") or ""
            if appid.isdigit():
                self._row_appid = appid
                self._cells = []
                self._name_parts = []
        elif self._row_appid is not None:
            if tag == "td":
                self._cell_sort = attr.get("data-sort")
                self._cell_parts = []
            elif tag == "a" and "b" in (attr.get("class") or "").split():
                self._in_name_link = True

    def handle_endtag(self, tag: str) -> None:
        if self._row_appid is None:
            return
        if tag == "a":
            self._in_name_link = False
        elif tag == "td" and self._cell_parts is not None:
            self._cells.append((self._cell_sort, "".join(self._cell_parts).strip()))
            self._cell_sort = None
            self._cell_parts = None
        elif tag == "tr":
            game = self._build_game()
            if game is not None:
                self.rows.append(game)
            self._row_appid = None

    def handle_data(self, data: str) -> None:
        if self._cell_parts is not None:
            self._cell_parts.append(data)
        if self._in_name_link:
            self._name_parts.append(data)

    def _build_game(self) -> dict | None:
        name = "".join(self._name_parts).strip()
        if not name:
            for _, text in self._cells:
                if text and not text.endswith(("%",)) and len(text) > 3:
                    name = text
                    break
        if not name or self._row_appid is None:
            return None

        release_ts = 0
        release_date = ""
        for sort_value, text in self._cells:
            if sort_value and sort_value.lstrip("-").isdigit():
                ts = int(sort_value)
                if MIN_RELEASE_TS <= ts <= MAX_RELEASE_TS and ts > release_ts:
                    release_ts = ts
                    for fmt in ("%b %Y", "%Y-%m-%d", "%b %d, %Y"):
                        try:
                            release_date = datetime.strptime(text, fmt).strftime("%Y-%m")
                            break
                        except ValueError:
                            continue
                    if not release_date:
                        release_date = datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m")

        return {
            "steam_id": self._row_appid,
            "name": name,
            "release_date": release_date,
            "_sort_ts": release_ts,
        }


def parse_steamdb_html(html_text: str) -> list[dict]:
    """Extract ``(steam_id, name, release_date)`` rows, deduplicated and newest first."""
    parser = _SteamDbTableParser()
    parser.feed(html_text)
    parser.close()

    deduped: dict[str, dict] = {}
    for row in parser.rows:
        deduped.setdefault(row["steam_id"], row)

    result = sorted(
        deduped.values(),
        key=lambda item: (item["_sort_ts"], int(item["steam_id"])),
        reverse=True,
    )
    for item in result:
        item.pop("_sort_ts", None)
    return result


def collect_html_files(inputs: list[str]) -> list[Path]:
    files: list[Path] = []
    for raw in inputs:
        path = Path(raw).expanduser()
        if path.is_dir():
            files.extend(sorted(path.glob("*.html")))
            files.extend(sorted(path.glob("*.htm")))
        elif path.is_file():
            files.append(path)
        else:
            raise FileNotFoundError(f"输入路径不存在: {raw}")
    return list(dict.fromkeys(files))


def write_csv(rows: list[dict], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=["steam_id", "name", "release_date"])
        writer.writeheader()
        writer.writerows(rows)
