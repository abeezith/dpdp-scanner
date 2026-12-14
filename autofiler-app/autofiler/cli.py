"""Command line: autofiler setup | index | census | suggest | selftest | move | undo | history"""
from __future__ import annotations

import argparse
import json
import os
import sys

from . import __version__, index, mover, report
from . import settings as st
from .model import Item, Model


def _p(obj):
    print(json.dumps(obj, indent=2, ensure_ascii=False))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="autofiler", description="Suggests the right project folder for each download.")
    ap.add_argument("--home", help="data folder (default %%LOCALAPPDATA%%\\AutoFiler)")
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("setup", help="choose inbox and project folders")
    s.add_argument("--inbox", action="append", default=[])
    s.add_argument("--root", action="append", default=[])
    s.add_argument("--exclude", action="append", default=[])
    s.add_argument("--depth", type=int, choices=range(1, 7))
    i = sub.add_parser("index", help="index the project folders")
    i.add_argument("--no-text", action="store_true", help="names and sites only (faster)")
    sub.add_parser("census", help="what is in the inbox")
    g = sub.add_parser("suggest", help="dry run: report where each inbox file would go")
    g.add_argument("--out", default=None)
    g.add_argument("--limit", type=int, default=0)
    g.add_argument("--no-selftest", action="store_true")
    t = sub.add_parser("selftest", help="accuracy on your own project folders")
    t.add_argument("--sample", type=int, default=400)
    m = sub.add_parser("move", help="move one file into a folder")
    m.add_argument("file")
    m.add_argument("folder")
    u = sub.add_parser("undo", help="undo the last batch, or one move")
    u.add_argument("--id", type=int)
    u.add_argument("--batch")
    sub.add_parser("history")
    sub.add_parser("check", help="self-check of the installed program")
    a = ap.parse_args(argv)
    if a.home:
        os.environ["AUTOFILER_HOME"] = a.home
    cfg = st.load()

    if a.cmd == "check":
        print(f"autofiler {__version__}\nhome: {st.home()}\npython: {sys.version.split()[0]}")
        try:
            import pypdf  # noqa: F401
            print("pdf: yes")
        except ImportError:
            print("pdf: no")
        return 0
    if a.cmd == "setup":
        if a.inbox:
            cfg["inboxes"] = a.inbox
        if a.root:
            cfg["roots"] = a.root
        if a.exclude:
            cfg["exclude"] = a.exclude
        if a.depth:
            cfg["max_depth"] = a.depth
        st.save(cfg)
        _p(st.load())
        return 0
    con = index.connect()
    if a.cmd == "index":
        if not cfg["roots"]:
            print("No project folders yet. Run: autofiler setup --root <folder>")
            return 2
        res = index.build(con, cfg, progress=lambda p, n: print(f"  {n} files ...", end="\r"),
                          read_contents=not a.no_text)
        _p(res)
        return 0
    if a.cmd == "census":
        paths = index.inbox_files(cfg)
        sites = [Item.from_path(p, read_contents=False).site for p in paths]
        _p(report.census(paths, sites))
        return 0
    if a.cmd == "selftest":
        _p(Model(con).self_test(a.sample))
        return 0
    if a.cmd == "suggest":
        model = Model(con)
        paths = index.inbox_files(cfg)
        if a.limit:
            paths = paths[:a.limit]
        results = []
        for n, p in enumerate(paths, 1):
            results.append(model.score(Item.from_path(p)))
            print(f"  {n}/{len(paths)}", end="\r")
        from .model import new_folder_ideas
        new_folder_ideas(results, model)
        from . import dupes
        dup = dupes.find(con, paths)
        for r in results:
            if r["path"] in dup:
                r["duplicates"] = dup[r["path"]]
        sites = [r["site"] for r in results]
        stt = None if a.no_selftest else model.self_test(300)
        out = report.write(results, a.out or os.path.join(st.home(), "reports"), stt, report.census(paths, sites))
        print(f"\nreport: {out}")
        if stt:
            print(f"self-test: right first {stt['top1']}%, top 3 {stt['top3']}% ({stt['tested']} files)")
        return 0
    if a.cmd == "move":
        try:
            _p(mover.move(con, a.file, a.folder))
        except mover.MoveError as exc:
            print("not moved:", exc)
            return 1
        return 0
    if a.cmd == "undo":
        _p(mover.undo(con, a.id, a.batch))
        return 0
    if a.cmd == "history":
        _p(mover.history(con, 50))
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
