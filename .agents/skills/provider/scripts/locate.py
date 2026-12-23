#!/usr/bin/env python3
"""Prints ElementTree paths to the elements of a saved page whose text, tail or attributes contain a string.

The page is parsed with the addon's own parsers (JSON is converted to XML exactly like the scraper does), so the paths
are valid for providers.json, except those marked as UNSUPPORTED. Run it from the repository root:

    venv/bin/python .agents/skills/provider/scripts/locate.py .samples/<id>/search.html "Big Buck Bunny"
"""
import argparse
import os
import re
import sys

sys.path.insert(0, os.getcwd())

from lib.parsers import ETParser, HTMLParser, JSONParser, XMLParser  # noqa: E402

PARSERS = {"html": HTMLParser, "json": JSONParser, "xml": XMLParser}
ANCHOR_ATTRIBUTES = ("id", "class", "itemprop", "data-id", "name")


def iter_paths(root):
    """Yields (element, path, ancestors) in document order, with positional indexes only where siblings share tags."""
    stack = [(root, ".", ())]
    while stack:
        element, path, ancestors = stack.pop()
        yield element, path, ancestors
        children = [c for c in element if isinstance(c.tag, str)]
        totals, counts, steps = {}, {}, []
        for child in children:
            totals[child.tag] = totals.get(child.tag, 0) + 1
        for child in children:
            counts[child.tag] = counts.get(child.tag, 0) + 1
            step = child.tag if totals[child.tag] == 1 else "{}[{}]".format(child.tag, counts[child.tag])
            steps.append((child, path + "/" + step, ancestors + ((element, path),)))
        stack.extend(reversed(steps))


def describe_anchors(ancestors, element, path):
    anchors = []
    for el, el_path in ancestors[-6:] + ((element, path),):
        attributes = ["@{}='{}'".format(k, el.attrib[k]) for k in ANCHOR_ATTRIBUTES if el.attrib.get(k)]
        if attributes:
            anchors.append("{} [{}]".format(el_path, ", ".join(attributes)))
    return anchors


def is_supported(path):
    # ElementTree can't look up prefixed tags (e.g. o:p) unless they are in the {namespace}tag form
    element_path, separator, _ = path.rpartition("/@")
    if ":" in re.sub(r"{[^}]*}", "", element_path if separator else path):
        return False
    # The engine only accepts a restricted set of characters in attribute names
    return not separator or ETParser._attr_re.match(path) is not None


def shorten(value, size=100):
    value = " ".join(value.split())
    return value if len(value) <= size else value[:size - 3] + "..."


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", help="Saved page (see provider_test.py fetch)")
    parser.add_argument("text", help="Case-insensitive text to look for (e.g. a title, 'magnet:', a size)")
    parser.add_argument("-t", "--type", choices=sorted(PARSERS), default="html", help="Parser type (default: html)")
    parser.add_argument("-m", "--max", type=int, default=15, help="Maximum number of matches (default: 15)")
    parser.add_argument("-a", "--anchors", action="store_true", help="Also print ancestors with id/class attributes")
    args = parser.parse_args()

    with open(args.file, "rb") as f:
        root = PARSERS[args.type](f.read())._root

    needle = args.text.lower()
    found = 0
    for element, path, ancestors in iter_paths(root):
        candidates = [("text()", element.text), ("tail()", element.tail)]
        candidates.extend(("@" + k, v) for k, v in element.attrib.items())
        for suffix, value in candidates:
            if value and needle in value.lower():
                full_path = "{}/{}".format(path, suffix)
                note = "" if is_supported(full_path) else "  [UNSUPPORTED path, use another element or attribute]"
                print("{}  =>  {}{}".format(full_path, shorten(value), note))
                if args.anchors:
                    for anchor in describe_anchors(ancestors, element, path):
                        print("    anchor: " + anchor)
                found += 1
                if found >= args.max:
                    print("... stopping after {} matches (use --max)".format(found))
                    return
    if not found:
        print("No matches for {!r}".format(args.text))


if __name__ == "__main__":
    main()
