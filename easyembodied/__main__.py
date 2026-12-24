"""Run from the checkout with python -m easyembodied [lesson|panda|piano|libero|config.json]."""
import argparse
import contextlib
from pathlib import Path
import sys

from .config import ADAPTERS, read_config, require, resolve
from .records import configuration, encode, execute, save


def display(result, lang):
    zh = lang == "zh"
    m = result["manifest"]
    title = "作者 ZZH" if zh else "Author ZZH"
    headers = ("条件 / 策略", "成功", "改变", "挽回", "损失", "省时(s)", "平均 F1") if zh else (
        "condition / policy", "passed", "changed", "wins", "losses", "saved(s)", "mean F1")
    print(f"EasyEmbodied Lab · {title} · {m['backend']} · {m['config']['device']}")
    print(("配对参照 " if zh else "Paired reference ") + m["methods"][0])
    print(f"{headers[0]:<30}" + "".join(f"{s:>10}" for s in headers[1:]))
    for group, scores in result["metrics"].items():
        for method in m["methods"]:
            r = scores[method]
            success = f"{r['successes']}/{r['n']}"
            row = [success, *(len(r[k]) for k in ("changed", "wins", "losses")),
                   *(f"{r[k]:.3f}" if r[k] is not None else "—" for k in ("mean_saved_s", "mean_f1"))]
            print(f"{group + ' / ' + method:<30}" + "".join(f"{v:>10}" for v in row))
    print(("逐例摘要 " if zh else "Paired SHA-256 ") + m["paired_sha256"])


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("config", nargs="?", default="lesson", help=f"JSON file or {', '.join(ADAPTERS)}")
    p.add_argument("--policy", type=Path, help="Trusted local Python file with choose(obs)")
    p.add_argument("--adapter", type=Path, help="Trusted local Python task exporting TASK")
    p.add_argument("--seed", type=int)
    p.add_argument("--methods", help="Comma-separated methods. The first is the reference")
    p.add_argument("--check", action="store_true", help="Validate configuration only")
    p.add_argument("--lang", choices=("en", "zh"), default="en")
    p.add_argument("--out", type=Path, help="New directory for config.json, run.json and index.html")
    p.add_argument("--json", action="store_true", help="Print the complete record")
    args = p.parse_args(argv)
    try:
        with contextlib.redirect_stdout(sys.stderr):
            raw = read_config(args.config)
            if args.seed is not None:
                raw["seed"] = args.seed
            if args.methods is not None:
                raw["methods"] = [s.strip() for s in args.methods.split(",") if s.strip()]
            cfg = resolve(raw, policy=args.policy, adapter=args.adapter)
            if not args.check:
                require(args.out is None or not args.out.exists(), "Choose a new output directory")
                result = execute(cfg)
                if args.out is not None:
                    page = save(result, args.out, args.lang)
        if args.check:
            print(encode(dict(config=configuration(cfg), methods=cfg.methods, port=cfg.task.port,
                              hz=cfg.task.hz, backend=cfg.task.backend)))
        elif args.json:
            print(encode(result))
        else:
            display(result, args.lang)
            if args.out is not None:
                print(page.resolve())
    except (OSError, ValueError, ImportError, RuntimeError) as error:
        p.error(str(error))


if __name__ == "__main__":
    main()
