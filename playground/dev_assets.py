"""Read only the allow-listed LIBERO cases available on this server."""
import json
import os
from paths import DATA


DEV_PREVIEW=os.environ.get("STUDIO_DEV_PREVIEW","0")=="1"
DEV=DATA/"playground"/("qa/dev-preview" if DEV_PREVIEW else "assets/development")
PUBLIC=DEV/"index.json"
LATE=DEV/"late.json"
IDS=tuple(f"d{i:02}" for i in range(1,73))

LATE_IDS=tuple(f"l{i:02}" for i in range(1,73))


def lookup(key):
    file=LATE if key in LATE_IDS else PUBLIC
    if (key not in IDS and key not in LATE_IDS) or not file.is_file():raise ValueError("unknown study case")
    record=next((r for r in json.loads(file.read_text())["cases"] if r["key"]==key),None)
    if record is None:raise ValueError("unknown study case")
    if record["task"] not in (3,5,8) or not 42<=record["seed"]<=49:raise ValueError("unknown study task")
    return record
