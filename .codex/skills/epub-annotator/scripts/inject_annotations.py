#!/usr/bin/env python3
"""
Inject annotations into an EPUB chapter HTML file using Apple Books popup footnotes.

Reads a JSON annotation file and the original HTML, then produces an annotated
HTML with epub:type="noteref" links and epub:type="footnote" <aside> elements.

Usage:
    python3 inject_annotations.py <html_file> <annotations_json> [--output <output_file>]

The script uses the same paragraph numbering logic as html_to_plaintext.py,
so annotation PIDs (P1, P2, BQ1, etc.) map correctly to DOM elements.

Annotation JSON schema: see references/annotation-schema.md
"""

import sys
import argparse
import json
import re


# CSS classes that must match html_to_plaintext.py
TITLE_CLASSES = {"calibre_8"}
SEPARATOR_CLASSES = {"calibre_14"}


def _get_classes(tag_html):
    """Extract CSS class names from an opening HTML tag string."""
    m = re.search(r'class\s*=\s*"([^"]*)"', tag_html)
    if m:
        return set(m.group(1).split())
    return set()


def _get_tag_name(tag_html):
    """Extract the tag name from an opening HTML tag string."""
    m = re.match(r"<(\w+)", tag_html)
    return m.group(1).lower() if m else ""


def _find_block_elements(html_content):
    """
    Find all top-level <p> and <blockquote> elements in the <body>,
    assign PIDs matching html_to_plaintext.py logic, and return a list of
    (pid, match_start, match_end) tuples.

    We use regex to match complete elements. This works because the EPUB HTML
    has a simple flat structure (no nested <p> inside <p>).
    """
    # Find <body> content
    body_match = re.search(r"<body[^>]*>(.*)</body>", html_content, re.DOTALL)
    if not body_match:
        return []

    body_start = body_match.start(1)
    body_content = body_match.group(1)

    # Match <p ...>...</p> and <blockquote ...>...</blockquote> elements
    # For blockquote, it may contain nested <blockquote> so we match non-greedily
    # but the EPUB structure keeps them flat.
    pattern = re.compile(
        r"(<(p|blockquote)\b[^>]*>)(.*?)</\2>",
        re.DOTALL,
    )

    elements = []
    p_count = 0
    bq_count = 0

    for m in pattern.finditer(body_content):
        open_tag = m.group(1)
        tag_name = m.group(2).lower()
        inner_html = m.group(3)
        classes = _get_classes(open_tag)

        # Extract plain text to check if element has content
        text = re.sub(r"<[^>]*>", "", inner_html).strip()
        text = re.sub(r"\s+", " ", text)

        if not text:
            continue

        if classes & TITLE_CLASSES:
            pid = "TITLE"
        elif classes & SEPARATOR_CLASSES:
            pid = "SEP"
        elif tag_name == "blockquote":
            bq_count += 1
            pid = f"BQ{bq_count}"
        else:
            p_count += 1
            pid = f"P{p_count}"

        # Absolute positions in the full HTML
        abs_start = body_start + m.start()
        abs_end = body_start + m.end()

        elements.append({
            "pid": pid,
            "start": abs_start,
            "end": abs_end,
            "full_match": m.group(0),
            "open_tag": open_tag,
            "inner_html": inner_html,
            "tag_name": tag_name,
        })

    return elements


def _find_word_in_html(html_fragment, word, occurrence=1):
    """
    Find the Nth occurrence of a word in HTML, searching only text nodes
    (skipping content inside < > tags).

    Returns (start_offset, end_offset) relative to html_fragment, or None.
    """
    count = 0
    i = 0
    wlen = len(word)
    flen = len(html_fragment)

    while i <= flen - wlen:
        # Skip HTML tags
        if html_fragment[i] == "<":
            close = html_fragment.find(">", i)
            if close == -1:
                break
            i = close + 1
            continue

        # Check for word match
        if html_fragment[i:i + wlen] == word:
            count += 1
            if count == occurrence:
                return (i, i + wlen)
            i += wlen
        else:
            i += 1

    return None


ASIDE_LINE_HEIGHT = "1.8"


def _escape_html(text):
    """Escape special HTML characters in annotation text."""
    text = text.replace("&", "&amp;")
    text = text.replace("<", "&lt;")
    text = text.replace(">", "&gt;")
    return text


def _add_epub_namespace(html_content):
    """Add xmlns:epub namespace to the <html> tag if not present."""
    if "xmlns:epub=" in html_content:
        return html_content
    pattern = r'(<html\s+xmlns="http://www\.w3\.org/1999/xhtml")'
    replacement = r'\1 xmlns:epub="http://www.idpf.org/2007/ops"'
    return re.sub(pattern, replacement, html_content, count=1)


