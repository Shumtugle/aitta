# aitta

A storehouse for heavy pieces that apps fetch instead of carrying: speech
recognizers, voices, dictionaries, language models.

Each piece lives as the files of one release, tagged with its name and
version (`hear-ru-1`). A tag is never reused: a new version is a new tag, so an
address that worked once keeps working. Files above 2 GiB are cut into
numbered parts; joined in order, they are the very file the sum names.

`index.json` lists every piece: its id, version, kind, size, SHA-256, licence,
how to unpack it, and where to get it, first source first. A piece kept as it
came (a model file) also names its origin as a second source.

## Pieces

| tag | what | licence |
|---|---|---|
| `hear-ru-1` | small streaming speech recognizer for Russian | Apache-2.0 |
| `voice-ru-1` | speech model for Russian (text to speech) | CC-BY-4.0 |
| `stress-ru-1` | large Russian stress list | CC-BY-SA-4.0, Apache-2.0, MIT |
| `lang-ru-1` | Russian reading lists: yo, stress, words spelled alike, stress network (on the shelf) | CC-BY-SA-4.0, Apache-2.0, MIT |
| `voice-en-1` | speech model for English, beside `voice-ru-1`'s encoder and decoder (on the shelf, three parts) | CC-BY-4.0 |
| `llm-engine-1` | engine for local language models (GGUF), Android arm64 libraries (on the shelf) | MIT |
| `llm-e2b-1` | Gemma 4 E2B instruct, Q4_K_M (two parts) | Apache-2.0 |
| `llm-e2b-vision-1` | image projector for Gemma 4 E2B, F16 | Apache-2.0 |
| `llm-e2b-draft-1` | draft model for Gemma 4 E2B, optional | Apache-2.0 |
| `llm-qwen-1` | Qwen3 1.7B, UD-Q4_K_XL | Apache-2.0 |
| `llm-e4b-1` | Gemma 4 E4B with refusals removed, Q5_K_P: linked, not copied | see origin |
| `llm-e4b-vision-1` | image projector for it, F16: linked, not copied | see origin |
| `piano-light-1` | grand piano for MIDI, 8 velocity layers, packed without loss | CC-BY-3.0 |
| `classic-midi-1` | classical piano library: 1276 live competition performances as MIDI, with a catalogue (on the shelf, two parts); made by `tools/library.py` | CC-BY-NC-SA-4.0 |
| `catalog-feeds-3` | news lists by rubric: 249 rubrics, 12182 lists, made by `tools/catalog.py` (on the shelf) | MIT |
| `translate-en-ru-1` | machine translation from English into Russian, ONNX, 8-bit (on the shelf, three parts) | CC-BY-4.0 |
| `translate-en-ru-2` | machine translation from English into Russian for the Bergamot translator (Firefox Translations model 2.1), on the shelf | MPL-2.0 |
| `translate-fi-en-1` | machine translation from Finnish into English for the Bergamot translator (Firefox Translations model 2.0), on the shelf; with `translate-en-ru` it reaches Russian | MPL-2.0 |

Origins, authors and changes are in `recipes/` and, for packed pieces, in
each piece's `NOTICE.txt`. Model files are kept exactly as their authors
published them; `tier` in `index.json` (light, medium, heavy) says how much
phone a model wants, and `group` ties a model to its vision and draft files.

## Building

Every piece is built from its recipe (`recipes/<tag>.json`): the origin is
fetched and checked against its sum, the listed files are taken from it, our
own small files from `recipes/<tag>/` are added, and the result is stored in a
zip without compression and with fixed dates. The same recipe gives the same
bytes on any machine, so the recipe carries the expected size and sum, and a
build that comes out different is refused.

```
python3 tools/stock.py list
python3 tools/stock.py build hear-ru-1     # build and check, nothing leaves the machine
python3 tools/stock.py upload hear-ru-1    # also publish what the release lacks (gh, logged in)
python3 tools/stock.py check hear-ru-1     # download what is published and check every sum
python3 tools/stock.py shelve lang-ru-1    # build, check, lay it on the shelf (shelf/, into git)
python3 tools/stock.py index               # write index.json from the recipes
```

The shelf is the second way in: a piece kept in this repository itself,
under `shelf/<tag>/`, cut into parts below git's file limit, with their sums
in `SUMS.txt`. The index names the shelf first and the release after it, so
a phone finds the piece either way. A shelved piece can still be published
as a release later with `upload`; nothing else changes.

Translation models come straight from Firefox's model store, a recipe
written for each:

```sh
python3 tools/translations.py es fr de zh              # into English: fetch, check, write recipes, build
python3 tools/translations.py --publish es fr de zh    # and publish, index, commit, push
```

The catalogue of news lists by rubric (`catalog-feeds`) is made from the
community-curated lists of Kagi News (MIT); its format is described in
`tools/catalog.py`. Lists of the domains in `recipes/catalog-left-out.txt`
(publishers the EU has forbidden to spread) and of their subdomains are never
taken, whatever a newer origin holds:

```sh
python3 tools/catalog.py --shelve <checkout of kagisearch/kite-public>    # new version only if it changed
```

Versions 1 and 2 of the catalogue were taken down: they still carried such lists.
Their numbers are not used again.

A recipe of a translation piece also says which of its files is the model,
the shortlist and the vocabularies (`use`); the index carries that along.

Python 3 only; uploading also needs the `gh` tool. Work files go to `./work`.

## Licence

The tools are GPL-3.0. Each piece keeps its own licence, stated in
`index.json` and shipped inside the piece.
