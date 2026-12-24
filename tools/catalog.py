#!/usr/bin/env python3
"""
The catalogue of news lists by rubric, as a piece of this storehouse.

    python3 tools/catalog.py <checkout of kagisearch/kite-public>
    python3 tools/catalog.py --shelve <checkout>     and lay it on the shelf, index it
    python3 tools/catalog.py --publish <checkout>    and upload it as a release, index it

Kagi News keeps its community-curated feed lists in the open (MIT):
kite_feeds.json (rubrics with names in many languages and the language of
their lists) and core_feeds.py (its core rubrics, names in English only).
This turns them into one plain file, catalog.json, any application reads:

    {"rubrics": [
      {"key": "Finland",            the rubric's own name in the catalogue, unique
       "word": "cat_science",       only for core rubrics: an application's word for the name
       "names": {"en": "...", "ru": "...", "fi": "..."},
       "lang": "fi",                the language its lists are written in (BCP-47 as given;
                                    "zh-Hant", "sq-XK"; one rubric says "gr" for Greek)
       "kind": "topic",             topic, region or city (core rubrics: none)
       "feeds": ["https://...", ...] the lists' addresses, each once, the web's own only
      }, ...]}

The three files it is made from are the recipe's origin, checked by their sums
(they come from the checkout, --from); the piece holds catalog.json, the
catalogue's licence and a notice. Addresses named in recipes/catalog-left-out.txt
are never taken, in any rubric, so a newer origin cannot bring them back; other
lists of the same hosts are taken and named in the output, for a person to
decide. A catalogue that comes out the same as the
newest recipe's is left as it is; a changed one is the next version.
"""

import ast
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RECIPES = os.path.join(ROOT, "recipes")
NAMES = ("en", "ru", "fi")
LEFT_OUT = os.path.join(RECIPES, "catalog-left-out.txt")
INPUTS = ("kite_feeds.json", "core_feeds.py", "LICENSE")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        h.update(f.read())
    return h.hexdigest()


def slug(name):
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def spelled(address):
    """One spelling of an address, for telling whether two are the same: the host without www, port or
    a dot at the end, the path without doubled slashes or one at the end, small letters, no query."""
    u = urllib.parse.urlsplit(address.strip())
    host = (u.hostname or "").rstrip(".")
    path = re.sub(r"/+", "/", urllib.parse.unquote(u.path)).rstrip("/")
    return (re.sub(r"^www\.", "", host) + path).lower()


def left_out():
    """The addresses never taken, each in one spelling, with its line as written."""
    out = {}
    with open(LEFT_OUT, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            line = line.rstrip("\n")
            if not line.strip() or line.startswith("#"):
                continue
            if not re.match(r"https?://[^\s/]+/\S*\t\S", line):
                sys.exit("%s, line %d: an address, a tab, the reason" % (LEFT_OUT, n))
            out[spelled(line.split("\t")[0])] = line
    return out


def clean(feeds, without):
    out = []
    for f in feeds:
        f = (f or "").strip()
        if re.match(r"(?i)^https?://\S+$", f) and f not in out and spelled(f) not in without:
            out.append(f)
    return out


def convert(src, without):
    rubrics = []
    tree = ast.parse(open(os.path.join(src, "core_feeds.py"), encoding="utf-8").read())
    for node in tree.body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "feeds":
            for name, feeds in ast.literal_eval(node.value).items():
                rubrics.append({"key": "core:" + name, "word": "cat_" + slug(name), "names": {"en": name},
                                "lang": "en", "feeds": clean(feeds, without)})
    data = json.load(open(os.path.join(src, "kite_feeds.json"), encoding="utf-8"))
    for key, r in data.items():
        names = {k: v for k, v in (r.get("display_names") or {}).items() if k in NAMES and v}
        names.setdefault("en", key)
        rubrics.append({"key": key, "names": names, "lang": r.get("source_language", "en"),
                        "kind": r.get("category_type", ""), "feeds": clean(r.get("feeds", []), without)})
    rubrics = [r for r in rubrics if r["feeds"]]
    return json.dumps({"rubrics": rubrics}, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), rubrics


def stock(*args):
    p = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "stock.py")] + list(args),
                       capture_output=True, text=True)
    sys.stdout.write(p.stdout)
    if p.returncode != 0:
        sys.stderr.write(p.stderr)
        sys.exit("stock.py " + " ".join(args) + " failed")
    return p.stdout


