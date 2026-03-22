#!/usr/bin/env python3
"""
Convert an EPUB chapter HTML file to a tagged plaintext intermediate format.

Usage:
    python3 html_to_plaintext.py <html_file> [--output <output_file>]

Output format:
    [TITLE] Chapter Title Text
    [P1] First paragraph text...
    [P2] Second paragraph text...
    [BQ1] First blockquote text...
    [SEP] ---

Each tag (P1, P2, BQ1, etc.) corresponds exactly to the DOM element order
in the HTML file. inject_annotations.py uses the same numbering logic
to map annotations back to the correct HTML element.
"""

import sys
import argparse
import re
from html.parser import HTMLParser


class EPUBPlaintextConverter(HTMLParser):
    """Parse EPUB chapter HTML and produce tagged plaintext output."""

    # CSS classes that indicate chapter titles (e.g., <p class="calibre_8">)
    TITLE_CLASSES = {"calibre_8"}
    # CSS classes that indicate section separators (e.g., •  •  •)
    SEPARATOR_CLASSES = {"calibre_14"}

    def __init__(self):
        super().__init__()
        self.results = []       # list of (tag_id, text)
        self.p_count = 0        # counter for <p> elements
        self.bq_count = 0       # counter for <blockquote> elements

        # Parser state
        self._in_block = False          # currently inside a block element
        self._block_tag = None          # 'p' or 'blockquote'
        self._block_classes = set()     # CSS classes of current block
        self._text_parts = []           # text fragments of current block
        self._is_italic = False         # inside <span class="italic">
        self._nesting = 0              # nested block depth (skip inner blocks)
        self._in_body = False           # inside <body>

    def _get_classes(self, attrs):
        for attr, value in attrs:
            if attr == "class" and value:
                return set(value.split())
        return set()

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()

        if tag == "body":
            self._in_body = True
            return

        if not self._in_body:
            return

        if tag in ("p", "blockquote"):
            if self._in_block:
                # Nested block (e.g., <blockquote> inside another) - just track depth
                self._nesting += 1
            else:
                self._in_block = True
                self._nesting = 0
                self._block_tag = tag
                self._block_classes = self._get_classes(attrs)
                self._text_parts = []
        elif tag == "span":
            if "italic" in self._get_classes(attrs):
                self._is_italic = True

    def handle_endtag(self, tag):
        tag = tag.lower()

        if tag == "body":
            self._in_body = False
            return

        if tag in ("p", "blockquote"):
            if self._nesting > 0:
                self._nesting -= 1
                return

            if self._in_block:
                text = "".join(self._text_parts).strip()
                text = re.sub(r"\s+", " ", text)

                if text:
                    if self._block_classes & self.TITLE_CLASSES:
                        tag_id = "TITLE"
                    elif self._block_classes & self.SEPARATOR_CLASSES:
                        tag_id = "SEP"
                    elif self._block_tag == "blockquote":
                        self.bq_count += 1
                        tag_id = f"BQ{self.bq_count}"
                    else:
                        self.p_count += 1
                        tag_id = f"P{self.p_count}"

                    self.results.append((tag_id, text))

                self._in_block = False
                self._block_tag = None
                self._block_classes = set()
                self._text_parts = []

        elif tag == "span":
            self._is_italic = False

    def handle_data(self, data):
        if self._in_block:
            if self._is_italic:
                self._text_parts.append(f"*{data}*")
            else:
                self._text_parts.append(data)

    def handle_entityref(self, name):
        if self._in_block:
            entities = {
                "amp": "&", "lt": "<", "gt": ">",
                "quot": '"', "apos": "'", "nbsp": " ",
                "mdash": "\u2014", "ndash": "\u2013",
                "lsquo": "\u2018", "rsquo": "\u2019",
                "ldquo": "\u201c", "rdquo": "\u201d",
            }
            self._text_parts.append(entities.get(name, f"&{name};"))

    def handle_charref(self, name):
        if self._in_block:
            try:
                if name.startswith(("x", "X")):
                    char = chr(int(name[1:], 16))
                else:
                    char = chr(int(name))
                self._text_parts.append(char)
            except (ValueError, OverflowError):
                self._text_parts.append(f"&#{name};")

    def get_output(self):
        lines = []
        for tag_id, text in self.results:
            lines.append(f"[{tag_id}] {text}")
        return "\n".join(lines)


def convert(html_content):
    """Convert HTML content to tagged plaintext."""
    converter = EPUBPlaintextConverter()
    converter.feed(html_content)
    return converter.get_output()


def main():
    parser = argparse.ArgumentParser(
        description="Convert EPUB chapter HTML to tagged plaintext"
    )
    parser.add_argument("html_file", help="Path to chapter HTML file")
    parser.add_argument("-o", "--output", help="Output file (default: stdout)")
    args = parser.parse_args()

    with open(args.html_file, "r", encoding="utf-8") as f:
        html_content = f.read()

    result = convert(html_content)

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(result + "\n")
        print(f"Written to {args.output}", file=sys.stderr)
    else:
        print(result)


if __name__ == "__main__":
    main()
