---
name: provider
description: Add, fix or health-check a magnet provider (scraper) for script.flix.magneto by editing resources/providers.json. Use when asked to add, support or create a scraper/provider/site, when a provider returns no or wrong results or broke after a site change, or to check which providers still work.
---

# Provider (scraper) workflow

Providers are pure data in `resources/providers.json` (gitignored, local to the user). Adding or fixing one should
not need Python changes. If a site truly can't be expressed, stop and explain why instead of patching the engine
for one site.

Read [reference.md](reference.md) before writing XPaths or formatter strings: the XPath dialect is a small
ElementTree subset, and the engine has a few failure modes that silently produce zero results.

Run everything from the repository root with the venv (`venv/bin/python`; see CLAUDE.md for the one-time setup).
Below, `PT` stands for `venv/bin/python provider_test.py` and `LOCATE` for
`venv/bin/python .agents/skills/provider/scripts/locate.py`.

## Rules

- **Never commit** `resources/providers.json`, `resources/provider_icons/`, `.samples/`, or a `resources/settings.xml`
  that lists providers. When done, leave them for the user to review.
- **Don't flood the context with pages.** Save each page once with `PT fetch URL -o .samples/<id>/<name>.<ext>`
  (`fetch` and `generate-settings` write files, so they ask for permission), then
  use `LOCATE`, `PT xpath` against the file, `PT json2xml FILE | head`, or `grep -o '.\{0,80\}TEXT.\{0,80\}'`.
  Never `cat` a whole page.
- Be gentle with sites: work on saved samples, and only hit the live site to fetch new samples or for the final
  `parse` checks.
- Speed is a feature: every extra page (pagination, additional parsers) costs requests on every search. See
  "Choosing the cheapest shape" in reference.md.

## Mode: add a provider

1. **Identify.** Get the site URL and a display name. The provider id is the name lower-cased with spaces replaced by
   `.` (e.g. `My Site` becomes `my.site`). Make sure `resources/providers.json` exists (create it as `[]` if missing).
2. **Find the best source.** Prefer, in this order: a JSON API, an RSS/XML feed, then the HTML search page. Look for
   these in the search page source (`grep -o 'https\?://[^"]*\(api\|rss\|json\)[^"]*'`) and in the site's docs.
   Work out the search URL template by searching a known title (e.g. `big buck bunny`) and noting how the query is
   encoded (`/search/big+buck+bunny/`, `?q=big%20buck%20bunny`, ...).
3. **Save samples.** Save the search results page, plus one detail page if the listing has no magnet:
   `PT fetch "<url>" -o .samples/<id>/search.html`. If the response is a Cloudflare/JS challenge, a captcha, or an
   empty shell that is filled in by JavaScript, stop: the engine only does plain HTTP GETs. Report this to the user.
4. **Locate the fields.** Use `LOCATE FILE "<visible title>" -a` (add `-t json`/`-t xml` as needed), then
   `LOCATE FILE "magnet:"`, and do the same for seeds and size values seen on the page. From the paths, choose:
   - `rows`: the repeated element of a single result. It must match **only** result rows (see reference.md,
     "Silent failures"). Prefer stable anchors (`[@class='...']`, `[@id='...']`) over long positional paths.
   - `data`: paths relative to a row, ending in `/text()`, `/@attr` or `/tail()`.
   Check them on the sample: `PT xpath --rows "<rows>" "<data path>" .samples/<id>/search.html` (add `--json`/`--xml`).
5. **Magnet.** If the listing has a magnet, use it directly. If it only has an info hash, build the magnet with
   `mutate` (reference.md). Otherwise add an `additional_parsers` entry that opens the detail page (`"url":
   "{detail_url}"`) and reads the magnet there. Check its XPath on a saved detail page.
6. **Write the entry** into `resources/providers.json`: `name`, `base_url`, `results_parser` (`url`, `type` when not
   html, `rows`, `data`, and `mutate` if needed), `additional_parsers` if needed, all four `keywords`, and optional
   `attributes` (`color` as `AARRGGBB`; `icon` as `provider_icons/<file>`, only if the user provides an icon). Start
   from the skeleton in reference.md. Keep the file's existing formatting and the other providers untouched.
7. **Register and verify.** Run `PT generate-settings`. It rewrites the tracked `resources/settings.xml`, so never
   commit that. Then run `PT verify`, which must report the file as valid with no ERROR lines for this provider.
8. **Smoke test against the live site** (`-i <id>` limits it to this provider):
   ```shell
   PT parse query   -i <id> --json "big buck bunny" | jq '.[] | {id, count, invalid_magnets, missing}'
   PT parse movie   -i <id> --json --title "Big Buck Bunny" --year 2008 --tmdb-id 10378 | jq '.[] | {count, invalid_magnets, missing}'
   PT parse episode -i <id> --json --title "Friends" --season 1 --episode 1 --tmdb-id 1668 | jq '.[] | {count, invalid_magnets, missing}'
   ```
   If the site doesn't carry that kind of content (e.g. TV only), use a title it does carry. Acceptance criteria:
   `count > 0`, `invalid_magnets == 0`, and `missing.title == 0` and `missing.magnet == 0` (a single `null` title or
   magnet crashes the whole Kodi search). `seeds`, `leeches` and `size` should be present whenever the site shows
   them. Spot-check a few titles with `jq '.[0].results[:3]'` to confirm they match the query.
9. **Report** to the user: the entry you added, the smoke test numbers, which optional fields are missing and why,
   and any trade-offs (pagination, additional parsers). Don't commit.

## Mode: fix a provider

1. Reproduce: `PT parse query -i <id> --json "big buck bunny"`, plus stderr (drop `2>/dev/null` and add `-v`). Classify:
   - HTTP error or redirect to another domain: `base_url` or `url` changed.
   - `count == 0` with no error: the search URL or `rows` no longer matches.
   - A "Failed running scraper" error: a data path broke for some row (see "Silent failures").
   - Wrong or missing fields: a data path or `mutate` broke.
   - A challenge page or JS-only content: can't be fixed with the engine. Tell the user, and suggest disabling the
     provider.
2. Save fresh samples to `.samples/<id>/`, re-locate only the broken fields with `LOCATE`/`PT xpath`, and make the
   **smallest** change to the entry. Keep anchors stable.
3. Re-run step 7 and step 8 of "add", and report what changed on the site and in the entry.

## Mode: health check

Check the providers **one at a time**. Running them all in one `parse` can hang forever (see "Known issue (pool
deadlock)" in CLAUDE.md). Pick a popular query:

```shell
ids=$(venv/bin/python -c "from lib.scraper import Scraper as S; print(*[s.id for s in S.get_scrapers('resources/providers.json')])")
for id in $ids; do
  timeout 60 venv/bin/python provider_test.py parse query --json -i "$id" "big buck bunny" 2>/dev/null |
    jq -rs --arg id "$id" '(.[0] // [])[0] | if . then [.id, .count, .invalid_magnets, .missing.seeds, .missing.size]
      else [$id, "FAILED"] end | @tsv'
done
```

The columns are id, results, invalid magnets, results without seeds and results without size. `FAILED` means an error or
a timeout: rerun that provider with `-i <id> -v` to see why. Report a table of the providers that failed, have zero
results or invalid magnets, or miss fields, and offer to fix them one at a time with the fix mode.
