"""Preview or import one verified paper in Zotero Desktop's personal library."""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import unicodedata
from filecmp import cmp
from pathlib import Path
from urllib.parse import unquote, urlsplit
from urllib.request import ProxyHandler, build_opener

API = "http://127.0.0.1:23119/api"
LOCAL = build_opener(ProxyHandler({}))


def require(ok, message):
    if not ok:
        raise ValueError(message)


def get(path):
    return LOCAL.open(f"{API}/users/0/{path}", timeout=30)


def rows(path):
    result = []
    version = None
    while True:
        with get(f"{path}?limit=100&start={len(result)}") as response:
            page = json.load(response)
            current = response.headers.get("Last-Modified-Version")
            total = int(response.headers["Total-Results"])
        require(not result or version == current, "Library changed during scan. Preview again.")
        version = current
        result.extend(page)
        if len(result) == total:
            return result
        require(page and len(result) < total, "Incomplete Zotero scan. Preview again.")


def norm(text):
    return "".join(c for c in unicodedata.normalize("NFKD", text.casefold()) if c.isalnum())


def doi(data):
    return re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "",
                  data.get("DOI", "").strip().lower())


def arxiv(data):
    text = " ".join(data.get(k, "") for k in ("archiveID", "url", "extra", "DOI"))
    match = re.search(r"(?:arxiv:\s*|arxiv\.org/(?:abs|pdf)/|10\.48550/arxiv\.)(\d{4}\.\d{4,5})", text, re.I)
    return match[1] if match else ""


def author(data):
    for c in data.get("creators", []):
        if c.get("creatorType") == "author":
            return norm(c.get("lastName") or c.get("name", ""))
    return ""


def match_item(paper, library):
    title = norm(paper["title"])
    require(title and author(paper), "Supply a title and an author.")
    matches = []
    for item in library:
        d = item["data"]
        if d.get("itemType") in {"attachment", "note", "annotation"}:
            continue
        same_title = title == norm(d.get("title", ""))
        same_id = any(f(paper) and f(paper) == f(d) for f in (doi, arxiv))
        if same_id or same_title:
            conflict = any(f(paper) and f(d) and f(paper) != f(d) for f in (doi, arxiv))
            years = [re.search(r"\b\d{4}\b", x.get("date", "")) for x in (paper, d)]
            if not same_id and all(years) and years[0][0] != years[1][0]:
                raise ValueError(f"Review year conflict on {item['key']}.")
            require(same_title and not conflict and author(paper) == author(d),
                    f"Review title, version or author conflict on {item['key']}.")
            matches.append(item)
    require(len(matches) <= 1, "Multiple candidates. Review " + ", ".join(i["key"] for i in matches))
    return matches[0] if matches else None


def check_pdf(path, title):
    def run(*cmd):
        return subprocess.check_output(cmd, timeout=120, stderr=subprocess.PIPE)

    with path.open("rb") as f:
        require(f.read(5) == b"%PDF-", "Expected a PDF. Check the download.")
    first = run("pdftotext", "-f", "1", "-l", "1", path, "-").decode("utf-8")
    require(norm(title) in norm(first), "Title mismatch or scanned PDF. Inspect the first page.")
    count = int(re.search(rb"Pages:\s+(\d+)", run("pdfinfo", path))[1])
    with tempfile.TemporaryDirectory() as tmp:
        run("pdftoppm", "-r", "20", "-gray", path, Path(tmp) / "page")
        pages = list(Path(tmp).glob("page-*.pgm"))
        require(count > 0 and len(pages) == count and all(p.stat().st_size for p in pages),
                "Incomplete PDF render.")
    return count


def writer():
    os.environ["ZOTERO_LOCAL"] = "true"
    from zotero_mcp import client
    z = client.get_local_write_client()
    require(z and z.local and z.endpoint.rstrip("/") == API and
            z.library_type == "users" and str(z.library_id) == "0",
            "Local personal library write access required. Check zotero-mcp authorize-local --status.")
    return z


def upload(z, source, key):
    from zotero_mcp.tools._helpers import attach_files
    attach_files(z, [(source.stem, str(source.resolve()))], parentid=key)


def pdf_children(key):
    return [i for i in rows(f"items/{key}/children")
            if i["data"].get("contentType") == "application/pdf"
            or i["data"].get("filename", "").lower().endswith(".pdf")]


def verify(child, key, paper, source):
    d = child["data"]
    require(d.get("parentItem") == key and d.get("linkMode") in {"imported_file", "imported_url"},
            "Review existing linked or misplaced PDF. No replacement attempted.")
    with get(f"items/{child['key']}/file/view/url") as r:
        url = urlsplit(r.read().decode().strip())
    require(url.scheme == "file" and not url.netloc, "Stored PDF is unavailable locally.")
    path = Path(unquote(url.path))
    require(not source or cmp(source, path, shallow=False), "Stored PDF differs from source.")
    return {"attachment": child["key"], "pages": check_pdf(path, paper["title"])}


def run(collection, paper, source, apply):
    require(paper.get("itemType") in {"journalArticle", "conferencePaper", "report", "preprint", "bookSection"},
            "Supply supported Zotero bibliographic metadata.")
    require(not (paper.keys() & {"key", "version", "collections", "relations", "parentItem",
                                 "deleted", "attachments", "notes", "tags", "path"}),
            "Only supply bibliographic fields.")
    targets = [i for i in rows("collections") if collection in (i["key"], i["data"]["name"])]
    require(len(targets) == 1, "Missing or ambiguous collection. Resolve the exact key first.")
    target = targets[0]["key"]
    item = match_item(paper, rows("items/top"))
    key = item["key"] if item else None
    children = pdf_children(key) if key else []
    require(len(children) <= 1, "Review multiple existing PDFs on " + str(key))
    result = {"collection": target, "item": key, "actions": [], "apply": apply}
    if children:
        result.update(verify(children[0], key, paper, source))
    elif source:
        check_pdf(source, paper["title"])
    else:
        result["missing_pdf"] = True
    if not item:
        result["actions"].append("create")
    elif target not in item["data"]["collections"]:
        result["actions"].append("add membership")
    if not children and source:
        result["actions"].append("attach")
    if not apply or not result["actions"]:
        return result

    z = writer()
    if not item:
        response = z.create_items([dict(paper, collections=[target])])
        require(not response.get("failed"), "Create failed. Check the metadata and preview again.")
        key = next(iter(response["success"].values()))
    elif target not in item["data"]["collections"]:
        z.addto_collection(target, item)
    stored = match_item(paper, rows("items/top"))
    require(stored and stored["key"] == key and target in stored["data"]["collections"],
            "Parent or collection verification failed. Preview again.")
    result["item"] = key
    if source and not children:
        require(not pdf_children(key), "PDF appeared during import. Preview again.")
        upload(z, source, key)
        children = pdf_children(key)
        require(len(children) == 1, f"Check PDF upload on {key}. Preview again.")
        result.update(verify(children[0], key, paper, source))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("collection", help="Exact collection name or key")
    parser.add_argument("metadata", type=Path, help="One Zotero JSON bibliographic object")
    parser.add_argument("--pdf", type=Path, help="Verified local full text")
    parser.add_argument("--apply", action="store_true", help="Perform the previewed changes")
    args = parser.parse_args()
    try:
        record = json.loads(args.metadata.read_text(encoding="utf-8"))
        print(json.dumps(run(args.collection, record, args.pdf, args.apply)))
    except Exception as exc:
        reason = str(exc) if type(exc) is ValueError else type(exc).__name__
        sys.exit(f"{reason} Check Zotero and preview before retrying.")
