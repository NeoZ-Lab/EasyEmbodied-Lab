"""Export a self-contained classroom from an already verified local run."""
from pathlib import Path

from ..records import encode
from .report import report
from .study import ARMS, inputs, lines, read


def render(root, lang):
    result = report(root, verify=True)
    lessons = []
    for row, record in zip(lines(root / "physics.jsonl"), lines(root / "replay.jsonl"), strict=True):
        visible = inputs(row["observation"])
        outcomes = {k: {f: v[f] for f in ("ok", "seconds", "end", "utility", "fine_checks")}
                    for k, v in record["outcomes"].items()}
        lessons.append(dict(views=visible["blind"]["views"], ages=visible["blind"]["image_ages"],
                            target=visible["blind"]["estimated_xyz_mm"], layout=record["layout"],
                            force=record["force_n"], start=record["start"], votes=record["votes"],
                            signals={key: obj.get("surface_mm", obj["peak"]) for key, obj in visible.items()},
                            outcomes=outcomes))
    lessons.sort(key=lambda r: r["start"])
    summary = read(root / "summary.json")
    data = dict(cases=lessons, arms=list(ARMS), resources=summary["resources"]["pair_ms"],
                forwards=summary["resources"]["measured_forwards"], summary=result["summary_sha256"])
    template = Path(__file__).with_name("lesson.html").read_text(encoding="utf-8")
    page = template.replace("__LANG__", lang).replace("__LESSON__", encode(data).replace("<", r"\u003c"))
    return result, page


def export(root, path, lang):
    result, page = render(root, lang)
    with path.open("x", encoding="utf-8") as out:
        out.write(page)
    return result
