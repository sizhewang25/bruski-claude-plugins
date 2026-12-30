---
name: zotero-import
description: Import papers or a reading list into an existing Zotero Desktop collection. Use for Zotero 入库、论文批量导入、补全文 PDF、馆藏查重 and verifying locally saved attachments. Supports DOI, arXiv, paper URLs, and files as research inputs.
---

# Import papers into Zotero Desktop

Work in the local personal library. Use the requested list and existing collection. For a group library, stop before using this helper. Keep drafts, downloads and Zotero keys in a private temporary directory outside the skill. Never edit Zotero's database or storage directly.

## Identify the papers

1. Resolve the exact reading list from the user's source. Separate already completed items from remaining ones. Check title, first author, year and version against the publisher, DOI record, arXiv or the author's bibliography. Look for alternate titles, preprints and standalone PDFs in the library before creating a new record. Review plausible matches manually.
2. Use publisher metadata for the published version, DataCite or arXiv for preprints, and the author's preferred citation for unregistered reports. Keep publication and preprint identifiers distinct. Include all authors in order, source URL, date, venue, pages and abstract where verified. Never guess a DOI.
3. Fetch the requested PDF from the publisher, repository or author. For an open paper whose direct download fails, open the official page in a browser and use its PDF download button. Check the first page and authors. Avoid login pages, previews, unrelated supplements and access-control workarounds. If full text remains unavailable, file metadata alone when within scope and report the gap.

## Run one paper at a time

Use Python 3.9+ and Poppler (`pdftotext`, `pdfinfo`, `pdftoppm`). Start Zotero Desktop and enable its local API. Writes require the Python environment containing `zotero-mcp-server` (tested with 0.18.0) and its local write support. With a uv tool installation, use `PY="$(uv tool dir)/zotero-mcp-server/bin/python"` and verify the interpreter exists. Otherwise set `PY` to that environment's Python.

Check `zotero-mcp authorize-local --status` for writes. If authorization is needed, initiate `zotero-mcp authorize-local` with the user's permission and let them approve the desktop prompt. Recheck status. Never print credentials or silently switch to cloud writes.

Create one UTF-8 JSON object per paper using Zotero bibliographic fields. Replace this example with verified data.

```json
{
  "itemType": "conferencePaper",
  "title": "Title from the proceedings",
  "creators": [{"creatorType": "author", "firstName": "Ada", "lastName": "Example"}],
  "date": "2025",
  "proceedingsTitle": "Proceedings title"
}
```

From the skill directory, use the exact collection name or its key. Resolve duplicate names by checking the parent path in Zotero. The helper supports conferencePaper, journalArticle, preprint, report and bookSection. Omit `--pdf` to inspect existing copies or file metadata alone.

```sh
"$PY" scripts/import_paper.py "$COLLECTION" "$RECORD" --pdf "$PDF"
"$PY" scripts/import_paper.py "$COLLECTION" "$RECORD" --pdf "$PDF" --apply
```

- The first command is read-only. Check the collection key, existing item key and proposed actions. Run the second only for authorized changes. Skip it for an empty action list.
- The helper scans top-level records for normalized title, DOI and modern arXiv IDs. It reuses matching parents, preserves other collection memberships and leaves existing metadata intact. It stops for conflicting identities or multiple PDFs. Review versions and existing links in Zotero before deciding whether any change is warranted.
- The helper checks the first-page title, page count and low-resolution rendering. Uploaded files must match the stored copy byte for byte. Scans, unusual typography or cover sheets can require manual review. A URL alone does not establish offline availability.
- After an error or timeout, preview again before retrying. A parent may already exist even if attachment import failed. Check the remaining actions, fix the cause and resume only the missing step. Never force a duplicate or delete a pre-existing version.

## Report

Re-run the preview after changes. Expect no pending actions. Count new, reused and unresolved records separately. Confirm a verified attachment key and page count for each local full text. List metadata-only records and manual checks explicitly. Link the collection via `zotero://select/library/collections/KEY` and PDFs via `zotero://open-pdf/library/items/ATTACHMENT_KEY`. Clean up only your own temporary downloads after verification.
