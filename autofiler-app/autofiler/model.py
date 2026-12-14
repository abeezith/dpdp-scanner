"""Scores every project folder for a file and explains the top 3.

Signals (see the roadmap doc): your past choices, download site, folder name
match, similar file names, similar words in content, recent activity.
"""
from __future__ import annotations

import json
import math
import os
import random
import sqlite3
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from .reader import read_text
from .source import download_source
from .textutil import STOP, name_tokens, stem_key, text_terms, words

W_NAME, W_PATH, W_TEXT, W_SITE, W_LEARN, W_RECENT = 0.30, 0.25, 0.25, 0.30, 0.45, 0.05
SURE, MAYBE = 0.75, 0.45
RECENT_DAYS = 14


@dataclass
class Folder:
    path: str
    rel: str
    root: str
    mtime: float
    path_toks: set = field(default_factory=set)
    names: Counter = field(default_factory=Counter)
    terms: Counter = field(default_factory=Counter)
    sites: Counter = field(default_factory=Counter)
    n: int = 0
    last: float = 0.0
    name_norm: float = 0.0
    text_norm: float = 0.0


@dataclass
class Item:
    """A file to place (inbox file, or an indexed file in a self-test)."""
    path: str
    name: str
    toks: list
    terms: dict
    site: str = ""
    ref: str = ""
    stem: str = ""
    folder: str = ""      # true folder (self-test only)

    @classmethod
    def from_path(cls, path: str, read_contents: bool = True) -> "Item":
        name = os.path.basename(path)
        site, ref = download_source(path)
        terms = text_terms(read_text(path)) if read_contents else {}
        return cls(path, name, name_tokens(name), terms, site, ref, stem_key(name))


def _idf(df: int, n: int) -> float:
    return math.log((n + 1) / (df + 1)) + 1.0


def _tf(c: int) -> float:
    return 1.0 + math.log(c) if c > 0 else 0.0


def _match(tok: str, cands: set) -> bool:
    if tok in cands:
        return True
    if len(tok) >= 4:
        return any(len(c) >= 4 and (c.startswith(tok) or tok.startswith(c)) for c in cands)
    return False