def main():
    args = sys.argv[1:]
    shelve, publish = "--shelve" in args, "--publish" in args
    args = [a for a in args if not a.startswith("--")]
    if len(args) != 1:
        sys.exit(__doc__)
    src = os.path.abspath(args[0])
    for n in INPUTS:
        if not os.path.exists(os.path.join(src, n)):
            sys.exit("%s is not in %s" % (n, src))
    commit = subprocess.run(["git", "-C", src, "log", "-1", "--format=%H %cs"], capture_output=True, text=True).stdout.split()
    without = left_out()
    body, rubrics = convert(src, without)
    whole = sum(len(r["feeds"]) for r in convert(src, {})[1])
    gone = whole - sum(len(r["feeds"]) for r in rubrics)
    print("left out:", gone, "of", whole, "lists,", len(without), "addresses named")
    hosts = {a.split("/")[0] for a in without}
    for r in rubrics:
        for f in r["feeds"]:
            if spelled(f).split("/")[0] in hosts:
                print("same host as one left out, taken:", r["key"], f)
    n = 1
    while os.path.exists(os.path.join(RECIPES, "catalog-feeds-%d.json" % (n + 1))):
        n += 1
    name = "catalog-feeds-%d" % n
    have = os.path.join(RECIPES, name, "catalog.json")
    if os.path.exists(have):
        if open(have, "rb").read() == body:
            print("the catalogue is the same as", name)
            return
        n += 1
        name = "catalog-feeds-%d" % n
    d = os.path.join(RECIPES, name)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "catalog.json"), "wb") as f:
        f.write(body)
    with open(os.path.join(d, "LICENSE-catalogue.txt"), "wb") as f:
        f.write(open(os.path.join(src, "LICENSE"), "rb").read())
    with open(os.path.join(d, "NOTICE.txt"), "w", encoding="utf-8") as f:
        f.write("A catalogue of news lists by rubric: %d rubrics, %d lists.\n\n"
                "Made with tools/catalog.py from the community-curated feed lists of Kagi News\n"
                "(https://github.com/kagisearch/kite-public, commit %s, %s), kite_feeds.json\n"
                "and core_feeds.py, under the MIT License (LICENSE-catalogue.txt). The format\n"
                "is described in tools/catalog.py.\n\n"
                "Left out of it, %d lists in all:\n%s"
                % (len(rubrics), sum(len(r["feeds"]) for r in rubrics),
                   commit[0] if commit else "?", commit[1] if len(commit) > 1 else "?", gone,
                   "".join(x.replace("\t", "\n  ") + "\n" for x in without.values())))
    r = {
        "name": name, "id": "catalog-feeds", "version": n, "kind": "catalog",
        "about": "A catalogue of news lists by rubric (topics, countries, cities), names in English, "
                 "Russian and Finnish, the language of each rubric's lists; from Kagi News' feed lists.",
        "license": "MIT", "file": name + ".zip",
        "origin": {"repo": "https://github.com/kagisearch/kite-public", "commit": commit[0] if commit else "",
                   "files": {x: {"bytes": os.path.getsize(os.path.join(src, x)), "sha256": sha256(os.path.join(src, x))}
                             for x in INPUTS}},
        "leftOut": "catalog-left-out.txt",
        "take": [], "add": ["catalog.json", "NOTICE.txt", "LICENSE-catalogue.txt"], "tier": "light",
    }
    path = os.path.join(RECIPES, name + ".json")
    with open(path, "w") as f:
        json.dump(r, f, indent=1)
        f.write("\n")
    out = stock("build", name, "--from", src)
    m = re.search(r"built \S+ (\d+) bytes ([0-9a-f]{64})", out)
    r["expect"] = {"bytes": int(m.group(1)), "sha256": m.group(2)}
    with open(path, "w") as f:
        json.dump(r, f, indent=1)
        f.write("\n")
    print("recipe", name, r["expect"]["bytes"], "bytes")
    if shelve:
        stock("shelve", name, "--from", src)
    if publish:
        stock("upload", name, "--from", src)
    if shelve or publish:
        stock("index")


if __name__ == "__main__":
    main()
