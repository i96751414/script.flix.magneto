<p align="center">
  <img alt="Magneto: a generic magnet provider for Flix" src="resources/images/magneto_banner.png">
</p>

<p align="center">
  <a href="https://github.com/i96751414/script.flix.magneto/actions/workflows/build.yml"><img alt="Build status" src="https://github.com/i96751414/script.flix.magneto/actions/workflows/build.yml/badge.svg"></a>
  <a href="https://app.codacy.com/gh/i96751414/script.flix.magneto/dashboard"><img alt="Codacy grade" src="https://app.codacy.com/project/badge/Grade/ffe8ff7028674c2db50a2b3d4de1cebc"></a>
  <img alt="Kodi 19+" src="https://img.shields.io/badge/Kodi-19%2B-17b2e7">
  <img alt="Python 3.8+" src="https://img.shields.io/badge/python-3.8%2B-3776ab">
</p>

**Magneto** is a magnet provider for [Flix](https://github.com/i96751414/plugin.video.flix), a Kodi movie scraper.
It searches the sites you define and plays the results through
[Torrest](https://github.com/i96751414/plugin.video.torrest).

There is no site-specific code: a single generic scraper engine is driven by declarative definitions, so adding or
fixing a site only means editing JSON, not Python.

> [!IMPORTANT]
> **Magneto does not include any providers.** You need to [define your own](#adding-providers) before it returns any
> results. Only use sources you are legally allowed to access.

## Features

- **Fast.** Providers and their sub-pages are fetched concurrently, over shared connections.
- **Generic.** Reads HTML, XML and JSON, all with the same
  [XPath](https://docs.python.org/3/library/xml.etree.elementtree.html#xpath-support) syntax.
- **Flexible.** Follows sub-pages and paginated results, and cleans up the scraped data with a custom formatter.
- **Clean results.** Duplicates found by several providers are merged, then sorted by seeds, leeches and resolution.
- **Filters.** Resolution, release type and codecs are detected from the titles. Results can be filtered by resolution
  and release type in the add-on settings.
- **Testable without Kodi.** A command line tool validates, debugs and runs your providers.

## How it works

1. Flix asks Magneto for a movie, show, season, episode or free text search.
2. Magneto builds the search keywords of each enabled provider, and scrapes them all at the same time.
3. The results are merged by info hash, sorted, filtered and handed back to Flix.
4. The one you pick is streamed by Torrest.

## Getting started

Magneto does nothing without providers, so the idea is to add yours first, on a computer, and then install a zip that
already includes them.

### Adding providers

1. Download Magneto [as a zip](https://github.com/i96751414/script.flix.magneto/archive/refs/heads/master.zip) and
   extract it. Then, from the extracted `script.flix.magneto-master` folder, install the tool's dependencies:

   ```shell
   pip3 install -r requirements.txt
   ```

2. Describe your sites in `resources/providers.json`. See [how to define a provider](docs/provider_definition.md) and
   the [examples](docs/examples.md). Icons, if any, go in `resources/provider_icons`.

3. Register the providers in the add-on settings, check the definitions and try a search:

   ```shell
   python3 provider_test.py generate-settings
   python3 provider_test.py verify
   python3 provider_test.py parse query "big buck bunny"
   ```

4. Pack the folder, with your providers in it, into a new zip:

   ```shell
   cd ..
   python3 -m zipfile -c script.flix.magneto.zip script.flix.magneto-master
   ```

### Installation

Flix and Torrest have to be installed first. Kodi can't fetch them automatically when Magneto is installed from a zip.

1. Install the [GitHub Add-on repository](https://github.com/i96751414/repository.github#installation). This includes
   enabling **Unknown sources**, which is also needed for Magneto.
2. In Kodi, go to **Add-ons → Install from repository → GitHub Add-on repository → Video add-ons**, and install both
   **Torrest** and **Flix**.
3. Copy your `script.flix.magneto.zip` to the Kodi device and
   [install it from the zip file](https://kodi.wiki/view/Add-on_manager#How_to_install_from_a_ZIP_file).

Each provider can then be turned on or off in the add-on settings.

> [!NOTE]
> Keep a copy of your providers. To change them or to update Magneto, build a new zip and install it over the old one:
> it replaces the whole add-on folder.

## Documentation

| Guide | What's in it |
|---|---|
| [Defining a provider](docs/provider_definition.md) | Provider fields, keywords and the custom formatter. |
| [Examples](docs/examples.md) | Definitions using sub-pages, JSON APIs and data mutation. |
| [Testing a provider](docs/provider_test.md) | All the `provider_test.py` commands, with examples. |

## Troubleshooting

<details>
<summary><b>No results are found</b></summary>

Check that `resources/providers.json` exists in the installed add-on and that at least one provider is enabled in the
add-on settings. If so, run the same search with `provider_test.py parse` to see whether the site or its definition is
the problem.
</details>

<details>
<summary><b>A provider is missing from the add-on settings</b></summary>

Providers must also be listed in `resources/settings.xml`. Run `provider_test.py generate-settings`, then build and
install a new zip.
</details>

<details>
<summary><b>A provider stopped working</b></summary>

The site has probably changed. Use the [`fetch` and `xpath`](docs/provider_test.md#fetch) commands to save the page and
find the new paths, then update the definition.
</details>

If none of this helps, [open an issue](https://github.com/i96751414/script.flix.magneto/issues/new) and attach your
[Kodi log](https://kodi.wiki/view/Log_file).

## Development

```shell
python3 -m venv venv && venv/bin/pip install -r requirements.txt flake8 pytest
venv/bin/flake8    # lint
venv/bin/pytest    # unit tests, no network and no Kodi needed
```
