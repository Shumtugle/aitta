#!/usr/bin/env python3
"""
Turns Firefox's translation models into pieces of this storehouse.

    python3 tools/translations.py es fr de zh          into English, each named language
    python3 tools/translations.py es-en ru-en          the pairs written out
    python3 tools/translations.py --publish es fr      and publish them: releases, index, commit, push

For each pair it asks Firefox's model store which files make the newest
released model, fetches them into work/translations/<pair>/, checks each
against the sum the store states, writes the recipe
(recipes/translate-<from>-<to>-<n>.json) with a notice beside it, and
builds the piece once so the recipe can name its size and sum. A pair whose
recipe already names the very same files is left as it is.

With --publish every new piece is uploaded as a release (this needs gh,
logged in as the storehouse's owner), the index is written again, and the
recipes and index are committed and pushed.
"""

import gzip
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RECIPES = os.path.join(ROOT, "recipes")
WORK = os.path.join(ROOT, "work", "translations")
STORE = "https://firefox.settings.services.mozilla.com/v1"
COLLECTION = STORE + "/buckets/main/collections/translations-models/records"

NAMES = {
    "ar": "Arabic", "bg": "Bulgarian", "ca": "Catalan", "cs": "Czech", "da": "Danish", "de": "German",
    "el": "Greek", "en": "English", "es": "Spanish", "et": "Estonian", "fa": "Persian", "fi": "Finnish",
    "fr": "French", "he": "Hebrew", "hi": "Hindi", "hr": "Croatian", "hu": "Hungarian", "id": "Indonesian",
    "is": "Icelandic", "it": "Italian", "ja": "Japanese", "ko": "Korean", "lt": "Lithuanian", "lv": "Latvian",
    "nb": "Norwegian Bokmal", "nl": "Dutch", "nn": "Norwegian Nynorsk", "pl": "Polish", "pt": "Portuguese",
    "ro": "Romanian", "ru": "Russian", "sk": "Slovak", "sl": "Slovenian", "sq": "Albanian", "sr": "Serbian",
    "sv": "Swedish", "th": "Thai", "tr": "Turkish", "uk": "Ukrainian", "vi": "Vietnamese", "zh": "Chinese",
}

# the order the files lie in a piece: the model, its shortlist, then the vocabularies
ORDER = {"model": 0, "lex": 1, "vocab": 2, "srcvocab": 2, "trgvocab": 3}


def say(*words):
    print(*words, flush=True)


def fail(why):
    print("stop: " + why, file=sys.stderr)
    sys.exit(1)


def get(url):
    with urllib.request.urlopen(url, timeout=120) as r:
        return r.read()


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def version(r):
    return tuple(int(x) for x in re.findall(r"\d+", r.get("version", "0")))


def channel_only(r):
    """A record held back for a test channel of the browser, not for every copy of it."""
    return re.search(r"channel|nightly|beta|aurora", r.get("filter_expression") or "", re.I) is not None


def choose(records, f, t):
    """
    The files of the newest model for a pair, one record for each kind of file:
    first among records every Firefox receives; failing that, among those that
    only wait for a newer Firefox (a version gate, nothing to us); never one
    kept for a test channel. Returns the records and a word on what was chosen.
    """
    pair = [r for r in records if r.get("fromLang") == f and r.get("toLang") == t]
    if not pair:
        # a language the store names with its script (Chinese as zh-Hans): the simplified script first
        near = [r for r in records if (r.get("fromLang") or "").lower().startswith(f + "-") and r.get("toLang") == t]
        tags = sorted(set(r["fromLang"] for r in near), key=lambda x: ("hans" not in x.lower(), x))
        if tags:
            say("  the store names it", tags[0])
            pair = [r for r in near if r["fromLang"] == tags[0]]
    plain = [r for r in pair if not r.get("variant") and r.get("architecture") in (None, "", "base")]
    pair = plain or pair
    tiers = [
        ("released", [r for r in pair if not r.get("filter_expression") and not re.search(r"[a-z]", r.get("version", ""), re.I)]),
        ("for newer Firefox", [r for r in pair if not channel_only(r) and not re.search(r"[a-z]", r.get("version", ""), re.I)]),
        ("pre-release version", [r for r in pair if not channel_only(r)]),
    ]
    for why, mine in tiers:
        models = [r for r in mine if r.get("fileType") == "model"]
        if not models:
            continue
        top = max(version(r) for r in models)
        best = {}
        for r in mine:
            if version(r) == top and r.get("fileType") in ORDER and r["fileType"] not in best:
                best[r["fileType"]] = r
        return sorted(best.values(), key=lambda r: ORDER[r["fileType"]]), why
    if not pair:
        others = sorted(set(r.get("fromLang", "") + "-" + r.get("toLang", "") for r in records
                            if f in (r.get("fromLang") or "").lower() or f in (r.get("toLang") or "").lower()))
        say("    seen pairs with %s: %s" % (f, ", ".join(others) or "none"))
    for r in pair:
        say("    seen: %s %s, filter %r, architecture %r, variant %r" % (
            r.get("fileType"), r.get("version"), r.get("filter_expression"), r.get("architecture"), r.get("variant")))
    return None, ""


