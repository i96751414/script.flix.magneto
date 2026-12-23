# Provider reference

A short version of `docs/provider_definition.md`, `docs/examples.md` and `resources/providers.schema.json`, plus
engine behaviour that isn't documented elsewhere. The schema is the source of truth for fields.

## Skeleton

```json
{
  "name": "My Site",
  "base_url": "https://mysite.example",
  "results_parser": {
    "url": "/search/{query:q+}/",
    "rows": ".//table[@class='results']/tbody/tr",
    "data": {
      "title": "td[1]/a/text()",
      "magnet": "td[2]/a[1]/@href",
      "seeds": "td[3]/text()",
      "leeches": "td[4]/text()",
      "size": "td[5]/text()"
    }
  },
  "keywords": {
    "movie": "{title} {year}",
    "show": "{title}",
    "season": "{title} S{season:02}",
    "episode": "{title} S{season:02}E{episode:02}"
  },
  "attributes": {"color": "FF539A02"}
}
```

`results_parser` fields: `url`, `rows` and `data` are required. `type` is `html` (default), `json` or `xml`. Optional:
`mutate`, and pagination with `next_page_url`, `next_page_url_type` (`xpath` by default, or `static`) and
`total_pages` (default 1). Each `additional_parsers[]` entry has `url` and `data`, plus optional `type`, `rows` and
`mutate`.

## How a search runs (what each string is formatted with)

1. A keyword is formatted with the media fields (`{title}`, `{title.<cc>}`, `{tmdb_id}`, `{year}`, `{season}`,
   `{episode}`), and the result's whitespace is collapsed. A missing year becomes `""`.
2. `results_parser.url` is formatted with **only** `{query}`, then joined with `base_url`.
3. Each row's `data` XPaths are evaluated, then `mutate` is applied in order. Each mutate value is formatted with
   all of the row's fields. A row that fails is skipped, but if every row fails, so does the page.
4. Pagination (`total_pages` > 1 and `next_page_url` set):
   - `xpath`: the next page link is read from the current page and resolved against that page's final URL.
   - `static`: `next_page_url` is formatted with `{query}` and `{page}` (the page number to fetch, starting at 2).
   It stops at an empty page, a missing next link, an already visited URL, or after `total_pages`. An error on
   the first page fails the provider. An error on a later page only stops there, keeping the previous results.
5. `additional_parsers` run in order, one request per result. Their `url` is formatted with the result's fields and
   joined with **`base_url`**, not with the listing page's URL.
   - Without `rows`, the result gets the new `data` fields.
   - With `rows`, the result is replaced by one copy per matched row.
   A failure drops only that result.
6. In Kodi, results from all providers are merged by info hash (seeds and leeches are averaged, missing fields are
   filled in), then sorted by seeds, leeches and resolution. The resolution and release type are read from `title`.

## XPath dialect (ElementTree)

- Paths are relative to the row (or to the document root for `rows` and `next_page_url`). Start a search with
  `.//`; a leading `//` or `/` is an error.
- Supported steps: `tag`, `*`, `.`, `//`, `..` (custom, see below).
- Supported predicates: `[1]` (1-based, among siblings **with the same tag**), `[last()]`, `[last()-1]`, `[@a]`,
  `[@a='v']`, `[tag]`, `[tag='text']`. `[.='text']` works on Python 3 only, so it breaks on Kodi 18.
- **Not supported:** `contains()`, `starts-with()`, `or`/`and`, `text()` inside predicates, a `[@class='a']` that
  matches only part of a multi-class attribute (it must match the whole value), and axes.
- Attribute names in `/@attr` may contain letters, digits, spaces and `_ - . :` (`/@data-magnet`, or `/@xlink:href` in
  HTML). In XML, namespaced attributes need the full form: `/@{http://www.w3.org/1999/xlink}href`. `LOCATE` marks
  paths that the engine can't use as UNSUPPORTED.