def inject_annotations(html_content, annotations_data):
    """
    Inject annotations into HTML content.

    Args:
        html_content: Original HTML string.
        annotations_data: Dict with keys 'file', 'daodu', 'annotations'.

    Returns:
        Modified HTML string with epub:type annotations.
    """
    filename = annotations_data.get("file", "chapter.xhtml")
    daodu = annotations_data.get("daodu", "")
    annotations = annotations_data.get("annotations", [])

    # 1. Add xmlns:epub namespace
    html_content = _add_epub_namespace(html_content)

    # 2. Find all block elements and build PID map
    elements = _find_block_elements(html_content)
    pid_map = {}
    for elem in elements:
        pid_map[elem["pid"]] = elem

    # 3. Group annotations by PID (preserve order)
    from collections import OrderedDict
    pid_groups = OrderedDict()
    for ann in annotations:
        pid = ann["pid"]
        if pid not in pid_groups:
            pid_groups[pid] = []
        pid_groups[pid].append(ann)

    # 4. Build all replacements: for each element, compute new HTML
    #    We collect (original_start, original_end, new_html) tuples,
    #    then apply them from end to start.
    replacements = []  # (start, end, new_html)
    note_counter = 0

    # 4a. Daodu (chapter guide) - insert at the very start of <body>
    if daodu:
        body_match = re.search(r"<body[^>]*>", html_content)
        if body_match:
            daodu_html = (
                f'<p style="text-align:center;">'
                f'<a href="{filename}#note_daodu" epub:type="noteref">[本章导读]</a>'
                f'</p>'
                f'<aside id="note_daodu" epub:type="footnote">'
                f'<p style="line-height:{ASIDE_LINE_HEIGHT};">{_escape_html(daodu)}</p></aside>'
            )
            # Insert daodu immediately after the <body> opening tag
            insert_pos = body_match.end()
            replacements.append((insert_pos, insert_pos, daodu_html))
        else:
            print("Warning: <body> tag not found, skipping daodu injection", file=sys.stderr)

    # 4b. Word annotations
    for pid, anns in pid_groups.items():
        if pid not in pid_map:
            print(f"Warning: PID '{pid}' not found in HTML, skipping", file=sys.stderr)
            continue

        elem = pid_map[pid]
        elem_html = elem["full_match"]

        # Find all word positions within the element, process from end to start
        word_replacements = []  # (offset, length, noteref_html, note_id, note_text)

        for ann in anns:
            note_counter += 1
            note_id = f"note{note_counter}"
            word = ann["word"]
            occurrence = ann.get("occurrence", 1)
            note_text = ann["note"]

            result = _find_word_in_html(elem_html, word, occurrence)
            if result is None:
                print(
                    f"Warning: '{word}' occurrence {occurrence} not found in {pid}, skipping",
                    file=sys.stderr,
                )
                continue

            offset, end = result
            noteref = f'<a href="{filename}#{note_id}" epub:type="noteref">{word}</a>'
            word_replacements.append((offset, end - offset, noteref, note_id, note_text))

        if not word_replacements:
            continue

        # Sort by offset descending to apply from end to start (preserves earlier offsets)
        word_replacements.sort(key=lambda x: x[0], reverse=True)

        new_elem_html = elem_html
        aside_parts = []

        for offset, length, noteref, note_id, note_text in word_replacements:
            new_elem_html = new_elem_html[:offset] + noteref + new_elem_html[offset + length:]
            aside_parts.insert(0, (note_id, note_text))  # insert at front to maintain order

        # Build aside blocks
        asides_html = ""
        for note_id, note_text in aside_parts:
            asides_html += (
                f'<aside id="{note_id}" epub:type="footnote">'
                f'<p style="line-height:{ASIDE_LINE_HEIGHT};">{_escape_html(note_text)}</p></aside>'
            )

        # Check if this element overlaps with the TITLE replacement
        # If the TITLE element already has a replacement, we skip overlap
        is_title_overlap = False
        if pid == "TITLE":
            # TITLE already handled by daodu; we'd need to merge
            # For now, TITLE elements don't get word annotations (unlikely to need them)
            print(f"Warning: TITLE elements cannot have word annotations, skipping", file=sys.stderr)
            continue

        replacements.append((
            elem["start"],
            elem["end"],
            new_elem_html + asides_html,
        ))

    # 5. Apply replacements from end to start
    replacements.sort(key=lambda r: r[0], reverse=True)

    for start, end, new_html in replacements:
        html_content = html_content[:start] + new_html + html_content[end:]

    return html_content


def main():
    parser = argparse.ArgumentParser(
        description="Inject annotations into EPUB chapter HTML"
    )
    parser.add_argument("html_file", help="Path to the chapter HTML file")
    parser.add_argument("annotations_json", help="Path to the annotations JSON file")
    parser.add_argument("-o", "--output", help="Output file (default: overwrite input)")
    args = parser.parse_args()

    with open(args.html_file, "r", encoding="utf-8") as f:
        html_content = f.read()

    with open(args.annotations_json, "r", encoding="utf-8") as f:
        annotations_data = json.load(f)

    result = inject_annotations(html_content, annotations_data)

    output_path = args.output or args.html_file
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(result)

    print(f"Annotations injected into {output_path}", file=sys.stderr)


if __name__ == "__main__":
    main()
