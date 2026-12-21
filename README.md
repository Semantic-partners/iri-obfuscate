# iri-obfuscate

Obfuscate the IRIs in your Turtle files, such as ontologies, vocabularies, SHACL shapes or data: every term in your namespaces gets a short, meaningless hash instead of a readable name. The hash is deterministic, so the same IRI always gets the same hash, and one-way: you can't calculate the name back from it.

```text
https://example.org/ontology/shop#Order   →   https://example.org/ontology/shop#npqjbas4tfyqgwxo
```

Why you would want that:

- **Labels and descriptions do the explaining.** The IRI no longer says what a term means, so its label and description have to. Nobody can rely on a well-chosen IRI instead.
- **The IRI is separate from the name.** Data and code refer to an opaque IRI, not to how a term happens to be named. This is the first step towards renaming a term without breaking anything that uses it.
- **The IRI gives nothing away on its own.** IRIs end up in URLs, logs, error messages and data shared with others. A hashed IRI doesn't reveal what a term or record is, such as an unreleased product or a customer name. Only someone with the triples about that IRI can find out.
- **Language free.** No English name is baked into the IRI; labels in every language are equal.

The tool writes obfuscated copies of your files. Labels, comments and everything else stay as they are. The same term always gets the same hash, in every file and in every repository that uses this tool.

## Install

Add it to your project with Poetry:

```bash
poetry add git+https://github.com/Semantic-partners/iri-obfuscate.git#v1
```

Or install it as a standalone tool:

```bash
uv tool install git+https://github.com/Semantic-partners/iri-obfuscate@v1
# or
pipx install git+https://github.com/Semantic-partners/iri-obfuscate@v1
```

Or, from a local clone: `pip install -e path/to/iri-obfuscate`.

## Use it on your machine

