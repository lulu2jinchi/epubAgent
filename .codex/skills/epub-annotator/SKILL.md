---
name: epub-annotator
description: Annotate English EPUB books with Chinese reading aids (vocabulary, cultural notes, chapter guides) using Apple Books popup footnotes. Use when asked to annotate an EPUB for Chinese readers.
---

# EPUB Annotator for Chinese Readers

Add Chinese reading annotations to English EPUB books using Apple Books popup
footnotes (`epub:type="noteref"` + `epub:type="footnote"`). Annotations include:

1. **Vocabulary notes** selected via `lookup_word_ranks.py` using lemma + COCA rank, with a user-configurable frequency cutoff
2. **Cultural background notes** for Western/cultural references unfamiliar to Chinese readers
3. **Chapter reading guides (本章导读)** at the start of each chapter

## Architecture

The workflow uses a **two-stage approach** to save tokens:

1. **You** (the agent) read plaintext versions of chapters and produce a JSON
   annotation file for each chapter
2. **Python scripts** handle all HTML parsing and injection

This avoids generating full annotated HTML, saving ~80% output tokens.

### File Flow

```
chapter.html  --[html_to_plaintext.py]-->  chapter.txt  (you read this)
                                                |
                                                v
                                    you produce annotations.json
                                                |
                                                v
chapter.html  --[inject_annotations.py]-->  chapter_annotated.html
```

## Scripts

All scripts are in `scripts/` relative to this skill file. They use only
Python standard library (no pip dependencies).

| Script | Purpose |
|--------|---------|
| `html_to_plaintext.py` | Convert chapter HTML to tagged plaintext |
| `inject_annotations.py` | Inject annotation JSON into chapter HTML |
| `lookup_word_ranks.py` | Look up each token's base form in `forms.db` and its COCA rank in `coca-20000.json`; use this to generate vocabulary candidates |
| `extract_epub.sh` | Extract .epub to a directory |
| `repackage_epub.sh` | Repackage directory back to .epub |

## Reference Documents

| Document | Purpose |
|----------|---------|
| `references/apple-footnote-format.md` | Apple Books popup footnote HTML format |
| `references/annotation-schema.md` | JSON annotation file schema and examples |

## Bundled Assets

| Asset | Purpose |
|-------|---------|
| `assets/forms.db` | Word-form database mapping inflected forms to base forms (lemmas) |
| `assets/coca-20000.json` | COCA top-20000 word frequency list for judging whether a word is beyond the common 5000-6000 range |

---

## Complete Workflow

### Phase 0: Setup

1. Extract the EPUB:
   ```bash
   bash .opencode/skills/epub-annotator/scripts/extract_epub.sh book.epub
   ```

2. Ensure `content.opf` has `version="3.0"` on the `<package>` element.
   If not, edit it.

3. Identify chapter files from `toc.ncx`:
   ```bash
   python3 -c "
   import re
   with open('<extracted_dir>/toc.ncx') as f:
       content = f.read()
   points = re.findall(r'<text>(.*?)</text>.*?<content\s+src=\"(.*?)\"', content, re.DOTALL)
   for text, src in points:
       print(f'{src} -> {text}')
   "
   ```

### Phase 1: Generate Book Summary

Before annotating any chapters, generate a book-level summary that provides
context for writing coherent 本章导读 sections. Use the **Task tool** with
sub-agents to do this efficiently.

**Step 1a**: Convert ALL chapter files to plaintext:
```bash
for f in <extracted_dir>/index_split_{004..039}.html; do
    python3 .opencode/skills/epub-annotator/scripts/html_to_plaintext.py "$f" \
        -o "${f%.html}.txt"
done
```

**Step 1b**: Launch a Task sub-agent to generate `book_summary.json`:

Use the Task tool with `subagent_type: "general"` and this prompt template:

