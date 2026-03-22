#!/bin/bash
# Extract an EPUB file into a directory for editing.
#
# Usage: extract_epub.sh <epub_file> [output_dir]
#
# If output_dir is not specified, it defaults to <epub_basename>_extracted/

set -euo pipefail

if [ $# -lt 1 ]; then
    echo "Usage: $0 <epub_file> [output_dir]" >&2
    exit 1
fi

EPUB_FILE="$1"

if [ ! -f "$EPUB_FILE" ]; then
    echo "Error: File not found: $EPUB_FILE" >&2
    exit 1
fi

# Default output directory: strip .epub extension and add _extracted
BASENAME=$(basename "$EPUB_FILE" .epub)
OUTPUT_DIR="${2:-${BASENAME}_extracted}"

if [ -d "$OUTPUT_DIR" ]; then
    echo "Warning: Directory already exists: $OUTPUT_DIR" >&2
    echo "Remove it first or specify a different output directory." >&2
    exit 1
fi

mkdir -p "$OUTPUT_DIR"
unzip -q "$EPUB_FILE" -d "$OUTPUT_DIR"

echo "Extracted $EPUB_FILE to $OUTPUT_DIR/" >&2
echo "Files:"
ls "$OUTPUT_DIR/"
