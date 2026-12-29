#!/usr/bin/env python3
"""Refresh citation counts for the publications page.

Reads _bibliography/papers.bib, looks each paper up once, and writes
_data/citations.json, which _layouts/bib.liquid renders as a static badge.
Run by .github/workflows/update-citations.yml (weekly, or on demand).

Counts come from OpenAlex (single-work lookups, which are free); Crossref is
used to find a DOI from the title when the entry has none, and as a fallback
count. If a lookup fails, the previous value is kept, so a bad day at either
service never blanks the page.

Optional: set OPENALEX_API_KEY (a free key from openalex.org) for a larger
allowance. Standard library only.
"""
import datetime
import difflib
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BIB = os.path.join(ROOT, "_bibliography", "papers.bib")
OUT = os.path.join(ROOT, "_data", "citations.json")
EMAIL = os.environ.get("CONTACT_EMAIL", "")
OPENALEX_KEY = os.environ.get("OPENALEX_API_KEY", "").strip()
UA = "shekharlab.github.io citation updater" + (f" (mailto:{EMAIL})" if EMAIL else "")
DOI_RE = re.compile(r"10\.\d{4,9}/[-._;()/:A-Za-z0-9]+")
PREPRINT_VENUES = ("biorxiv", "arxiv", "medrxiv")


def log(*a):
    print(*a, flush=True)


def get_json(url, headers=None, tries=4):
    """GET a URL and parse JSON. Returns (data, status); data is None on failure."""
    hdrs = {"User-Agent": UA, "Accept": "application/json"}
    hdrs.update(headers or {})
    status = 0
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers=hdrs)
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8")), r.status
        except urllib.error.HTTPError as e:
            status = e.code
            if e.code in (400, 401, 403, 404):
                return None, status
        except Exception as e:  # network errors, timeouts, bad JSON
            status = -1
            log("   request error:", type(e).__name__, str(e)[:120])
        time.sleep(2 ** attempt)
    return None, status


def norm(text):
    text = html.unescape(re.sub(r"<[^>]+>", " ", text or ""))
    text = re.sub(r"\\[a-zA-Z]+", " ", text)
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def similar(a, b):
    a, b = norm(a), norm(b)
    if not a or not b:
        return 0.0
    if a == b or (len(a) > 25 and (a.startswith(b) or b.startswith(a))):
        return 1.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def field(entry, name):
    """Value of a one-line `name={...},` BibTeX field ('' if absent)."""
    m = re.search(r"^\s*" + name + r"\s*=\s*\{(.*)\}\s*,?\s*$", entry, re.M)
    return m.group(1).strip() if m else ""


def parse_bib(path):
    text = open(path, encoding="utf-8").read()
    entries = []
    for chunk in re.split(r"\n(?=@\w+\{)", text):
        m = re.match(r"@(\w+)\{([^,\s]+),", chunk)
        if not m or m.group(1).lower() in ("string", "comment", "preamble"):
            continue
        entries.append({
            "type": m.group(1).lower(), "key": m.group(2),
            "title": field(chunk, "title"), "doi": field(chunk, "doi"),
            "html": field(chunk, "html"), "arxiv": field(chunk, "arxiv") or field(chunk, "eprint"),
            "journal": field(chunk, "journal"), "year": field(chunk, "year"),
        })
    return entries


def doi_from_entry(e):
    """A DOI we can read straight off the entry, without any lookup."""
    if e["doi"]:
        return re.sub(r"^https?://(dx\.)?doi\.org/", "", e["doi"]).strip()
    url = urllib.parse.unquote(e["html"])
    m = DOI_RE.search(url)
    if m:
        doi = m.group(0).rstrip(").,;")
        doi = re.sub(r"\.(full|abstract|pdf|short|long)(\.pdf)?$", "", doi)
        if doi.startswith(("10.1101/", "10.64898/")):  # bioRxiv/medRxiv: drop the version suffix
            doi = re.sub(r"v\d+$", "", doi)
        return doi
    m = re.search(r"nature\.com/articles/([A-Za-z0-9\-]+)", url)
    if m:
        return "10.1038/" + m.group(1)
    m = re.search(r"elifesciences\.org/articles/(\d+)", url)
    if m:
        return "10.7554/eLife." + m.group(1)
    arxiv = e["arxiv"]
    if not arxiv:
        m = re.search(r"arxiv\.org/abs/([0-9]{4}\.[0-9]{4,5})", url)
        arxiv = m.group(1) if m else ""
    if arxiv:
        return "10.48550/arXiv." + arxiv
    return ""