```
You are a literary analyst. Read the following chapter plaintext files and
produce a book_summary.json with this structure:

{
  "title": "Book Title",
  "author": "Author Name",
  "setting": "Brief setting description",
  "main_characters": [
    {"name": "Name", "description": "Brief character description"}
  ],
  "themes": ["theme1", "theme2"],
  "chapters": [
    {
      "number": 1,
      "file": "index_split_004.html",
      "title": "Chapter One",
      "summary": "2-3 sentence summary of key events",
      "key_developments": "What changes or is revealed in this chapter"
    }
  ]
}

Read these files: [list plaintext file paths]
Write the result to book_summary.json in the project root.
```

### Phase 2: Annotate Each Chapter

For each chapter, follow these steps:

**Step 2a**: Read the plaintext version of the chapter.

**Step 2b**: Determine the user's vocabulary cutoff before generating candidates.

Rule:
- If the user explicitly provides a cutoff such as `3000`, `5000`, or `8000`, use it directly
- If the user does **not** provide a cutoff, ask before continuing
- Ask a short question such as: `要按超过前多少词来标注生词？例如 3000、5000、8000。`

Meaning of the cutoff:
- If the cutoff is `5000`, annotate candidate vocabulary from ranks **5001-20000**
- If the cutoff is `3000`, annotate candidate vocabulary from ranks **3001-20000**

**Step 2c**: Run `lookup_word_ranks.py` on the plaintext to generate vocabulary candidates.

Example command when the user chooses cutoff `5000`:
```bash
python3 .codex/skills/epub-annotator/scripts/lookup_word_ranks.py \
    --unique \
    --beyond-top 5000 \
    --max-rank 20000 \
    --file <chapter.txt>
```

The script:
- tokenizes English words from the chapter text
- looks up each token's base form in `assets/forms.db`
- looks up the base form's COCA rank in `assets/coca-20000.json`
- returns only words whose best lemma rank is within the requested range

Use `--beyond-top <cutoff>` when the user provides a single threshold value.
This means:
- lower bound = `cutoff + 1`
- upper bound = `20000` unless the task says otherwise

**Step 2d**: Read `book_summary.json` for context (especially for 本章导读).

**Step 2e**: Generate the annotation JSON file. See detailed criteria below.

**Step 2f**: Run injection:
```bash
python3 .opencode/skills/epub-annotator/scripts/inject_annotations.py \
    <extracted_dir>/chapter.html \
    annotations/chapter_annotations.json
```

### Phase 3: Repackage

After all chapters are annotated:
```bash
bash .opencode/skills/epub-annotator/scripts/repackage_epub.sh \
    <extracted_dir> output_annotated.epub
```

---

## Annotation Guidelines

### Vocabulary Selection Criteria

Use `lookup_word_ranks.py` as the primary filter for vocabulary notes. Judge
frequency by lemma rank, not surface form.

Default policy:
- Always run the lookup script first instead of estimating frequency by intuition
- The vocabulary cutoff is user-configurable; do not silently assume `5000`
- If the user does not provide a cutoff, ask before proceeding
- If the user asks for words beyond the most common `N` words, annotate only words whose lemma rank is **N+1 to 20000**
- Treat the script output as the candidate list, then apply contextual judgment to remove bad or unnecessary annotations

Annotate words that a **Chinese reader with university-level English (CET-6 /
~5000-6000 word vocabulary)** would likely not know after checking the script
results. This includes:

**DO annotate:**
- Words returned by `lookup_word_ranks.py` for the user-selected cutoff
  whose meaning is useful to explain in context (e.g., "connotations",
  "precursors", "unambiguously", "paradigm")
- Academic or technical terms used in everyday context
- Phrasal verbs with non-obvious meanings (e.g., "cotton on", "toddle off")
- Informal/slang terms not typically taught in Chinese English education
- Words whose meaning in context differs significantly from the common meaning

**DO NOT annotate:**
- Common words ranked within the user's cutoff range
- Words outside the bundled top-20000 list when the user asked for
  words beyond the most common `N` words; in that mode, keep vocabulary notes
  within ranks `N+1` to `20000` only
