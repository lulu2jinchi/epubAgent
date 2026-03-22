#!/bin/bash
# Repackage an extracted EPUB directory back into an .epub file.
#
# EPUB requires the mimetype file to be:
#   1. The FIRST entry in the ZIP archive
#   2. Stored WITHOUT compression (no deflation)
#   3. With NO extra field data
#
# Usage: repackage_epub.sh <extracted_dir> [output_epub]
#
# If output_epub is not specified, it defaults to <dirname>.epub

set -euo pipefail

if [ $# -lt 1 ]; then
    echo "Usage: $0 <extracted_dir> [output_epub]" >&2
    exit 1
fi

EXTRACTED_DIR="$1"

if [ ! -d "$EXTRACTED_DIR" ]; then
    echo "Error: Directory not found: $EXTRACTED_DIR" >&2
    exit 1
fi

if [ ! -f "$EXTRACTED_DIR/mimetype" ]; then
    echo "Error: No mimetype file found in $EXTRACTED_DIR" >&2
    exit 1
fi

# Default output name: strip _extracted suffix if present
DIRNAME=$(basename "$EXTRACTED_DIR")
DEFAULT_NAME="${DIRNAME%_extracted}"
OUTPUT_EPUB="${2:-${DEFAULT_NAME}_annotated.epub}"

# Remove existing output file
if [ -f "$OUTPUT_EPUB" ]; then
    rm "$OUTPUT_EPUB"
fi

# Create the EPUB ZIP file
# Step 1: Add mimetype first, uncompressed
(cd "$EXTRACTED_DIR" && zip -0 -X "../$OUTPUT_EPUB" mimetype)

# Step 2: Add everything else, compressed, excluding mimetype and macOS junk
(cd "$EXTRACTED_DIR" && zip -r -9 "../$OUTPUT_EPUB" . \
    -x mimetype \
    -x "*.DS_Store" \
    -x "__MACOSX/*")

echo "Created $OUTPUT_EPUB" >&2
