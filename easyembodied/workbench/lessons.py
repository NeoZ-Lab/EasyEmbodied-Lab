"""Serve only known, local study pages pinned to the selected evidence file."""
from __future__ import annotations

from hashlib import sha256
from pathlib import Path
import re

from ..config import require

# key, source directory, standalone page, public name within a workbench export
LABS = (
    ("jepa", "jepa", "index.html", "jepa.html"),
    ("forecast", "jepa-forecast", "index.html", "forecast.html"),
    ("rua_lab", "rua-study", "lesson.html", "rua-lab.html"),
    ("rua_cal", "rua-calibration", "index.html", "rua-fit.html"),
    ("vla", "vla", "index.html", "vla.html"),
    ("vla_inputs", "vla-inputs", "index.html", "vla-inputs.html"),
    ("pi", "pi5", "index.html", "pi.html"),
    ("piano_rl", "piano-rl", "index.html", "retry.html"),
)


def inspect_cards(value):
    def pair(x):
        return isinstance(x, (tuple, list)) and len(x) == 2 and all(isinstance(v, str) for v in x)

    def cell(x):
        return type(x) in (str, int, float) or pair(x)

    require(pair(value["title"]) and value["cards"], "Missing bilingual study title or cards")
    for c in value["cards"]:
        require(pair(c["title"]) and pair(c["note"]) and pair(c["caption"])
                and c["columns"] and c["rows"] and all(cell(v) for v in c["columns"])
                and all(len(row) == len(c["columns"]) and all(cell(v) for v in row)
                        for row in c["rows"]), "Invalid bilingual study card")
    return dict(title=value["title"], cards=value["cards"])


def check_charts(groups, charts):
    """Prevent mixed units, ambiguous counts and out-of-range references in a plot."""
    require(isinstance(charts, dict) and charts.keys() == groups.keys(), "Missing study chart")
    for key, spec in charts.items():
        cards = groups[key]["cards"]
        require(isinstance(spec, dict) and set(spec) == {"table", "reference", "columns"},
                "Invalid chart selection")
        table, ref, cols = spec["table"], spec["reference"], spec["columns"]
        require(type(table) is int and 0 <= table < len(cards), "Unknown study table")
        card = cards[table]
        rows = card["rows"]
        require(type(ref) is int and 0 <= ref < len(rows), "Missing reference row")
        require(isinstance(cols, list) and cols and all(type(c) is int and 0 < c < len(card["columns"])
                for c in cols) and len(set(cols)) == len(cols), "Invalid metric columns")
        for column in cols:
            units = set()
            for row in rows:
                value = str(row[column])
                if value == "—":
                    continue
                if re.fullmatch(r"\d+/[1-9]\d*", value):
                    n, d = map(int, value.split("/"))
                    require(n <= d, "Invalid rate")
                    units.add("rate")
                else:
                    require(re.fullmatch(r"\d+(\.\d+)?%?", value), "Invalid numeric metric")
                    percent = value.endswith("%")
                    require(not percent or float(value[:-1]) <= 100, "Invalid percentage")
                    units.add("percent" if percent else "value")
            require(len(units) == 1 and rows[ref][column] != "—", "Mixed units or missing reference")


def pages(study, filename):
    if not study:
        return {}
    files = {}
    for key, folder, page, name in LABS:
        if not page or key not in study["groups"]:
            continue
        expected = study["sources"].get(folder + "/" + page)
        path = Path(filename).parent / name
        if not expected or not path.is_file():
            continue
        require(not path.is_symlink(), "Expected a regular lesson file")
        body = path.read_bytes()
        require(sha256(body).hexdigest() == expected, "Changed lesson HTML")
        files[name] = body
    return files


def links(files):
    return {key: name for key, _, _, name in LABS if name in files}