- Every `data` path and `next_page_url` (when it is an `xpath`) must end in `/@attr`, `/text()` (the element's own
  text) or `/tail()` (the text right after the element's closing tag). Example: in `<b>Size:</b> 1.2 GB`, the size is `b/tail()`.
- Parent step: `a/../b` means: find `a`, move to its parent, then find `b` from there. This is useful to anchor on a
  stable child. It goes up one level at a time: with `<tr><td><span class="seeds">`, the third cell of the row is
  `.//span[@class='seeds']/../../td[3]/text()` (span, up to its `td`, up to the `tr`).
- HTML is parsed by `htmlement`: tags are lower-case, and `<tbody>` exists only if it is in the source. Don't assume
  a `tbody` that browser devtools show you. A page without a `<meta charset>` is decoded as ISO-8859-1, so check
  accented titles.
- XML tags with a namespace need the full form: `{http://torznab.com/schemas/2015/feed}attr`, not `torznab:attr`.

## JSON (and XML) sources

Set `"type": "json"`. The JSON is turned into XML: object keys become tags (characters other than `a-zA-Z0-9-_.`
are removed, and a leading digit gets a `_` prefix) and list entries become `<item>`. Inspect the result with
`PT json2xml .samples/<id>/search.json | head -60` or with `LOCATE ... -t json`.

```json
"results_parser": {
  "url": "/api/v2/list.json?query_term={query:q}",
  "type": "json",
  "rows": ".//torrents/item",
  "data": {"hash": "hash/text()", "title": "../../title/text()", "quality": "quality/text()",
           "seeds": "seeds/text()", "leeches": "peers/text()", "size": "size_bytes/text()"},
  "mutate": [{"title": "{title} {quality}", "size": "{size!b}"},
             {"magnet": "magnet:?xt=urn:btih:{hash}&dn={title:q}"}]
}
```

`null` becomes the text `"None"`, and numbers and booleans become their string form.

## Formatter cheatsheet

| Syntax                                | Effect                                                  |
|---------------------------------------|---------------------------------------------------------|
| `{f:q}` / `{f:q+}` / `{f:q-}`          | URL-quote; `q<c>` also replaces spaces with `<c>`       |
| `{f!u}` `{f!l}` `{f!A}`               | upper case / lower case / strip accents                 |
| `{f!b}`                               | bytes as a human-readable size (`1500000` → `1.50 MB`)  |
| `{season:02}`                         | Python format spec                                      |
| `{f:replace('re', 'repl')}`           | regex replace                                           |
| `{f:split(' ').get(0)}`               | split, then index (`get(-1)` is the last item)          |
| `{title.us}` / `{title.auto}`         | alternative title by country, or the user's country     |

Function arguments must be literal strings or numbers. Braces in a regex must be doubled (`[0-9]{{2}}`). A
conversion can be followed by functions (`{size!b:replace(' ', '')}`), but quoting (`:q`) can't be combined with
functions in the same field. For that, use two mutate steps (a list of objects).

Common recipes:
- Info hash to magnet: `{"magnet": "magnet:?xt=urn:btih:{hash}&dn={title:q}"}`.
- Size in bytes: `{"size": "{size!b}"}`. Size text with extra words: `{size:replace('^Size: *', '')}`.
- Seeds with separators: `{seeds:replace('[^0-9]', '')}`.
- Search without the year (when the site's search is strict): `"movie": "{title}"`.

## Silent failures (the usual reasons for zero results)

- **A row is skipped if any of its fields fails**, even an optional one such as `seeds`: a `data` path that finds no
  element, a missing attribute (`@href` on an `<a>` without one) or a failed `mutate`. The only trace is a
  `Skipped N of M rows (<rows>) from <url>` warning. If every row fails (which includes a lone "no results" row), the
  page fails. Make `rows` match only real results (e.g. `tbody/tr`, `tr[td]`, `div[@class='result']`), and anchor
  `data` paths on elements every row has.
- `text()` on an element with no direct text gives `None`. Kodi searches silently skip results with an empty title
  or an invalid magnet. If the text sits inside a child element (`<a><b>Title</b></a>`), point the
  path at that child.
- `additional_parsers` without a reachable `url` field: check that the field used in `"{detail_url}"` exists in
  `data` and resolves against `base_url`.
- The site serves different markup to non-browser clients. Compare a `PT fetch` sample with what the browser shows,
  and always build XPaths from the **fetched** sample.

## Choosing the cheapest shape

- Prefer a listing (or API) that already contains the magnet or the info hash. Each additional parser adds one
  request **per result**, on every search.
- Keep `total_pages` at 1 unless the first page has few results (fewer than ~20) and later pages are relevant. Even
  then, stay at 2–3.
- Prefer a JSON or XML API over HTML: it's smaller, faster to parse and more stable.
