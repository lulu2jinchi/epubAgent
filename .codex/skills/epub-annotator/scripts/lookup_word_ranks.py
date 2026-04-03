#!/usr/bin/env python3
"""
Look up base forms from forms.db and COCA ranks from coca-20000.json.

Usage:
    python3 lookup_word_ranks.py "The children were running better than dogs."
    echo "The children were running." | python3 lookup_word_ranks.py
    python3 lookup_word_ranks.py --json --unique --file input.txt
    python3 lookup_word_ranks.py --unique --min-rank 5001 --max-rank 20000 --file chapter.txt
    python3 lookup_word_ranks.py --unique --beyond-top 5000 --max-rank 20000 --file chapter.txt
"""

import argparse
import json
import re
import sqlite3
import sys
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent
ASSETS_DIR = SCRIPT_DIR.parent / "assets"
FORMS_DB = ASSETS_DIR / "forms.db"
COCA_JSON = ASSETS_DIR / "coca-20000.json"
TOKEN_RE = re.compile(r"[A-Za-z]+(?:['’-][A-Za-z]+)*")


def parse_args():
    parser = argparse.ArgumentParser(
        description="Look up word base forms and COCA ranks for a piece of English text."
    )
    parser.add_argument(
        "text",
        nargs="*",
        help="English text to analyze. If omitted, reads from stdin unless --file is used.",
    )
    parser.add_argument(
        "-f",
        "--file",
        help="Read input text from a file instead of command-line arguments.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output JSON instead of a plain text table.",
    )
    parser.add_argument(
        "--unique",
        action="store_true",
        help="Only keep the first occurrence of each normalized token.",
    )
    parser.add_argument(
        "--min-rank",
        type=int,
        help="Only keep words whose best COCA rank is >= this value.",
    )
    parser.add_argument(
        "--beyond-top",
        type=int,
        help="Shorthand for 'words beyond the top N most common words'; sets min-rank to N+1 unless --min-rank is also provided.",
    )
    parser.add_argument(
        "--max-rank",
        type=int,
        help="Only keep words whose best COCA rank is <= this value.",
    )
    parser.add_argument(
        "--ranked-only",
        action="store_true",
        help="Drop words whose base form is not found in coca-20000.json.",
    )
    return parser.parse_args()


def read_input_text(args):
    if args.file:
        return Path(args.file).read_text(encoding="utf-8")
    if args.text:
        return " ".join(args.text)
    return sys.stdin.read()


def load_coca_ranks():
    with COCA_JSON.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def tokenize(text):
    return [match.group(0) for match in TOKEN_RE.finditer(text)]


def normalize_token(token):
    return token.lower().replace("’", "'")


def split_bases(raw_bases):
    return [base for base in raw_bases.split("@@@") if base]


def lookup_bases(cursor, token, cache):
    if token in cache:
        return cache[token]

    row = cursor.execute(
        "select bases from forms where hwd = ?",
        (token,),
    ).fetchone()
    if row:
        bases = split_bases(row[0])
    else:
        bases = [token]

    cache[token] = bases
    return bases


def include_row(row, min_rank=None, max_rank=None, ranked_only=False):
    rank = row["best_rank"]
    if ranked_only and rank is None:
        return False
    if min_rank is not None and (rank is None or rank < min_rank):
        return False
    if max_rank is not None and (rank is None or rank > max_rank):
        return False
    return True


def build_rows(text, unique, min_rank=None, max_rank=None, ranked_only=False):
    coca_ranks = load_coca_ranks()
    conn = sqlite3.connect(FORMS_DB)
    cursor = conn.cursor()
    base_cache = {}
    rows = []
    seen = set()

    try:
        for index, token in enumerate(tokenize(text), start=1):
            normalized = normalize_token(token)
            if unique and normalized in seen:
                continue
            seen.add(normalized)

            bases = lookup_bases(cursor, normalized, base_cache)
            base_ranks = [
                {"base": base, "rank": coca_ranks.get(base)}
                for base in bases
            ]
            ranked_values = [item["rank"] for item in base_ranks if item["rank"] is not None]
            best_rank = min(ranked_values) if ranked_values else None

            row = {
                "index": index,
                "token": token,
                "normalized": normalized,
                "bases": base_ranks,
                "best_base": next(
                    (item["base"] for item in base_ranks if item["rank"] == best_rank),
                    bases[0],
                ),
                "best_rank": best_rank,
            }
            if include_row(
                row,
                min_rank=min_rank,
                max_rank=max_rank,
                ranked_only=ranked_only,
            ):
                rows.append(row)
    finally:
        conn.close()

    return rows


def format_table(rows):
    headers = ["#", "token", "normalized", "best_base", "best_rank", "all_bases"]
    table_rows = []

    for row in rows:
        all_bases = ", ".join(
            f"{item['base']}:{item['rank'] if item['rank'] is not None else '-'}"
            for item in row["bases"]
        )
        table_rows.append(
            [
                str(row["index"]),
                row["token"],
                row["normalized"],
                row["best_base"],
                str(row["best_rank"]) if row["best_rank"] is not None else "-",
                all_bases,
            ]
        )

    widths = []
    for i, header in enumerate(headers):
        column_widths = [len(header)]
        column_widths.extend(len(table_row[i]) for table_row in table_rows)
        widths.append(max(column_widths))

    lines = [
        "  ".join(header.ljust(widths[i]) for i, header in enumerate(headers)),
        "  ".join("-" * widths[i] for i in range(len(headers))),
    ]
    for table_row in table_rows:
        lines.append(
            "  ".join(value.ljust(widths[i]) for i, value in enumerate(table_row))
        )
    return "\n".join(lines)


def main():
    args = parse_args()
    text = read_input_text(args).strip()
    if not text:
        print("No input text provided.", file=sys.stderr)
        sys.exit(1)

    tokens = tokenize(text)
    if not tokens:
        print("No English words found in input.", file=sys.stderr)
        sys.exit(1)

    min_rank = args.min_rank
    if min_rank is None and args.beyond_top is not None:
        min_rank = args.beyond_top + 1

    rows = build_rows(
        text,
        unique=args.unique,
        min_rank=min_rank,
        max_rank=args.max_rank,
        ranked_only=args.ranked_only,
    )
    if not rows:
        print("No words matched the current filters.", file=sys.stderr)
        sys.exit(1)

    if args.json:
        json.dump(rows, sys.stdout, ensure_ascii=False, indent=2)
        sys.stdout.write("\n")
        return

    print(format_table(rows))


if __name__ == "__main__":
    main()
