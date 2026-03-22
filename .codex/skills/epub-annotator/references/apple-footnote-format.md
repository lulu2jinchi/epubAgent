# Apple Books Popup Footnote Format

## Overview

Apple Books supports popup footnotes through EPUB 3's `epub:type` semantic
inflection. When a reader taps an annotated word, a popup overlay displays
the footnote content without navigating away from the page.

## Requirements

### 1. EPUB 3 Declaration

The `content.opf` must declare EPUB 3:

```xml
<package version="3.0" ...>
```

### 2. EPUB Namespace on `<html>`

Each XHTML file using footnotes must include the epub namespace:

```html
<html xmlns="http://www.w3.org/1999/xhtml"
      xmlns:epub="http://www.idpf.org/2007/ops">
```

### 3. Noteref (Trigger Link)

The clickable word uses `epub:type="noteref"` on an `<a>` tag:

```html
<a href="filename.html#noteID" epub:type="noteref">word</a>
```

- `href` must include the filename (even for same-file references)
- The `#noteID` must match the `id` of the corresponding `<aside>`

### 4. Footnote Content (Aside)

The popup content uses `epub:type="footnote"` on an `<aside>` element:

```html
<aside id="noteID" epub:type="footnote">
  <p>Footnote text here</p>
</aside>
```

- Must be placed OUTSIDE of `<p>` / `<blockquote>` elements (as a sibling)
- Typically placed immediately after the `</p>` that contains the noteref
- Content should be wrapped in `<p>` tags inside the `<aside>`

## Complete Example

```html
<p>The professor discussed <a href="chapter1.html#note1"
epub:type="noteref">epistemology</a> at length.</p>
<aside id="note1" epub:type="footnote">
  <p>epistemology: 认识论，研究知识本质的哲学分支</p>
</aside>
```

## Multiple Notes in One Paragraph

When a paragraph contains multiple annotated words, each gets its own
noteref link. All corresponding asides are placed after the closing `</p>`,
in the same order as the noterefs appear in the text:

```html
<p>She studied <a href="ch.html#n1" epub:type="noteref">anthropology</a>
and <a href="ch.html#n2" epub:type="noteref">linguistics</a>.</p>
<aside id="n1" epub:type="footnote"><p>anthropology: 人类学</p></aside>
<aside id="n2" epub:type="footnote"><p>linguistics: 语言学</p></aside>
```

## Key Constraints

- IDs must be unique across the entire XHTML file
- The `href` value must exactly match `filename.html#id`
- Aside elements must NOT be nested inside `<p>` or `<blockquote>`
- Apple Books renders the popup from the `<p>` content inside `<aside>`
- Long footnote text will scroll within the popup