Put a `.iri-obfuscate.yml` in your repository (see [Config](#config)) and run:

```bash
iri-obfuscate write     # create or update the obfuscated copies
iri-obfuscate check     # are the obfuscated copies up to date? changes nothing
```

Both commands take `--config path/to/config.yml` if your config is not in the current folder.

`check` exits with `0` when everything is up to date, `1` when something needs regenerating (it lists the files), and `2` when something is wrong, such as a bad config, broken Turtle or a hash collision.

## Use it in GitHub Actions

Add `.github/workflows/obfuscate.yml`:

```yaml
name: Obfuscate ontologies
on:
  pull_request:
  push:
    branches: [main]
concurrency:
  group: obfuscate-${{ github.head_ref || github.ref }}
  cancel-in-progress: true
jobs:
  obfuscate:
    runs-on: ubuntu-latest
    permissions:
      contents: write
      statuses: write
    steps:
      - uses: actions/checkout@v5
      - uses: Semantic-partners/iri-obfuscate@v1
```

`statuses: write` lets the action mark its own commit as checked, so the pull request isn't left waiting.

What happens:

- **On a pull request**, the action regenerates the obfuscated files and commits them to the pull request's branch. Reviewers see the change to the ontology and its obfuscated copy side by side. Pull before you push again, because your branch now has one extra commit.
- **On `main`**, it only checks that the obfuscated files are up to date. It never pushes to `main`.
- **On a pull request from a fork**, it only checks, because it can't push to someone else's fork. Run `iri-obfuscate write` yourself and commit the result. The same goes for `pull_request_target` events.
- The action sets up Python 3.12 with `actions/setup-python`. Later steps in the same job use that Python too.

Inputs, all optional:

| Input | Default | What it does |
|---|---|---|
| `mode` | `auto` | `auto` regenerates and commits on pull requests from this repository and checks everywhere else. `check` or `write` forces one of them. |
| `commit` | `true` | Commit and push the regenerated files. Set to `false` to add your own steps, for example to commit together with other generated files. |
| `commit-message` | `chore(obfuscation): regenerate obfuscated ontologies [skip ci]` | Message of that commit. |
| `config` | `.iri-obfuscate.yml` | Where the config file is. |

## Config

```yaml
# .iri-obfuscate.yml
source-root: ontologies/approved       # where your ontologies are
output-root: ontologies/published      # where the obfuscated copies go
namespaces:                            # the namespaces whose terms get hashed
  - https://example.org/ontology/shop#
  - https://example.org/ontology/shop-extra#
include:                               # optional: which files, relative to source-root
  - "**/*.ttl"                         #   this is the default: every .ttl file
keep:                                  # optional: IRIs that must stay readable
  - https://example.org/ontology/shop#LegacyThing
output-suffix: _obfuscated             # optional, this is the default
```

- Paths are relative to the config file.
- The output keeps the folder structure of the source: `ontologies/approved/shop/shop.ttl` becomes `ontologies/published/shop/shop_obfuscated.ttl`.
- Outputs whose source no longer exists are removed. Only files ending in `<output-suffix>.ttl` inside `output-root` are ever touched.

**Important:** list every namespace whose terms should be hashed, including other teams' namespaces you refer to. A namespace you forget is simply left readable. Check the output, and add it when you notice.

A complete example is in [`examples/`](examples/).

## What gets hashed and what doesn't

| | |
|---|---|
| Hashed | Every IRI that starts with one of your `namespaces`, wherever it appears: classes, properties, shapes, individuals, concepts |
| Left&nbsp;readable | The ontology IRI, version IRIs and imported IRIs (`owl:versionIRI`, `owl:imports`, `owl:priorVersion`, `owl:backwardCompatibleWith`, `owl:incompatibleWith`) |
| Left&nbsp;readable | An IRI that is exactly one of your namespaces, such as `https://example.org/ontology/shop#` |
| Left&nbsp;readable | IRIs in your `keep` list |
| Left&nbsp;readable | Every IRI outside your `namespaces`, such as `owl:`, `rdfs:` or `sh:` terms |
| Left&nbsp;as&nbsp;is | Labels, comments and all other text values. If a text value contains one of your term IRIs, you get a warning: that IRI won't match the hashed one. |
| Left&nbsp;as&nbsp;is | IRIs that already look like a hash (exactly 16 characters from `a–z` and `2–7`), so running the tool on its own output changes nothing. A readable name of exactly that shape, such as `deliveryschedule`, would also stay readable. Names with capitals, other digits or another length are never affected. |

## Design choices

- **Exact namespaces, no auto-detection.** You can always see exactly what gets hashed.
- **One hashing rule for everyone, not configurable.** Teams refer to each other's terms, so a term must get the same hash in every repository.
- **Only the part after the namespace is hashed.** If a namespace moves, for example to another domain, the hashes stay the same. The other side: the same name gets the same 16 characters in every namespace, so `shop#Order` and `shop-extra#Order` both end in `npqjbas4tfyqgwxo`.
- **Ontology, version and import IRIs stay readable**, so you can still see which ontology and version a file is, and what it imports.
- **Only Turtle**, in and out. Comments and layout of the source are not kept in the output, which is a generated file and should not be edited by hand.

## Hashing algorithm

### Why 16 characters of base32

- **Only safe characters.** A hash only uses lowercase `a–z` and the digits `2–7`: no capitals, no `-`, `_`, `+`, `/` or `=`. It never needs escaping in an IRI, a file name or a Turtle name like `shop:npqjbas4tfyqgwxo`, and there are no `0`/`O` or `1`/`l` mix-ups. Base64 would be two characters shorter, but needs capitals and `-` and `_`.
- **Short, and still no collisions in practice.** Even with 100 million terms in a single namespace, the chance of two of them getting the same hash is about 1 in 240 million. The tool stops if a collision ever happens.
- **Namespaces never collide with each other.** The namespace stays part of the IRI, so only terms in the same namespace could ever get the same hash.

The chance that any two terms in one namespace get the same hash, for different encodings and lengths:

| Encoding | Characters | Bits | 10,000 terms | 1 million terms | 10 million terms | 100 million terms |
|---|---|---|---|---|---|---|
| hex | 12 | 48 | 1 in 5.6 million | 1 in 560 | 16% | certain |
| hex | 16 | 64 | 1 in 370 billion | 1 in 37 million | 1 in 370,000 | 1 in 3,700 |
| base32 | 12 | 60 | 1 in 23 billion | 1 in 2.3 million | 1 in 23,000 | 1 in 230 |
| **base32** | **16** | **80** | **negligible** | **negligible** | **1 in 24 billion** | **1 in 240 million** |
| base64 | 14 | 84 | negligible | negligible | 1 in 390 billion | 1 in 3.9 billion |

Negligible means less than 1 in a trillion. Base64 is shorter, but uses capitals and `+` and `/`, which aren't safe in IRIs and URLs (its URL-safe variant uses `-` and `_` instead).

### How the hashes are made

This is the full rule. Any other implementation, such as an ETL that hashes instance data, must follow it exactly to get the same IRIs.

1. Find the **longest** namespace in the list that the IRI starts with. If there is none, the IRI stays as it is.
2. Take the rest of the IRI after the namespace. If it is empty, or already exactly 16 characters from `a–z` and `2–7`, the IRI stays as it is.
3. Take the SHA-256 of the UTF-8 bytes of that rest, exactly as it is.
4. Keep the first 10 bytes (80 bits) of the hash and write them in base32 (RFC 4648), in lowercase: exactly 16 characters, no padding. The new IRI is the namespace followed by those 16 characters.

For example, with the namespace `https://example.org/data/shop/`:

```text
https://example.org/data/shop/order/A-1001
└──────── namespace ─────────┘└─ hashed ─┘
```

More examples, using the namespaces `https://example.org/ontology/shop#` and `https://example.org/data/shop/`. The new IRI is the namespace followed by the hash.

| IRI | Hashed&nbsp;part | Hash |
|---|---|---|
| `https://example.org/ontology/shop#Order` | `Order` | `npqjbas4tfyqgwxo` |
| `https://example.org/data/shop/order/A-1001` | `order/A-1001` | `iaan5usvp7daismv` |
| `https://example.org/data/shop/order#A-1001` | `order#A-1001` | `pfgdkmxtot76mav7` |
| `https://example.org/data/shop/order/A-1001/v2` | `order/A-1001/v2` | `vn7zppz6kajbqbmq` |
| `https://example.org/data/shop/A-1001` | `A-1001` | `bmjtnwpsvuu27tii` |

In Python:

```python
import base64
import hashlib

namespace = "https://example.org/data/shop/"
iri = "https://example.org/data/shop/order/A-1001"

hashed_part = iri[len(namespace):]  # "order/A-1001"
digest = hashlib.sha256(hashed_part.encode("utf-8")).digest()
first_10_bytes = digest[:10]
local = base64.b32encode(first_10_bytes).decode("ascii").lower()

assert namespace + local == "https://example.org/data/shop/iaan5usvp7daismv"
```

See [`examples/hashing/`](examples/hashing/) for the same rule implemented in [Java](examples/hashing/java/IriObfuscate.java) and [C#](examples/hashing/dotnet/IriObfuscate.cs). Both are tested against [`test-vectors.yml`](test-vectors.yml), which has all the examples, including the cases that stay unchanged. Use it to test your own implementation too.

## Development

Development uses [Poetry](https://python-poetry.org/). It puts a virtual environment in `.venv`.

```bash
poetry install                         # the tool and its test dependencies
poetry run pytest -q                   # fast tests
poetry run pytest -m act               # runs the action end to end with act and Docker (slow)
IRI_OBFUSCATE_LOCAL_REPOS=path/to/clones poetry run pytest -m local
                                       # compares with older obfuscation scripts on local clones;
                                       # needs a local-validation/cases.yml (not in git)
```

## License

MIT. See [LICENSE](LICENSE).
