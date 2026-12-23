# Testing the provider

The `provider_test.py` tool was created so developers can test their providers without having to run Kodi. In order to
run the tool, install the required dependencies:

```shell
pip3 install requests jsonschema htmlement defusedxml
```

or

```shell
pip3 install -r requirements.txt
```

Then, you can either verify the providers file, fetch a page, test the xpath expression, generate the `settings.xml`
file for Kodi or run the providers (parse) against the provided query/search parameters.

## Supported commands

This section describes all the supported commands of the `provider_test.py` tool and for each of them provides an
example.

### verify

The `verify` command performs some preliminary checks against the providers file:

-   Validates the providers' schema;
-   Validates the settings.xml file against the providers.json file;
-   Verifies if all the necessary data items are defined in the providers.json file;
-   Verifies if the defined attributes are correct (icon and color).

```shell
python3 provider_test.py verify
```

### fetch

The `fetch` command downloads a URL, using the same HTTP session (headers) as the scrapers, and saves it to the provided
output file (or writes it to stdout if no output is provided). Saving a page once and then running `xpath` against the
local file avoids hitting the site on every attempt.

```shell
python3 provider_test.py fetch "https://www.foobar.com/?q=baz" -o .samples/foobar/search.html
```

### xpath

The `xpath` command evaluates the provided xpath against the contents of the provided URL or local file. It supports
JSON, XML and HTML (default) content types, and it can be run as a single xpath or as a list of xpaths (by using
`--rows` option). Just like in a real search, rows where the xpath can't be found are skipped with a warning.

```shell
python3 provider_test.py xpath --rows ".//tbody/tr" "./td[2]/a[1]/@title" "https://www.foobar.com/?q=baz"
python3 provider_test.py xpath --rows ".//tbody/tr" "./td[2]/a[1]/@title" .samples/foobar/search.html
```

### generate-settings

The `generate-settings` command automatically generates a `settings.xml` file suitable for Kodi. It generates the
providers list from the `providers.json` file. By default, this file
is located under `resources/settings.xml`.

```shell
python3 provider_test.py generate-settings
```

### parse

The `parse` command allows to emulate a real search, using real providers. Depending on the search type, additional
arguments may be required. All parse commands can be executed against a single provider. To do so, use the `-i` or
`--provider-id` argument (e.g. `--provider-id <provider-id>`).

Use the `-j` or `--json` argument to output the results as JSON instead. For each provider, the output contains its
`id`, `name`, the results `count`, the number of `invalid_magnets`, how many results are `missing` each of the `title`,
`magnet`, `seeds`, `leeches` and `size` fields, and the `results` themselves. Logs are written to stderr, so the
output can be piped (e.g. to `jq`).

```shell
python3 provider_test.py parse query --json -i <provider-id> "big buck bunny" | jq '.[] | {id, count, invalid_magnets, missing}'
```

#### query

The `query` search type is the simplest one. It is a raw search, and thus it does not require any additional arguments.

```shell
python3 provider_test.py parse query "big buck bunny"
```

#### movie

The `movie` search type gathers information for the provided movie.

```shell
python3 provider_test.py parse movie --tmdb-id 10378 --title "Big Buck Bunny" --year 2008
```

#### show

The `show` search type gathers information for the provided show.

```shell
python3 provider_test.py parse show --tmdb-id 1668 --title "Friends" --year 1994
```

#### season

The `season` search type gathers information for the provided show and season.

```shell
python3 provider_test.py parse season --tmdb-id 1668 --title "Friends" --season 1
```

#### episode

The `episode` search type gathers information for the provided show, season and episode.

```shell
python3 provider_test.py parse episode --tmdb-id 1668 --title "Friends" --season 1 --episode 1
```

### json2xml

The `json2xml` command allows to convert a JSON file to XML. This is useful when using JSON APIs and xpath.

```shell
python3 provider_test.py json2xml resources/providers.schema.json
```
