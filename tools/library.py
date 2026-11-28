#!/usr/bin/env python3
"""
Prepares the classical library piece from a folder of the live piano
recordings data set (MIDI only): every performance under a short flat name,
the original bytes untouched, and a catalogue beside them.

    python3 tools/library.py SOURCE_DIR OUT_DIR

SOURCE_DIR holds the data set's CSV and its year folders of MIDI files.
OUT_DIR receives m0001.mid ... and catalog.tsv, ready for
"stock.py shelve classic-midi-1 --from OUT_DIR".

The catalogue, one performance per line, tab-separated:
file, composer, composer (Russian), arranger, arranger (Russian), title,
title (Russian, empty when not every word of it is known), year, seconds,
original path. Names and words in Russian come from the recipe's own lists.
"""
import csv
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RECIPE = os.path.join(HERE, "..", "recipes", "classic-midi-1")

NOTES = {"C": 0, "D": 1, "E": 2, "F": 3, "G": 4, "A": 5, "B": 6}
MARKS = {"bwv", "d", "k", "kv", "hob", "woo", "s", "l", "hwv", "r", "op", "opus", "no", "nos", "wtc",
         "xvi", "i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x", "xi", "xii", "st", "nd", "rd", "th"}
# Tempo and character marks stay in Italian, as printed music has them.
ITALIAN = {"allegro", "andante", "adagio", "largo", "presto", "lento", "vivace", "moderato", "con", "brio", "molto",
           "e", "ma", "non", "troppo", "assai", "sostenuto", "cantabile", "grave", "quasi", "scherzando", "maestoso",
           "agitato", "appassionato", "espressivo", "giocoso", "allegretto", "andantino", "larghetto", "prestissimo",
           "vivo", "spiritoso", "mosso", "poco", "più", "meno", "tempo", "di", "minuetto", "menuetto", "trio",
           "finale", "rondo", "scherzo", "tema", "aria", "fuga", "variazioni", "risoluto", "energico", "tranquillo"}


def table(name):
    out = []
    with open(os.path.join(RECIPE, name), encoding="utf-8") as f:
        for line in f:
            if line.startswith("#") or not line.strip():
                continue
            a, b = line.rstrip("\n").split("\t")
            out.append((a, b))
    return out


NAMES = dict(table("names-ru.tsv"))
WORDS = sorted(table("words-ru.tsv"), key=lambda p: -len(p[0]))
RU_NOTES = table("notes-ru.tsv")


def key_ru(m):
    note, acc, mode = m.group(1), (m.group(2) or "").lower(), m.group(3).lower()
    name = dict(RU_NOTES)[note]
    if acc in ("flat", "b"):
        name += dict(RU_NOTES)["flat"]
    elif acc in ("sharp", "#"):
        name += dict(RU_NOTES)["sharp"]
    return "\x01" + name + " " + dict(RU_NOTES)[mode] + "\x02"


def title_ru(title):
    """The title in Russian, or empty when a word of it is not known."""
    t = re.sub(r"\b([A-G])b\b", r"\1-flat", title)
    t = re.sub(r"\bMin\.", "Minor", t)
    t = re.sub(r"\bMaj\.", "Major", t)
    t = re.sub(r"\bSon\.", "Sonata", t)
    t = re.sub(r"\b(?:in )?([A-G])(?:[- ](flat|sharp|Flat|Sharp))? (Major|Minor|major|minor)\b", key_ru, t)
    for en, ru in WORDS:
        t = re.sub(r"(?<![\w'])" + re.escape(en) + r"(?![\w'])", "\x01" + ru + "\x02", t, flags=re.I)
    t = re.sub(r"\bOpus\b|\bOp\b", "op", t)
    t = re.sub(r"\bNos?\.", "№", t)
    t = re.sub(r"\bWTC\b", "\x01" + dict(RU_NOTES)["WTC"] + "\x02", t)
    # A nickname in quotes already carries its own.
    t = re.sub(r'"(\x01\u00ab[^\x02]*\u00bb\x02)"', r"\1", t)
    t = re.sub(r'"([^"]*)"', "\u00ab\\1\u00bb", t)
    # What is left outside the translated parts must be marks, numbers and signs only.
    rest = re.sub(r"\x01[^\x02]*\x02", " ", t)
    for w in re.findall(r"[^\W\d_]+", rest):
        if w.lower() not in MARKS and w.lower() not in ITALIAN and w != "op" and not (w.isupper() and len(w) >= 3):
            return ""
    t = t.replace("\x01", "").replace("\x02", "")
    t = re.sub(r"\s+", " ", t).strip()
    return t[0].upper() + t[1:] if t else t


def main():
    src, out = sys.argv[1], sys.argv[2]
    rows = list(csv.DictReader(open(os.path.join(src, "maestro-v3.0.0.csv"), encoding="utf-8")))
    rows.sort(key=lambda r: (r["canonical_composer"], r["canonical_title"], r["year"], r["midi_filename"]))
    os.makedirs(out, exist_ok=True)
    known = 0
    with open(os.path.join(out, "catalog.tsv"), "w", encoding="utf-8") as cat:
        cat.write("file\tcomposer\tcomposer_ru\tarranger\tarranger_ru\ttitle\ttitle_ru\tyear\tseconds\toriginal\n")
        for i, r in enumerate(rows, 1):
            name = "m%04d.mid" % i
            shutil.copyfile(os.path.join(src, r["midi_filename"]), os.path.join(out, name))
            people = [p.strip() for p in r["canonical_composer"].split("/")]
            composer, arranger = people[0], ", ".join(people[1:])
            ru = title_ru(r["canonical_title"])
            known += bool(ru)
            cat.write("\t".join([name, composer, NAMES[composer], arranger,
                                 ", ".join(NAMES[p] for p in people[1:]), r["canonical_title"], ru, r["year"],
                                 str(round(float(r["duration"]), 1)), r["midi_filename"]]) + "\n")
    print("%d performances, %d titles in Russian" % (len(rows), known))


if __name__ == "__main__":
    main()
