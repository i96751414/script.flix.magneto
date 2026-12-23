# script.flix.magneto

Kodi addon: a magnet provider for [Flix](https://github.com/i96751414/plugin.video.flix) that plays through
[Torrest](https://github.com/i96751414/plugin.video.torrest). A single generic scraper engine is driven by declarative
provider definitions (`resources/providers.json`). Design goals: **very fast**, **small and clean**, and **adding or
fixing a scraper should only mean editing JSON**, not Python.

## Layout

- `main.py`: Kodi entry point; registers `MagnetoProvider`.
- `lib/provider.py`: Kodi glue. Flix search methods → `perform_search` → merge results by info hash → sort by
  `Result.get_factor` (seeds, leeches, resolution) → `include_result` (user filter settings) → `ProviderResult`s.
- `lib/scraper.py`: the engine. `Scraper.from_data` builds a `ResultsParser` (search page plus optional pagination,
  `next_page_url_type` `xpath`|`static`) and `AdditionalParser`s (per-result follow-up pages, run on the thread pool).
  `ScraperRunner` runs all scrapers on one `ThreadPoolExecutor` and one shared `requests.Session`.
- `lib/parsers.py`: `HTMLParser` / `XMLParser` / `JSONParser` on top of ElementTree. JSON is converted to XML first
  (lists become `<item>` elements; invalid tag characters are stripped).
- `lib/formatter.py`: `ExtendedFormatter`, used for urls, `keywords` and `mutate`. Conversions `!u !l !A !b`,
  formats `:q`/`:q<char>`, and whitelisted calls `replace/split/get` (constant arguments only).
- `lib/filters.py`: regexes that detect resolution, release type, codecs and scene tags from titles.
- `lib/utils.py`: `Magnet` parsing (info hash), `Title` (alternative titles via `{title.<cc>}`), and Kodi label helpers.
- `provider_test.py`: CLI to build and debug providers outside Kodi. Commands: `verify`, `fetch`, `xpath`,
  `json2xml`, `parse`, `generate-settings`.
- `resources/providers.schema.json`: JSON schema for `providers.json`. `docs/`: user docs for all of the above.
- `tests/`: offline pytest suite. `.agents/skills/`: agent skills (`.claude/skills` is a symlink to it).

## Commands

```shell
python3 -m venv venv && venv/bin/pip install -r requirements.txt flake8 pytest   # one-time setup
venv/bin/flake8                     # lint (max line length 120, see setup.cfg)
venv/bin/pytest                     # offline unit tests (tests/), well under a second
venv/bin/python provider_test.py verify
venv/bin/python provider_test.py parse query --json -i <provider.id> "big buck bunny"
```

CI (`.github/workflows/build.yml`) runs flake8 and pytest on Python 3.8 and 3.14, and pytest on Python 2.7 (in Docker,
with the minimum dependency versions from `addon.xml`).

## Hard constraints

- **Python 2 and 3 compatibility in `lib/` and `main.py`** (Kodi 18 runs Python 2): no f-strings, no annotations
  (use `# type:` comments), no `nonlocal`, no keyword-only args. Classes inherit from `object` and call
  `super(Cls, self)`. Use the existing `try/except ImportError` pattern for moved stdlib imports.
  `provider_test.py` and `tests/test_provider_test.py` are Python 3 only. The other tests also run on Python 2.7.
- **Only `main.py` and `lib/provider.py` may import Kodi modules** (`xbmc*`, `flix`). Everything else must import
  without Kodi, so `provider_test.py` and the tests keep working.
- **No new runtime dependencies** unless a Kodi `script.module.*` exists for it and it is added to `addon.xml`
  `<requires>`. `requirements.txt` is for local tooling only (the Kodi modules plus `jsonschema`).
- **Performance**: all HTTP goes through the shared session passed in by the caller (never `requests.get` in `lib/`),
  every request uses the scraper timeout, and per-result work goes through the pool (`_run`). Avoid per-result
  regex compilation or re-parsing. A failure in one scraper or one additional page must never fail the whole search
  (`safe_call`, `ScraperRunner._run_scrapers`).
- **Never wait on the pool from a pool thread**: scrapers run on the pool and submit their additional-parser work to
  that same pool. `_run` is safe because the caller executes the tasks that haven't started yet. A plain `pool.map` or
  `future.result()` there hangs the search once every worker is waiting.
- **XPath is ElementTree's subset**, not full XPath: no `//` at the start (use `.//`), no functions such as
  `contains()`, and predicates are limited to `[n]`, `[last()]`, `[tag]`, `[@a]`, `[@a='v']` and `[tag='v']`.
  Data paths must end in `/@attr`, `/text()` or `/tail()`. `a/../b` is a custom parent step (find `a`, go to its
  parent, then find `b`).

## Providers are user data

`resources/providers.json` and `resources/provider_icons/` are **gitignored** (users bring their own), and so is
`.samples/` (saved pages for offline xpath work). `resources/settings.xml` is tracked with an **empty** providers
category; `provider_test.py generate-settings` rewrites it with the local providers. **Never stage or
commit `providers.json`, provider icons, or a `settings.xml` that lists providers** (a test fails if such a
`settings.xml` is staged). A locally modified `settings.xml` is normal; don't revert it without asking, since that
unregisters the user's providers.
To add or fix a provider, use the `provider` skill.

## Keeping things in sync

- Schema or provider-field changes: update `resources/providers.schema.json`, `docs/provider_definition.md`, and
  `docs/examples.md` if relevant.
- Formatter conversions/formats/functions: update the tables in `docs/provider_definition.md`.
- `provider_test.py` commands or flags: update `docs/provider_test.md`.
- New filter values (`lib/filters.py`): the order is significant (later = higher factor), and the Resolutions and
  Release Types settings are generated from them. Regenerate `resources/settings.xml` with an empty providers file
  and add `include_*` handling if needed.
- New user-facing strings: `resources/language/*/strings.po` (en_gb, pt_pt, pt_br).

## Conventions

- Every behaviour change comes with a pytest test in `tests/`. Tests are offline: use `FakeSession` and the Kodi
  stubs from `tests/conftest.py`, and never hit the network.
- Keep changes minimal and in the existing style. Use the stdlib `logging` module (Kodi's logger is installed by
  `set_logger()` in `main.py`).
- Release: bump `version` and add or update `<news>` in `addon.xml` (metadata extension), then push a
  `v<version>` tag. CI creates the GitHub release from `<news>`.