class Model:
    def __init__(self, con: sqlite3.Connection):
        self.con = con
        self.reload()

    # ------------------------------------------------------------ build
    def reload(self):
        self.folders: dict[str, Folder] = {}
        for path, root, rel, _depth, mtime in self.con.execute("SELECT * FROM folders"):
            f = Folder(path, rel, root, mtime or 0.0)
            parts = rel.split(os.sep)
            f.path_toks = set(words(" ".join(parts)))
            self.folders[path] = f
        self.name_df: Counter = Counter()
        self.term_df: Counter = Counter()
        self.n_files = 0
        self.site_tot: Counter = Counter()
        self.files: list[Item] = []
        for path, folder, name, site, ref, toks, terms, mtime in self.con.execute(
                "SELECT path, folder, name, site, ref, name_toks, terms, mtime FROM files"):
            f = self.folders.get(folder)
            if f is None:
                continue
            toks = json.loads(toks or "[]")
            terms = json.loads(terms or "{}")
            self.n_files += 1
            f.n += 1
            f.last = max(f.last, mtime or 0)
            for t in toks:
                f.names[t] += 1
                self.name_df[t] += 1
            for t, c in terms.items():
                f.terms[t] += c
                self.term_df[t] += 1
            for s in {site, ref} - {""}:
                f.sites[s] += 1
                self.site_tot[s] += 1
            self.files.append(Item(path, name, toks, terms, site, ref, stem_key(name), folder))
        self.path_df: Counter = Counter()
        for f in self.folders.values():
            for t in f.path_toks:
                self.path_df[t] += 1
        self.post: dict[str, set] = defaultdict(set)
        for p, f in self.folders.items():
            for t in f.path_toks | set(f.names):
                self.post["n:" + t].add(p)
            for t in f.terms:
                self.post["t:" + t].add(p)
            for s in f.sites:
                self.post["s:" + s].add(p)
            f.name_norm = self._norm(f.names, self.name_df)
            f.text_norm = self._norm(f.terms, self.term_df)
        self.learned: dict[str, Counter] = defaultdict(Counter)
        for stem, site, folder in self.con.execute(
                "SELECT stem, site, folder FROM moves WHERE undone=0"):
            if stem:
                self.learned["k:" + stem][folder] += 1
            if site:
                self.learned["s:" + site][folder] += 1

    def _norm(self, counts: Counter, df: Counter) -> float:
        return math.sqrt(sum((_tf(c) * _idf(df[t], self.n_files)) ** 2 for t, c in counts.items() if c > 0))

    def learn(self, item: Item, folder: str):
        if item.stem:
            self.learned["k:" + item.stem][folder] += 1
        if item.site:
            self.learned["s:" + item.site][folder] += 1

    # ------------------------------------------------------------ score
    def _cos(self, q: dict, counts: Counter, norm: float, df: Counter, minus: dict | None = None) -> tuple[float, list]:
        if not q or norm == 0:
            return 0.0, []
        n = self.n_files
        qv = {t: _tf(c) * _idf(df[t], n) for t, c in q.items()}
        qn = math.sqrt(sum(v * v for v in qv.values())) or 1.0
        if minus:
            counts = Counter(counts)
            counts.subtract(minus)
            norm = self._norm(counts, df)
            if norm == 0:
                return 0.0, []
        dot, hits = 0.0, []
        for t, v in qv.items():
            c = counts.get(t, 0)
            if c > 0:
                w = v * _tf(c) * _idf(df[t], n)
                dot += w
                hits.append((w, t))
        hits.sort(reverse=True)
        return dot / (qn * norm), [t for _, t in hits[:3]]

    def candidates(self, it: Item) -> set:
        c: set = set()
        for t in it.toks:
            c |= self.post.get("n:" + t, set())
            if len(t) >= 4:
                for p, f in self.folders.items():
                    if p not in c and _match(t, f.path_toks):
                        c.add(p)
        for t in sorted(it.terms, key=lambda k: -it.terms[k])[:25]:
            c |= self.post.get("t:" + t, set())
        for s in (it.site, it.ref):
            if s:
                c |= self.post.get("s:" + s, set())
                c |= set(self.learned.get("s:" + s, {}))
        if it.stem:
            c |= set(self.learned.get("k:" + it.stem, {}))
        return {p for p in c if p in self.folders}

    def score(self, it: Item, exclude: Item | None = None, now: float | None = None, top: int = 3) -> dict:
        now = now or time.time()
        name_q = Counter(it.toks)
        path_mass = sum(_idf(self.path_df[t], len(self.folders)) for t in it.toks) or 1.0
        results = []
        for p in self.candidates(it):
            f = self.folders[p]
            own = exclude is not None and exclude.folder == p
            reasons = []
            s_name, nh = self._cos(name_q, f.names, f.name_norm, self.name_df,
                                   Counter(exclude.toks) if own else None)
            ph = [t for t in it.toks if _match(t, f.path_toks)]
            s_path = sum(_idf(self.path_df[t], len(self.folders)) for t in ph) / path_mass if ph else 0.0
            s_text, th = self._cos(it.terms, f.terms, f.text_norm, self.term_df,
                                   exclude.terms if own else None)
            s_site, site_hit, site_n = 0.0, "", 0
            for s, wgt in ((it.site, 1.0), (it.ref, 0.6)):
                if not s:
                    continue
                here = f.sites.get(s, 0) - (1 if own and s in (exclude.site, exclude.ref) else 0)
                tot = self.site_tot.get(s, 0) - (1 if exclude is not None and s in (exclude.site, exclude.ref) else 0)
                if here > 0 and tot > 0:
                    v = wgt * (here / tot) * (tot / (tot + 1))
                    if v > s_site:
                        s_site, site_hit, site_n = v, s, here
            s_learn, learn_n = 0.0, 0
            for key in ("k:" + it.stem if it.stem else "", "s:" + it.site if it.site else ""):
                cnt = self.learned.get(key) if key else None
                if cnt and cnt.get(p):
                    tot = sum(cnt.values())
                    v = (cnt[p] / tot) * (tot / (tot + 1))
                    if v > s_learn:
                        s_learn, learn_n = v, cnt[p]
            recent = 1.0 if f.last and now - f.last < RECENT_DAYS * 86400 else 0.0
            total = (W_NAME * s_name + W_PATH * s_path + W_TEXT * s_text + W_SITE * s_site
                     + W_LEARN * s_learn + W_RECENT * recent)
            if total <= 0.02:
                continue
            if s_learn > 0.2:
                reasons.append(f"you filed files like this here {learn_n} time{'s' if learn_n > 1 else ''}")
            if s_site > 0.15:
                reasons.append(f"same site as {site_n} file{'s' if site_n > 1 else ''} here ({site_hit})")
            if s_path > 0.2:
                reasons.append("name matches folder (" + ", ".join(ph[:3]) + ")")
            if s_name > 0.15 and nh:
                reasons.append("similar file names (" + ", ".join(nh) + ")")
            if s_text > 0.12 and th:
                reasons.append("similar words inside (" + ", ".join(th) + ")")
            if not reasons:
                continue  # nothing worth showing; a guess with no reason is noise
            results.append({"folder": p, "rel": f.rel, "root": f.root, "score": round(min(total, 1.0), 3),
                            "reasons": reasons,
                            "parts": {"name": round(s_name, 3), "path": round(s_path, 3), "text": round(s_text, 3),
                                      "site": round(s_site, 3), "learn": round(s_learn, 3), "recent": recent}})
        results.sort(key=lambda r: -r["score"])
        best = results[:top]
        conf = confidence(best)
        return {"path": it.path, "name": it.name, "site": it.site, "suggestions": best,
                "confidence": conf, "band": band(conf)}

    # ------------------------------------------------------------ self-test
    def self_test(self, sample: int = 400, seed: int = 7, min_files: int = 3) -> dict:
        """Hide each sampled file from its folder and check where it would be suggested."""
        pool = [it for it in self.files if self.folders[it.folder].n >= min_files]
        rnd = random.Random(seed)
        picks = rnd.sample(pool, min(sample, len(pool)))
        top1 = top3 = 0
        bands = Counter()
        band_ok = Counter()
        misses = []
        for it in picks:
            r = self.score(it, exclude=it)
            got = [s["folder"] for s in r["suggestions"]]
            ok1 = bool(got) and got[0] == it.folder
            top1 += ok1
            top3 += it.folder in got
            bands[r["band"]] += 1
            band_ok[r["band"]] += ok1
            if not ok1 and len(misses) < 30:
                misses.append({"file": it.path, "true": self.folders[it.folder].rel,
                               "guess": r["suggestions"][0]["rel"] if got else "",
                               "band": r["band"]})
        n = len(picks) or 1
        return {"tested": len(picks), "top1": round(100 * top1 / n, 1), "top3": round(100 * top3 / n, 1),
                "bands": {b: {"files": bands[b], "right_first": round(100 * band_ok[b] / bands[b], 1) if bands[b] else 0}
                          for b in ("Sure", "Maybe", "Not sure")},
                "misses": misses}