def fetch(base, chosen, where):
    """Each file fetched and checked against the store's sum; one sent packed is unpacked."""
    os.makedirs(where, exist_ok=True)
    out = []
    for r in chosen:
        a = r["attachment"]
        name = a["filename"]
        path = os.path.join(where, name)
        if not (os.path.exists(path) and sha256(path) == a["hash"]):
            say("  fetching", name, "(%d MB)" % (a["size"] // 1000000))
            with open(path + ".tmp", "wb") as f:
                f.write(get(base + a["location"]))
            os.replace(path + ".tmp", path)
            if sha256(path) != a["hash"]:
                os.remove(path)
                fail(name + " is not the file the store names; run again")
        if name.endswith(".gz"):
            plain = path[:-3]
            with gzip.open(path) as src, open(plain, "wb") as dst:
                dst.write(src.read())
            path, name = plain, name[:-3]
        elif name.endswith(".zst"):
            plain = path[:-4]
            if subprocess.run(["zstd", "-qdf", path, "-o", plain]).returncode != 0:
                fail("unpacking %s needs zstd: sudo apt install zstd" % name)
            path, name = plain, name[:-4]
        out.append((r["fileType"], name, path, r.get("version", "")))
    return out


def notice(f, t, ver, files):
    kinds = {"model": "the model", "lex": "its shortlist", "vocab": "its SentencePiece vocabulary",
             "srcvocab": "the source language's SentencePiece vocabulary",
             "trgvocab": "the target language's SentencePiece vocabulary"}
    listed = ", ".join("%s (%s)" % (kinds[k], n) for k, n, _, _ in files)
    return ("Machine translation from %s into %s, run on the phone.\n\n"
            "The model is the %s-to-%s translation model of Firefox\n"
            "Translations by Mozilla (version %s, from the model store Firefox uses),\n"
            "licensed under the Mozilla Public License 2.0 (LICENSE-mpl-2.0.txt).\n"
            "It was trained with the Firefox Translations training pipeline\n"
            "(https://github.com/mozilla/translations) and is run by the Bergamot\n"
            "translator, a fork of Marian NMT.\n\n"
            "Files taken unchanged from Firefox's model store: %s.\n"
            % (NAMES.get(f, f), NAMES.get(t, t), NAMES.get(f, f), NAMES.get(t, t), ver, listed))


def recipe_for(f, t, files):
    """The recipe's name: the one already naming these very files, else the next free number."""
    sums = {n: sha256(p) for _, n, p, _ in files}
    n = 1
    while True:
        name = "translate-%s-%s-%d" % (f, t, n)
        path = os.path.join(RECIPES, name + ".json")
        if not os.path.exists(path):
            return name, False
        with open(path) as fh:
            have = json.load(fh).get("origin", {}).get("files", {})
        if {k: v.get("sha256") for k, v in have.items()} == sums:
            return name, True
        n += 1


def stock(*args):
    p = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "stock.py")] + list(args),
                       capture_output=True, text=True)
    sys.stdout.write(p.stdout)
    if p.returncode != 0:
        sys.stderr.write(p.stderr)
        fail("stock.py " + " ".join(args))
    return p.stdout