- Proper nouns that are self-evident (character names, city names readers would know)
- Words that can be easily understood from context
- Words already annotated earlier in the same chapter (annotate first occurrence only)
- More than ~30-50 vocabulary annotations per chapter (avoid over-annotation)

Recommended workflow:
1. Check whether the user already provided a vocabulary cutoff
2. If not, ask for the cutoff before doing vocabulary selection
3. Run `lookup_word_ranks.py --unique --beyond-top <cutoff> --max-rank 20000 --file <chapter.txt>`
4. Review the candidate list against the chapter context
5. Keep only the words that genuinely need a Chinese note for this reader
6. Add cultural notes separately; they do not depend on COCA rank

### Cultural Background Notes

Annotate references that Chinese readers may not understand due to cultural
differences. These are typically more detailed than vocabulary notes.

**Examples of what to annotate:**
- Western holidays, traditions, customs
- Sports references (cricket, American football, etc.)
- Historical/literary allusions
- Food, drinks, brands unfamiliar in China
- Social conventions (tipping, dating culture, etc.)
- Religious references
- Idiomatic expressions rooted in Western culture
- Academic/institutional systems (tenure, sororities, etc.)

**Format:** Include enough context to understand the reference in the story.
Don't just define — explain why it matters.

```
Good: "cricket: 板球，一种在英联邦国家极为流行的运动，比赛时间很长，一场测试赛可持续五天。Don用这个例子说明人们愿意花大量时间在娱乐上却不愿了解科学。"

Bad:  "cricket: 板球"
```

### 本章导读 (Chapter Reading Guide)

Each chapter gets a reading guide that appears as a popup footnote labeled
`[本章导读]` after the chapter title. Guidelines:

1. **Length**: 80-150 Chinese characters
2. **Content**: Summarize key events and emotional beats; highlight what to
   pay attention to
3. **Continuity**: Reference connections to previous chapters using
   `book_summary.json` context
4. **Tone**: Engaging and guiding, like a knowledgeable reading companion
5. **No spoilers**: Don't reveal surprising twists within the chapter itself;
   set up what the reader is about to experience
6. **Character names**: Use English names (Don, Rosie, Gene) not translations

**Example:**
```
本章延续第一章的讲座场景。Don在讲座中引发了一场关于阿斯伯格综合征的精彩讨论，
展示了"aspie"思维方式的独特优势。同时，通过回忆已故姐姐和老友Daphne的故事，
揭示了Don内心深处对人际联系的渴望。章末，一个改变他命运的灵感闪现——"妻子项目"
（Wife Project）诞生了。
```

### Annotation JSON Format

See `references/annotation-schema.md` for the complete schema. Quick example:

```json
{
  "file": "index_split_005.html",
  "daodu": "本章导读文字...",
  "annotations": [
    {
      "pid": "P1",
      "word": "Precursors",
      "occurrence": 1,
      "note": "Precursors: 前兆，前驱因素"
    }
  ]
}
```

### Word Positioning

- `pid`: The paragraph ID from the plaintext format (`P1`, `P2`, `BQ1`, etc.)
- `word`: The **exact text** as it appears in the original (case-sensitive)
- `occurrence`: Which instance of that word within the paragraph (1-based)
- For italic text (shown as `*word*` in plaintext), use the plain word without
  asterisks: `"word": "word"`, NOT `"word": "*word*"`

---

## Troubleshooting

### Common Issues

1. **"Word not found" warning**: The `word` field doesn't match HTML text content
   exactly. Check casing, punctuation, and whether the word spans multiple HTML
   elements.

2. **Aside inside paragraph**: This was a bug in v1 of inject_annotations.py
   (fixed in v2). The regex-based approach places asides after `</p>`.

3. **PID mismatch**: Ensure you're using plaintext generated from the same HTML
   file. Empty paragraphs are skipped in numbering, so manually counting `<p>`
   tags won't work.

4. **Kindle anchor tags**: The HTML contains empty `<a></a>` elements (Kindle
   page break markers from MOBI conversion). These are preserved by the scripts
   and don't affect annotation.