GROUP_STOP = set("""
audio video film final test draft signed revised clear fixed complete version series part new old
narrated cinematic animated timed synchronised synchronized script node tts web full copy main
report data list template review addendum drive onedrive profile deck note notes
glance checklist status tracker sections assessment autosaved placeholders tagged concise simplified outcome based
""".split())


def new_folder_ideas(results: list[dict], model: "Model | None" = None, min_files: int = 3) -> dict[str, dict]:
    """Group inbox files that share a distinctive name word (e.g. 25 files named MEDHA_*)
    into proposed new project folders. Adds r["group"] to each grouped result."""
    known = set()
    if model is not None:
        for f in model.folders.values():
            known |= f.path_toks
    import re as _re

    def gtoks(name: str) -> list[str]:  # no CamelCase split here: FutureLabs stays one word
        stem = name.rsplit(".", 1)[0]
        out = []
        for w in _re.findall(r"[a-z]+|[\u0900-\u097F]+", stem.lower()):
            if len(w) >= 3 and w not in GROUP_STOP and w not in STOP and w not in out:
                out.append(w)
        return out
    toks_of = {r["path"]: gtoks(r["name"]) for r in results}
    freq = Counter(t for ts in toks_of.values() for t in set(ts))
    ranked = [t for t, c in freq.most_common() if c >= min_files and t not in known]
    owner: dict[str, str] = {}
    for r in results:
        top = r["suggestions"][0]["score"] if r["suggestions"] else 0.0
        if top >= 0.3:
            continue  # already has a good home
        for t in ranked:
            if t in toks_of[r["path"]]:
                owner[r["path"]] = t
                break
    sizes = Counter(owner.values())
    groups = {}
    for r in results:
        t = owner.get(r["path"])
        if not t or sizes[t] < min_files:
            continue
        if t not in groups:
            groups[t] = {"name": _display(t, [x["name"] for x in results if owner.get(x["path"]) == t]),
                         "count": sizes[t]}
        r["group"] = groups[t]
    return groups


def _display(tok: str, names: list[str]) -> str:
    """The word as it is usually written in the file names (MEDHA, FutureLabs, Tarang)."""
    import re as _re
    seen = Counter()
    for n in names:
        for m in _re.finditer(_re.escape(tok), n, flags=_re.IGNORECASE):
            seen[n[m.start():m.end()]] += 1
    return seen.most_common(1)[0][0] if seen else tok.title()


def confidence(best: list) -> float:
    if not best:
        return 0.0
    a = best[0]["score"]
    b = best[1]["score"] if len(best) > 1 else 0.0
    strength = min(1.0, a / 0.45)
    margin = (a - b) / a if a else 0.0
    return round(0.5 * strength + 0.5 * margin, 3)


def band(conf: float) -> str:
    return "Sure" if conf >= SURE else "Maybe" if conf >= MAYBE else "Not sure"