def make(f, t, files, where):
    name, same = recipe_for(f, t, files)
    if same:
        say("  already in the storehouse as", name)
        return name, False
    ver = files[0][3]
    r = {
        "name": name,
        "id": "translate-%s-%s" % (f, t),
        "version": int(name.rsplit("-", 1)[1]),
        "kind": "translate",
        "about": ("Machine translation from %s into %s: Firefox Translations model %s, for the Bergamot "
                  "translator: int8 model, shortlist, SentencePiece vocabulary." % (NAMES.get(f, f), NAMES.get(t, t), ver)),
        "license": "MPL-2.0",
        "file": name + ".zip",
        "origin": {"files": {n: {"bytes": os.path.getsize(p), "sha256": sha256(p)} for _, n, p, _ in files}},
        "take": [n for _, n, _, _ in files],
        "add": ["NOTICE.txt"],
        "licenses": ["mpl-2.0.txt"],
        "tier": "light",
        "engine": "bergamot",
        "use": {
            "model": [n for k, n, _, _ in files if k == "model"][0],
            "shortlist": ([n for k, n, _, _ in files if k == "lex"] or [""])[0],
            "vocab": [n for k, n, _, _ in files if k in ("vocab", "srcvocab", "trgvocab")],
        },
    }
    os.makedirs(os.path.join(RECIPES, name), exist_ok=True)
    with open(os.path.join(RECIPES, name, "NOTICE.txt"), "w") as fh:
        fh.write(notice(f, t, ver, files))
    path = os.path.join(RECIPES, name + ".json")
    with open(path, "w") as fh:
        json.dump(r, fh, indent=1)
        fh.write("\n")
    out = stock("build", name, "--from", where)
    m = re.search(r"built \S+ (\d+) bytes ([0-9a-f]{64})", out)
    if not m:
        fail("could not read what the build of %s came to" % name)
    r["expect"] = {"bytes": int(m.group(1)), "sha256": m.group(2)}
    with open(path, "w") as fh:
        json.dump(r, fh, indent=1)
        fh.write("\n")
    say("  recipe", name, r["expect"]["bytes"], "bytes")
    return name, True


def main():
    args = sys.argv[1:]
    publish = "--publish" in args
    args = [a for a in args if a != "--publish"]
    if not args:
        fail("name the languages, e.g.: es fr de zh")
    pairs = [tuple(a.split("-", 1)) if "-" in a else (a, "en") for a in args]
    say("asking the model store")
    base = json.loads(get(STORE + "/"))["capabilities"]["attachments"]["base_url"]
    records = json.loads(get(COLLECTION))["data"]
    made, missing = [], []
    for f, t in pairs:
        say("%s into %s" % (NAMES.get(f, f), NAMES.get(t, t)))
        chosen, why = choose(records, f, t)
        if not chosen:
            say("  the store has no model for this pair that is not kept for a test channel")
            missing.append(f + "-" + t)
            continue
        say("  version", chosen[0].get("version"), "(%s)" % why, ":", ", ".join(r["fileType"] for r in chosen))
        where = os.path.join(WORK, f + t)
        files = fetch(base, chosen, where)
        name, new = make(f, t, files, where)
        if new:
            made.append((name, where))
    if publish:
        for name, where in made:
            stock("upload", name, "--from", where)
        stock("index")
        if made:
            subprocess.run(["git", "-C", ROOT, "add", "recipes", "tools", "index.json"], check=True)
            msg = "Translation models into the storehouse: " + ", ".join(n for n, _ in made)
            subprocess.run(["git", "-C", ROOT, "commit", "-q", "-m", msg], check=True)
            subprocess.run(["git", "-C", ROOT, "push", "-q"], check=True)
            say("pushed")
    say("done: %d new, %d without a model%s" % (len(made), len(missing), (" (" + " ".join(missing) + ")") if missing else ""))


if __name__ == "__main__":
    main()