def crossref_find_doi(e):
    """Find a DOI by title. Only accepts a close title match."""
    q = urllib.parse.urlencode({
        "query.bibliographic": norm(e["title"]), "rows": "8",
        "select": "DOI,title,type,is-referenced-by-count,issued",
        **({"mailto": EMAIL} if EMAIL else {}),
    })
    data, status = get_json("https://api.crossref.org/works?" + q)
    if not data:
        log("   crossref search failed, status", status)
        return ""
    want_preprint = any(v in e["journal"].lower() for v in PREPRINT_VENUES)
    best, best_rank = None, None
    for item in data.get("message", {}).get("items", []):
        title = (item.get("title") or [""])[0]
        score = similar(e["title"], title)
        if score < 0.93:
            continue
        is_preprint = item.get("type") == "posted-content"
        rank = (is_preprint == want_preprint, score, item.get("is-referenced-by-count") or 0)
        if best_rank is None or rank > best_rank:
            best, best_rank = item, rank
    return best["DOI"] if best else ""


def openalex_count(doi):
    url = ("https://api.openalex.org/works/https://doi.org/" + urllib.parse.quote(doi, safe="/:")
           + "?select=id,doi,display_name,cited_by_count")
    headers = {"Authorization": "Bearer " + OPENALEX_KEY} if OPENALEX_KEY else {}
    data, status = get_json(url, headers)
    if data and isinstance(data.get("cited_by_count"), int):
        return data["cited_by_count"], data.get("id") or "", data.get("display_name") or "", status
    return None, "", "", status


def crossref_count(doi):
    url = "https://api.crossref.org/works/" + urllib.parse.quote(doi, safe="/:")
    if EMAIL:
        url += "?mailto=" + urllib.parse.quote(EMAIL)
    data, status = get_json(url)
    count = (data or {}).get("message", {}).get("is-referenced-by-count")
    return (count if isinstance(count, int) else None), status


def main():
    entries = parse_bib(BIB)
    try:
        old = json.load(open(OUT, encoding="utf-8")).get("works", {})
    except Exception:
        old = {}
    works, stats = {}, {"openalex": 0, "crossref": 0, "kept": 0, "none": 0}
    for e in entries:
        key, prev = e["key"], old.get(e["key"], {})
        doi = doi_from_entry(e) or prev.get("doi", "")
        found_by_title = False
        if not doi and e["title"]:
            doi = crossref_find_doi(e)
            found_by_title = bool(doi)
            time.sleep(0.3)
        rec = None
        if doi:
            count, oa_id, oa_title, status = openalex_count(doi)
            if count is not None:
                rec = {"count": count, "url": oa_id or "https://doi.org/" + doi, "doi": doi, "source": "openalex"}
            else:
                count, cstatus = crossref_count(doi)
                if count is not None:
                    rec = {"count": count, "url": "https://doi.org/" + doi, "doi": doi, "source": "crossref"}
                log(f"   {key}: openalex status {status}; crossref -> {count}")
            time.sleep(0.15)
        if rec is None and prev.get("count") is not None:
            rec, tag = dict(prev), "kept"
        elif rec is None:
            tag = "none"
            if doi:
                works[key] = {"doi": doi}
        else:
            tag = rec["source"]
        if rec is not None:
            works[key] = rec
        stats[tag] += 1
        shown = rec.get("count") if rec else "-"
        log(f"{tag:9} {key:30} {str(shown):>6}  {doi or '(no DOI found)'}{'  [DOI found by title]' if found_by_title else ''}")
    log("summary:", stats, "entries:", len(entries))
    if stats["openalex"] + stats["crossref"] == 0 and entries:
        log("No lookups succeeded; leaving the data file untouched.")
        return 1
    out = {"updated": datetime.date.today().isoformat(), "works": dict(sorted(works.items()))}
    if json.dumps(out["works"], sort_keys=True) == json.dumps(old, sort_keys=True):
        log("Counts unchanged.")
        return 0
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
        f.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
