#!/usr/bin/env python3
"""Build and validate page-anchored nanopublication output.

The script deliberately separates extraction and validation from scientific
judgement. The calling agent reads the task, writes falsifiable claims, and
copies exact evidence quotes. This program then resolves those quotes back to
the supplied source, records stable locations and hashes, applies conservative
quality checks, and emits the final result.json.

Python 3.10+ standard library is sufficient. If the runtime provides
``pdftotext``/``pdfinfo`` or ``pdftoppm``/``tesseract`` those tools are used as
optional adapters; pypdf is used only as a fallback when importable.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import html
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable
from xml.etree import ElementTree

SCHEMA_VERSION = "nanopublication-evidence-forge/v2.2"
INDEX_SCHEMA_VERSION = "nanopublication-source-index/v2.2"
SUPPORTED_TEXT = {
    ".md",
    ".markdown",
    ".txt",
    ".rst",
    ".json",
    ".jsonl",
    ".csv",
    ".tsv",
    ".xml",
    ".html",
    ".htm",
    ".tex",
}
SUPPORTED_OFFICE = {".docx"}
SUPPORTED = {".pdf", *SUPPORTED_TEXT, *SUPPORTED_OFFICE}
IGNORED_NAMES = {
    "case.json",
    "task.md",
    "instruction.md",
    "resources.yaml",
    "result.json",
    "source-index.json",
    "claims-input.json",
}
STATUS_VALUES = {"success", "partial", "uncertain", "refused", "failed"}
SUPPORT_VALUES = {"direct", "indirect"}
RELATIONS = {
    "increases",
    "decreases",
    "equals",
    "differs_from",
    "greater_than",
    "less_than",
    "causes",
    "does_not_cause",
    "associated_with",
    "not_associated_with",
    "predicts",
    "enables",
    "inhibits",
    "contains",
    "supports",
    "contradicts",
    "uses",
    "reports",
    "defines",
    "other",
}
CLAIM_TYPES = {
    "empirical",
    "causal",
    "comparative",
    "associational",
    "methodological",
    "definition",
    "mechanistic",
    "inferential",
    "other",
}
MAX_SOURCE_BYTES = 200 * 1024 * 1024


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8-sig") as handle:
        return json.load(handle)


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(value, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(temp_name, path)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def stable_id(prefix: str, value: str, length: int = 12) -> str:
    return f"{prefix}_{hashlib.sha256(value.encode('utf-8')).hexdigest()[:length]}"


def compact_ws(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def normalized_claim(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).casefold()
    value = re.sub(r"[\W_]+", " ", value, flags=re.UNICODE)
    return compact_ws(value)


def normalized_with_map(text: str) -> tuple[str, list[int], list[int]]:
    """Collapse whitespace and return source spans for every output character."""
    chars: list[str] = []
    starts: list[int] = []
    ends: list[int] = []
    in_ws = False
    for index, char in enumerate(text):
        if char.isspace():
            if not in_ws and chars and chars[-1] != " ":
                chars.append(" ")
                starts.append(index)
                ends.append(index + 1)
            in_ws = True
            if chars and chars[-1] == " ":
                ends[-1] = index + 1
        else:
            chars.append(char)
            starts.append(index)
            ends.append(index + 1)
            in_ws = False
    while chars and chars[0] == " ":
        chars.pop(0)
        starts.pop(0)
        ends.pop(0)
    while chars and chars[-1] == " ":
        chars.pop()
        starts.pop()
        ends.pop()
    return "".join(chars), starts, ends


def normalized_match_with_map(text: str) -> tuple[str, list[int], list[int]]:
    chars: list[str] = []
    starts: list[int] = []
    ends: list[int] = []
    whitespace = False
    replacements = {"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-"}
    for index, original in enumerate(text):
        if original == "\u00ad":
            continue
        if original.isspace():
            if not whitespace and chars:
                chars.append(" ")
                starts.append(index)
                ends.append(index + 1)
            whitespace = True
            if chars and chars[-1] == " ":
                ends[-1] = index + 1
            continue
        whitespace = False
        normalized = unicodedata.normalize("NFKC", replacements.get(original, original)).casefold()
        for char in normalized:
            chars.append(char)
            starts.append(index)
            ends.append(index + 1)
    return "".join(chars), starts, ends


def locate_quote(text: str, quote: str, case_sensitive: bool = True) -> list[dict[str, Any]]:
    """Return all quote matches as original character spans."""
    if not quote:
        return []
    hits: list[dict[str, Any]] = []
    needle = quote if case_sensitive else quote.casefold()
    haystack = text if case_sensitive else text.casefold()
    start = 0
    while True:
        found = haystack.find(needle, start)
        if found < 0:
            break
        hits.append(
            {
                "char_start": found,
                "char_end": found + len(quote),
                "match_kind": "exact" if case_sensitive else "case_insensitive",
            }
        )
        start = found + max(1, len(needle))
    if hits:
        return hits

    norm_quote, _, _ = normalized_with_map(quote)
    if not norm_quote:
        return []
    norm_text, starts, ends = normalized_with_map(text)
    found = 0
    while True:
        position = norm_text.find(norm_quote, found)
        if position < 0:
            break
        hits.append(
            {
                "char_start": starts[position],
                "char_end": ends[position + len(norm_quote) - 1],
                "match_kind": "whitespace_normalized",
            }
        )
        found = position + max(1, len(norm_quote))
    norm_quote, _, _ = normalized_match_with_map(quote)
    norm_text, starts, ends = normalized_match_with_map(text)
    if norm_quote:
        found = 0
        while True:
            position = norm_text.find(norm_quote, found)
            if position < 0:
                break
            hits.append(
                {
                    "char_start": starts[position],
                    "char_end": ends[position + len(norm_quote) - 1],
                    "match_kind": "normalized_unicode",
                }
            )
            found = position + max(1, len(norm_quote))
    return hits


def run_text_command(command: list[str], timeout: int = 60) -> tuple[int, str, str]:
    try:
        completed = subprocess.run(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
            check=False,
        )
        return (
            completed.returncode,
            completed.stdout.decode("utf-8", errors="replace"),
            completed.stderr.decode("utf-8", errors="replace"),
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return 127, "", str(error)


def pdf_page_count(path: Path, warnings: list[str]) -> int | None:
    if shutil.which("pdfinfo"):
        code, stdout, stderr = run_text_command(["pdfinfo", str(path)], timeout=30)
        if code == 0:
            match = re.search(r"^Pages:\s+(\d+)", stdout, flags=re.MULTILINE)
            if match:
                return int(match.group(1))
        elif stderr:
            warnings.append(f"pdfinfo failed: {compact_ws(stderr)[:240]}")
    try:
        from pypdf import PdfReader  # type: ignore

        return len(PdfReader(str(path)).pages)
    except Exception as error:  # optional adapter
        warnings.append(f"PDF page count unavailable: {type(error).__name__}: {error}")
        return None


def extract_pdf_metadata(path: Path, warnings: list[str]) -> dict[str, Any]:
    metadata: dict[str, Any] = {}
    if shutil.which("pdfinfo"):
        code, stdout, _ = run_text_command(["pdfinfo", str(path)], timeout=30)
        if code == 0:
            for line in stdout.splitlines():
                if ":" not in line:
                    continue
                key, value = line.split(":", 1)
                lowered = key.strip().lower()
                if lowered in {"title", "author", "subject", "keywords", "creationdate", "moddate"}:
                    metadata[lowered] = value.strip()
    if not metadata:
        try:
            from pypdf import PdfReader  # type: ignore

            reader_metadata = PdfReader(str(path)).metadata or {}
            for source_key, target_key in (
                ("/Title", "title"),
                ("/Author", "author"),
                ("/Subject", "subject"),
                ("/Keywords", "keywords"),
                ("/CreationDate", "creationdate"),
                ("/ModDate", "moddate"),
            ):
                value = reader_metadata.get(source_key)
                if value:
                    metadata[target_key] = compact_ws(str(value))
        except Exception as error:
            warnings.append(f"PDF metadata unavailable: {type(error).__name__}: {error}")
    return metadata


def extract_pdf_pages(path: Path, ocr_mode: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    warnings: list[str] = []
    methods: list[str] = []
    pages: list[dict[str, Any]] = []
    count = pdf_page_count(path, warnings)

    if shutil.which("pdftotext"):
        methods.append("pdftotext")
        if count:
            page_numbers = range(1, count + 1)
        else:
            page_numbers = range(1, 2)
        for page_number in page_numbers:
            code, stdout, stderr = run_text_command(
                [
                    "pdftotext",
                    "-layout",
                    "-f",
                    str(page_number),
                    "-l",
                    str(page_number),
                    str(path),
                    "-",
                ],
                timeout=60,
            )
            if code == 0:
                pages.append(
                    {
                        "unit_id": f"page-{page_number}",
                        "page": page_number,
                        "text": stdout.replace("\r\n", "\n").replace("\r", "\n"),
                    }
                )
            elif stderr:
                warnings.append(f"pdftotext page {page_number}: {compact_ws(stderr)[:240]}")

    usable_chars = sum(len(page["text"].strip()) for page in pages)
    if usable_chars < max(40, 10 * max(1, count or 1)):
        try:
            from pypdf import PdfReader  # type: ignore

            methods.append("pypdf")
            reader = PdfReader(str(path))
            fallback = []
            for index, page in enumerate(reader.pages, start=1):
                text = page.extract_text() or ""
                fallback.append(
                    {
                        "unit_id": f"page-{index}",
                        "page": index,
                        "text": text.replace("\r\n", "\n").replace("\r", "\n"),
                    }
                )
            if sum(len(page["text"].strip()) for page in fallback) > usable_chars:
                pages = fallback
                usable_chars = sum(len(page["text"].strip()) for page in pages)
        except Exception as error:
            warnings.append(f"pypdf text extraction unavailable: {type(error).__name__}: {error}")

    should_ocr = ocr_mode == "always" or (
        ocr_mode == "auto" and usable_chars < max(40, 10 * max(1, count or 1))
    )
    if should_ocr:
        if shutil.which("pdftoppm") and shutil.which("tesseract"):
            methods.append("pdftoppm+tesseract-ocr")
            with tempfile.TemporaryDirectory(prefix="nanopub-ocr-") as temp_dir:
                prefix = Path(temp_dir) / "page"
                if count == 1:
                    render_command = [
                        "pdftoppm",
                        "-f",
                        "1",
                        "-l",
                        "1",
                        "-r",
                        "180",
                        "-png",
                        "-singlefile",
                        str(path),
                        str(prefix),
                    ]
                else:
                    render_command = [
                        "pdftoppm",
                        "-f",
                        "1",
                        "-l",
                        str(count or 50),
                        "-r",
                        "180",
                        "-png",
                        str(path),
                        str(prefix),
                    ]
                code, _, stderr = run_text_command(render_command, timeout=180)
                if code == 0:
                    image_paths = sorted(Path(temp_dir).glob("page*.png"))
                    ocr_pages = []
                    for page_number, image_path in enumerate(image_paths, start=1):
                        code, stdout, stderr = run_text_command(
                            ["tesseract", str(image_path), "stdout", "-l", "eng+chi_sim"],
                            timeout=120,
                        )
                        if code != 0:
                            code, stdout, stderr = run_text_command(
                                ["tesseract", str(image_path), "stdout", "-l", "eng"],
                                timeout=120,
                            )
                        if code == 0 and stdout.strip():
                            ocr_pages.append(
                                {
                                    "unit_id": f"page-{page_number}",
                                    "page": page_number,
                                    "text": stdout.replace("\r\n", "\n").replace("\r", "\n"),
                                    "ocr": True,
                                }
                            )
                    if ocr_pages:
                        pages = ocr_pages
                        usable_chars = sum(len(page["text"].strip()) for page in pages)
                elif stderr:
                    warnings.append(f"PDF OCR rendering failed: {compact_ws(stderr)[:240]}")
        else:
            warnings.append("PDF has little text and OCR tools are unavailable")

    if not pages:
        warnings.append("No readable PDF pages were produced")
    if usable_chars == 0:
        warnings.append("No text layer or OCR text is available")
    extraction = {
        "status": "ok" if usable_chars else "failed",
        "methods": sorted(set(methods)),
        "page_count": count,
        "usable_characters": usable_chars,
        "warnings": warnings,
    }
    return pages, extraction


def extract_docx(path: Path) -> list[dict[str, Any]]:
    chunks: list[str] = []
    with zipfile.ZipFile(path) as archive:
        names = [
            "word/document.xml",
            *sorted(name for name in archive.namelist() if re.match(r"word/header\d+\.xml$", name)),
            *sorted(name for name in archive.namelist() if re.match(r"word/footer\d+\.xml$", name)),
        ]
        for name in names:
            if name not in archive.namelist():
                continue
            root = ElementTree.fromstring(archive.read(name))
            paragraphs: list[str] = []
            for paragraph in root.iter():
                if paragraph.tag.endswith("}p"):
                    text = "".join(
                        node.text or "" for node in paragraph.iter() if node.tag.endswith("}t")
                    )
                    if text.strip():
                        paragraphs.append(text)
            if paragraphs:
                chunks.append("\n\n".join(paragraphs))
    text = "\n\n".join(chunks)
    return [{"unit_id": "document-1", "page": None, "text": text, "note": "DOCX has no stable page field"}]


def flatten_json(value: Any, prefix: str = "$") -> Iterable[tuple[str, Any]]:
    if isinstance(value, dict):
        for key, child in value.items():
            yield from flatten_json(child, f"{prefix}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from flatten_json(child, f"{prefix}[{index}]")
    else:
        yield prefix, value


def html_to_text(value: str) -> str:
    value = re.sub(r"(?is)<(script|style).*?</\1>", " ", value)
    value = re.sub(r"(?i)<br\s*/?>", "\n", value)
    value = re.sub(r"(?i)</(p|div|li|tr|h[1-6])>", "\n", value)
    value = re.sub(r"(?s)<[^>]+>", " ", value)
    return html.unescape(value)


def extract_units(path: Path, ocr_mode: str = "auto") -> tuple[list[dict[str, Any]], dict[str, Any]]:
    suffix = path.suffix.lower()
    warnings: list[str] = []
    metadata: dict[str, Any] = {}
    if suffix == ".pdf":
        metadata = extract_pdf_metadata(path, warnings)
        units, extraction = extract_pdf_pages(path, ocr_mode)
        extraction["warnings"].extend(warnings)
        extraction["pdf_metadata"] = metadata
        return units, extraction
    if suffix == ".docx":
        units = extract_docx(path)
        return units, {
            "status": "ok" if any(unit["text"].strip() for unit in units) else "failed",
            "methods": ["zipfile+document.xml"],
            "warnings": ["DOCX page boundaries are unavailable; use paragraph/section locators."],
        }
    if suffix == ".json":
        data = read_json(path)
        units = [
            {
                "unit_id": stable_id("unit", json_path),
                "page": None,
                "json_path": json_path,
                "text": value if isinstance(value, str) else json.dumps(value, ensure_ascii=False),
            }
            for json_path, value in flatten_json(data)
        ]
        return units, {"status": "ok", "methods": ["json-path-flattening"], "warnings": []}
    if suffix == ".jsonl":
        units = []
        with path.open("r", encoding="utf-8-sig") as handle:
            for line_number, line in enumerate(handle, start=1):
                if not line.strip():
                    continue
                try:
                    value = json.loads(line)
                    text = json.dumps(value, ensure_ascii=False)
                except json.JSONDecodeError:
                    text = line.strip()
                    warnings.append(f"JSONL line {line_number} is not valid JSON; indexed as text")
                units.append(
                    {
                        "unit_id": f"row-{line_number}",
                        "page": None,
                        "row": line_number,
                        "text": text,
                    }
                )
        return units, {"status": "ok", "methods": ["jsonl-lines"], "warnings": warnings}
    if suffix in {".csv", ".tsv"}:
        delimiter = "\t" if suffix == ".tsv" else ","
        units = []
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle, delimiter=delimiter)
            for row_number, row in enumerate(reader, start=2):
                text = json.dumps(row, ensure_ascii=False, separators=(",", ":"))
                units.append(
                    {
                        "unit_id": f"row-{row_number}",
                        "page": None,
                        "row": row_number,
                        "text": text,
                    }
                )
        return units, {"status": "ok", "methods": ["csv-rows"], "warnings": []}
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    if suffix in {".html", ".htm"}:
        text = html_to_text(text)
    return [
        {"unit_id": "document-1", "page": None, "text": text}
    ], {"status": "ok", "methods": ["utf8-text"], "warnings": []}


def segment_text(text: str) -> list[dict[str, Any]]:
    """Create conservative paragraph-like spans with original offsets."""
    segments: list[dict[str, Any]] = []
    heading_pattern = re.compile(
        r"^\s*(?:#{1,6}\s+.+|\d+(?:\.\d+)*\s+\S.{0,120}|[A-Z][A-Z0-9 &:/()_-]{2,100})\s*$"
    )
    section = None
    cursor = 0
    blocks = re.finditer(r"(?s)(?:\S(?:.*?\S)?)(?=\n\s*\n|\Z)", text)
    paragraph_number = 0
    for block in blocks:
        block_text = block.group(0)
        local_start = 0
        pieces = re.finditer(r"(?s)[^\n]*(?:\n(?!\s*\n)[^\n]*)*", block_text)
        for piece in pieces:
            value = piece.group(0)
            if not value.strip():
                continue
            start = block.start() + local_start
            end = block.start() + local_start + len(value)
            paragraph_number += 1
            if heading_pattern.match(value):
                section = compact_ws(value.lstrip("#").strip())
            segments.append(
                {
                    "segment_id": stable_id("seg", f"{start}:{end}:{value[:80]}"),
                    "kind": "paragraph",
                    "paragraph": paragraph_number,
                    "section": section,
                    "char_start": start,
                    "char_end": end,
                    "text": value,
                }
            )
            local_start = piece.end()
        cursor = block.end()
    if not segments and text:
        segments.append(
            {
                "segment_id": stable_id("seg", text[:120]),
                "kind": "document",
                "paragraph": 1,
                "section": None,
                "char_start": 0,
                "char_end": len(text),
                "text": text,
            }
        )
    return segments


def discover_files(roots: list[Path], explicit: list[Path]) -> list[Path]:
    candidates: list[Path] = []
    for path in explicit:
        if path.is_file() and path.suffix.lower() in SUPPORTED:
            candidates.append(path)
        elif path.is_dir():
            roots.append(path)
    for root in roots:
        if not root.exists():
            continue
        if root.is_file():
            if root.suffix.lower() in SUPPORTED:
                candidates.append(root)
            continue
        for path in root.rglob("*"):
            try:
                if (
                    path.is_file()
                    and not path.is_symlink()
                    and path.suffix.lower() in SUPPORTED
                    and path.name not in IGNORED_NAMES
                    and path.name != "claims.jsonl"
                    and not (
                        path.suffix.lower() in {".json", ".jsonl"}
                        and (
                            path.name.startswith("result")
                            or path.name.startswith("source-index")
                            or path.name.startswith("baseline")
                            or "comparison" in path.name
                        )
                    )
                    and not any(part.startswith(".") for part in path.parts if part not in {".", ".."})
                ):
                    candidates.append(path)
            except OSError:
                continue
    deduped: dict[str, Path] = {}
    for path in candidates:
        try:
            resolved = path.resolve()
            deduped[str(resolved).casefold()] = resolved
        except OSError:
            deduped[str(path)] = path
    return sorted(deduped.values(), key=lambda item: str(item).casefold())


def relative_or_absolute(path: Path, roots: list[Path]) -> str:
    for root in roots:
        try:
            return str(path.resolve().relative_to(root.resolve())).replace("\\", "/")
        except (OSError, ValueError):
            continue
    return str(path)


def build_source_index(path: Path, roots: list[Path], ocr_mode: str) -> dict[str, Any]:
    if path.stat().st_size > MAX_SOURCE_BYTES:
        return {
            "source_id": stable_id("src", str(path.resolve()), 16),
            "path": relative_or_absolute(path, roots),
            "sha256": sha256_file(path),
            "media_type": path.suffix.lower().lstrip("."),
            "extraction": {"status": "skipped", "warnings": ["file exceeds 200 MiB"]},
            "units": [],
            "segments": [],
        }
    units, extraction = extract_units(path, ocr_mode)
    for unit in units:
        unit["text"] = unit.get("text", "").replace("\r\n", "\n").replace("\r", "\n")
        unit["char_count"] = len(unit["text"])
        unit["segments"] = segment_text(unit["text"])
    source_id = stable_id("src", f"{path.resolve()}:{sha256_file(path)}", 16)
    digest = sha256_file(path)
    for unit in units:
        unit["unit_id"] = f"{source_id}:{unit['unit_id']}"
        for segment in unit["segments"]:
            segment["segment_id"] = f"{source_id}:{segment['segment_id']}"
            segment["unit_id"] = unit["unit_id"]
            segment["page"] = unit.get("page")
            segment["json_path"] = unit.get("json_path")
            segment["row"] = unit.get("row")
    warning_count = len(extraction.get("warnings", []))
    pdf_metadata = extraction.get("pdf_metadata") if isinstance(extraction, dict) else {}
    if not isinstance(pdf_metadata, dict):
        pdf_metadata = {}
    title = compact_ws(str(pdf_metadata.get("title") or "")) or None
    author_text = compact_ws(str(pdf_metadata.get("author") or ""))
    authors = [
        item.strip()
        for item in re.split(r";|\band\b|，|、", author_text)
        if item.strip()
    ]
    creation_date = str(pdf_metadata.get("creationdate") or "")
    year_match = re.search(r"(19|20)\d{2}", creation_date)
    front_matter = "\n".join(
        unit.get("text", "") for unit in units[: min(2, len(units))]
    )
    doi_candidates = list(
        dict.fromkeys(
            re.findall(r"\b10\.\d{4,9}/[-._;()/:A-Z0-9]+\b", front_matter, flags=re.IGNORECASE)
        )
    )
    year_candidates = list(dict.fromkeys(re.findall(r"\b(?:19|20)\d{2}\b", front_matter)))[:10]
    identifiers = {"doi": doi_candidates[0]} if len(doi_candidates) == 1 else {}
    return {
        "source_id": source_id,
        "path": relative_or_absolute(path, roots),
        "path_absolute": str(path.resolve()),
        "filename": path.name,
        "sha256": digest,
        "media_type": path.suffix.lower().lstrip(".") or "text",
        "extraction": extraction,
        "metadata": {
            "title": title,
            "authors": authors,
            "year": int(year_match.group(0)) if year_match else None,
            "version": "input-version",
            "identifiers": identifiers,
        },
        "metadata_candidates": {
            "doi": doi_candidates,
            "years_in_front_matter": year_candidates,
        },
        "units": units,
        "segments": [segment for unit in units for segment in unit["segments"]],
        "warning_count": warning_count,
    }


def parse_contract(case: dict[str, Any] | None) -> tuple[Any, list[str]]:
    if not case:
        return None, []
    contract = None
    contract_keys = (
        "output_contract",
        "output_schema",
        "expected_output",
        "expected_outputs",
        "result_contract",
        "answer_schema",
    )
    def find_contract(node: Any, depth: int = 0) -> Any:
        if depth > 5:
            return None
        if isinstance(node, dict):
            for key in contract_keys:
                if key in node and node[key] is not None:
                    return node[key]
            for value in node.values():
                found = find_contract(value, depth + 1)
                if found is not None:
                    return found
        elif isinstance(node, list):
            for value in node:
                found = find_contract(value, depth + 1)
                if found is not None:
                    return found
        return None
    contract = find_contract(case)
    if contract is None:
        for key in ("required_outputs", "answer_fields"):
            if key in case:
                contract = case[key]
                break
    required: list[str] = []
    if isinstance(contract, dict):
        for key in ("required_fields", "required", "fields", "answer_fields", "required_outputs"):
            value = contract.get(key)
            if isinstance(value, list):
                for item in value:
                    if isinstance(item, (str, int)):
                        required.append(str(item))
                    elif isinstance(item, dict) and isinstance(item.get("name"), str):
                        required.append(item["name"])
        properties = contract.get("properties")
        if isinstance(properties, dict):
            required.extend(str(key) for key in properties)
        elif not any(
            key in contract
            for key in (
                "required_fields",
                "required",
                "fields",
                "properties",
                "type",
                "description",
                "$schema",
            )
        ):
            required.extend(str(key) for key in contract)
    elif isinstance(contract, list):
        for item in contract:
            if isinstance(item, str):
                required.append(item)
            elif isinstance(item, dict) and isinstance(item.get("name"), str):
                required.append(item["name"])
    return contract, list(dict.fromkeys(required))


def infer_case_id(case: dict[str, Any] | None, path: Path | None) -> str:
    if case:
        for key in ("case_id", "task_id", "id", "slug"):
            value = case.get(key)
            if isinstance(value, (str, int)) and str(value).strip():
                return str(value)
        def find_identity(node: Any, depth: int = 0) -> str | None:
            if depth > 5:
                return None
            if isinstance(node, dict):
                for key in ("case_id", "task_id"):
                    value = node.get(key)
                    if isinstance(value, (str, int)) and str(value).strip():
                        return str(value)
                for value in node.values():
                    found = find_identity(value, depth + 1)
                    if found:
                        return found
            elif isinstance(node, list):
                for value in node:
                    found = find_identity(value, depth + 1)
                    if found:
                        return found
            return None
        found = find_identity(case)
        if found:
            return found
    if path:
        return path.parent.name or "case"
    return "case"


def input_manifest(case_path: Path | None, task_path: Path | None, input_root: Path | None) -> dict[str, Any]:
    manifest: dict[str, Any] = {
        "case_json": None,
        "task_md": None,
        "files": [],
        "warnings": [],
    }
    for key, path in (("case_json", case_path), ("task_md", task_path)):
        if path and path.exists():
            manifest[key] = {
                "path": str(path),
                "bytes": path.stat().st_size,
                "sha256": sha256_file(path),
            }
        elif path:
            manifest["warnings"].append(f"{key} not found: {path}")
    if input_root and input_root.exists():
        for path in sorted(input_root.rglob("*")):
            if not path.is_file() or path.is_symlink():
                continue
            try:
                manifest["files"].append(
                    {
                        "path": str(path.relative_to(input_root)).replace("\\", "/"),
                        "bytes": path.stat().st_size,
                        "sha256": sha256_file(path),
                    }
                )
            except OSError as error:
                manifest["warnings"].append(f"cannot hash {path}: {error}")
    return manifest


def base_result(case_id: str, case: dict[str, Any] | None) -> dict[str, Any]:
    contract, required = parse_contract(case)
    return {
        "schema_version": SCHEMA_VERSION,
        "case_id": case_id,
        "status": "partial",
        "status_detail": "Initialized before claim extraction.",
        "output_contract": contract,
        "required_contract_fields": required,
        "contract_coverage": {
            "required": required,
            "provided": [],
            "missing": required,
            "complete": not required,
        },
        "answer": {},
        "answer_claim_map": {},
        "claims": [],
        "sources": [],
        "uncertainties": [],
        "conflicts": [],
        "quality_checks": {
            "passed": False,
            "errors": [],
            "warnings": ["Extraction has not been finalized."],
            "checks": {},
        },
        "change_log": [],
        "generated_at": utc_now(),
    }


def append_change(result: dict[str, Any], event: str, detail: str) -> None:
    result.setdefault("change_log", []).append(
        {"timestamp": utc_now(), "event": event, "detail": detail}
    )


def command_init(args: argparse.Namespace) -> int:
    case_path = Path(args.case)
    task_path = Path(args.task)
    if not case_path.exists():
        raise SystemExit(f"case file does not exist: {case_path}")
    case = read_json(case_path)
    result = base_result(infer_case_id(case, case_path), case)
    result["input_manifest"] = input_manifest(case_path, task_path, Path(args.input_root))
    result["status_detail"] = "Honest partial skeleton created; claims and evidence are pending."
    append_change(result, "initialized", "Created partial result before reading/extracting sources.")
    write_json(Path(args.out), result)
    print(
        json.dumps(
            {
                "status": "initialized",
                "case_id": result["case_id"],
                "result": str(Path(args.out).resolve()),
                "required_contract_fields": result["required_contract_fields"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def command_index(args: argparse.Namespace) -> int:
    explicit = [Path(value) for value in args.paths]
    roots = [Path(args.input_root), *[Path(value) for value in args.search_root]]
    files = discover_files(roots, explicit)
    if not files:
        raise SystemExit("No supported source files found.")
    sources = []
    all_segments = []
    warnings = []
    for path in files:
        try:
            source = build_source_index(path, [Path(args.input_root), *roots], args.ocr)
            sources.append(source)
            all_segments.extend(source["segments"])
            for warning in source.get("extraction", {}).get("warnings", []):
                warnings.append(f"{source['path']}: {warning}")
        except Exception as error:
            warnings.append(f"{path}: extraction failed: {type(error).__name__}: {error}")
    index = {
        "schema_version": INDEX_SCHEMA_VERSION,
        "generated_at": utc_now(),
        "input_root": str(Path(args.input_root).resolve()),
        "sources": sources,
        "segments": all_segments,
        "warnings": warnings,
        "counts": {
            "sources": len(sources),
            "segments": len(all_segments),
            "empty_sources": sum(
                1
                for source in sources
                if not any(unit.get("text", "").strip() for unit in source.get("units", []))
            ),
        },
    }
    write_json(Path(args.out), index)
    print(
        json.dumps(
            {
                "status": "indexed",
                "out": str(Path(args.out).resolve()),
                "counts": index["counts"],
                "warnings": warnings[:20],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if index["counts"]["sources"] else 2


def search_tokens(value: str) -> set[str]:
    value = value.casefold()
    latin = re.findall(r"[a-z0-9][a-z0-9_.+-]{1,}", value)
    cjk = re.findall(r"[\u3400-\u9fff]", value)
    bigrams = [value[index : index + 2] for index in range(max(0, len(value) - 1)) if value[index : index + 2].strip()]
    return set(latin + cjk + bigrams)


def command_search(args: argparse.Namespace) -> int:
    index = read_json(Path(args.index))
    query_tokens = search_tokens(args.query)
    if not query_tokens:
        raise SystemExit("Query has no searchable terms.")
    ranked = []
    phrase = args.query.casefold()
    for segment in index.get("segments", []):
        text = segment.get("text", "")
        tokens = search_tokens(text)
        overlap = len(query_tokens & tokens)
        if not overlap:
            continue
        phrase_bonus = 5 if phrase in text.casefold() else 0
        density = overlap / max(1, len(query_tokens))
        ranked.append(
            (
                overlap + phrase_bonus + density,
                segment,
                overlap,
            )
        )
    ranked.sort(key=lambda item: (item[0], -len(item[1].get("text", ""))), reverse=True)
    results = []
    for score, segment, overlap in ranked[: args.limit]:
        text = segment.get("text", "")
        lowered = text.casefold()
        position = lowered.find(phrase)
        if position < 0:
            position = max(0, len(text) // 4)
        start = max(0, position - 160)
        end = min(len(text), position + max(len(args.query), 1) + 360)
        results.append(
            {
                "score": round(score, 4),
                "overlap_terms": overlap,
                "segment_id": segment.get("segment_id"),
                "source_id": segment.get("source_id")
                or str(segment.get("unit_id", "")).split(":", 1)[0],
                "unit_id": segment.get("unit_id"),
                "location": {
                    key: segment.get(key)
                    for key in ("page", "section", "paragraph", "char_start", "char_end", "row", "json_path")
                    if segment.get(key) is not None
                },
                "snippet": text[start:end].strip(),
            }
        )
    print(json.dumps({"query": args.query, "count": len(results), "results": results}, ensure_ascii=False, indent=2))
    return 0 if results else 1


def source_by_id(index: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {source["source_id"]: source for source in index.get("sources", [])}


def segment_for_span(source: dict[str, Any], unit_id: str, char_start: int, char_end: int) -> dict[str, Any] | None:
    candidates = []
    for unit in source.get("units", []):
        if unit.get("unit_id") != unit_id:
            continue
        for segment in unit.get("segments", []):
            if segment["char_start"] <= char_start < max(segment["char_end"], segment["char_start"] + 1):
                candidates.append(segment)
        break
    return candidates[0] if candidates else None


def anchor_evidence(item: dict[str, Any], index: dict[str, Any]) -> tuple[dict[str, Any], list[str], list[str]]:
    warnings: list[str] = []
    errors: list[str] = []
    quote = str(item.get("quote") or "")
    source_id = str(item.get("source_id") or "")
    sources = source_by_id(index)
    if len(compact_ws(quote)) < 8:
        errors.append("evidence quote is too short for independent verification")
    if len(quote) > 2000:
        errors.append(
            f"evidence quote is {len(quote)} characters; select a minimal sufficient span or document an explicit exception"
        )
    elif len(quote) > 700:
        warnings.append(
            f"evidence quote is {len(quote)} characters; verify that a shorter contiguous span is not sufficient"
        )
    if source_id not in sources:
        errors.append(f"unknown source_id: {source_id or '<empty>'}")
        return dict(item, location={}, anchored=False), warnings, errors
    source = sources[source_id]
    page_hint = item.get("page")
    unit_hint = item.get("unit_id")
    hits = []
    for unit in source.get("units", []):
        if unit_hint and unit.get("unit_id") != unit_hint:
            continue
        if page_hint is not None and unit.get("page") != page_hint:
            continue
        for hit in locate_quote(unit.get("text", ""), quote, case_sensitive=True):
            hits.append((unit, hit))
    if not hits:
        for unit in source.get("units", []):
            if unit_hint and unit.get("unit_id") != unit_hint:
                continue
            if page_hint is not None and unit.get("page") != page_hint:
                continue
            for hit in locate_quote(unit.get("text", ""), quote, case_sensitive=False):
                hit["match_kind"] = "case_insensitive"
                hits.append((unit, hit))
    if not hits:
        errors.append(f"quote not found in source {source_id}: {quote[:120]!r}")
        return dict(item, location={}, anchored=False), warnings, errors
    hits.sort(key=lambda pair: (pair[1]["char_start"], str(pair[0].get("page") or "")))
    if len(hits) > 1:
        locations = [
            {
                "page": unit.get("page"),
                "row": unit.get("row"),
                "json_path": unit.get("json_path"),
                "char_start": hit["char_start"],
            }
            for unit, hit in hits[:5]
        ]
        warnings.append(f"quote has {len(hits)} matches; first match selected: {locations}")
    unit, hit = hits[0]
    if hit["match_kind"] != "exact":
        warnings.append(f"quote matched only after normalization: {hit['match_kind']}")
    segment = segment_for_span(source, unit["unit_id"], hit["char_start"], hit["char_end"])
    location = {
        "page": unit.get("page"),
        "page_label": f"p.{unit.get('page')}" if unit.get("page") else None,
        "section": segment.get("section") if segment else None,
        "paragraph": segment.get("paragraph") if segment else None,
        "char_start": hit["char_start"],
        "char_end": hit["char_end"],
        "unit_id": unit["unit_id"],
        "row": unit.get("row"),
        "json_path": unit.get("json_path"),
    }
    anchored = {
        **item,
        "evidence_id": str(item.get("evidence_id") or stable_id("ev", f"{source_id}:{unit['unit_id']}:{hit['char_start']}:{quote}")),
        "quote": quote,
        "source_id": source_id,
        "location": location,
        "anchored": True,
        "match_kind": hit["match_kind"],
        "quote_sha256": hashlib.sha256(quote.encode("utf-8")).hexdigest(),
        "quote_characters": len(quote),
        "minimality": "compact"
        if len(quote) <= 360
        else "review"
        if len(quote) <= 700
        else "long",
    }
    return anchored, warnings, errors


def atomicity_check(assertion: str) -> list[str]:
    warnings = []
    sentence_ends = len(re.findall(r"[.!?。！？](?=\s|$)", assertion))
    if sentence_ends > 1:
        warnings.append("assertion contains multiple sentence terminators")
    if re.search(r"[;；]\s*\S", assertion):
        warnings.append("assertion contains semicolon-separated clauses")
    if len(re.findall(r"\b(?:and|while|whereas)\b|并且|同时|以及|而", assertion, flags=re.IGNORECASE)) >= 3:
        warnings.append("assertion has several coordination markers")
    if len(re.findall(r"\d+(?:\.\d+)?", assertion)) > 3:
        warnings.append("assertion contains many numeric values; check whether it is one unit")
    return warnings


def clean_source_metadata(source: dict[str, Any], overrides: dict[str, Any] | None) -> dict[str, Any]:
    metadata = dict(source.get("metadata") or {})
    if overrides:
        for key, value in overrides.items():
            if key not in {"source_id", "path", "sha256"}:
                metadata[key] = value
    return metadata


def metadata_issues(metadata: dict[str, Any]) -> list[str]:
    issues = []
    if not metadata.get("title"):
        issues.append("source metadata title is missing")
    if not metadata.get("authors"):
        issues.append("source metadata authors are missing")
    if not metadata.get("year"):
        issues.append("source metadata year is missing")
    if not metadata.get("identifiers"):
        issues.append("source metadata identifiers are missing")
    return issues


def contradiction_checks(claims: list[dict[str, Any]]) -> list[dict[str, Any]]:
    conflicts = []
    for first_index, first in enumerate(claims):
        for second in claims[first_index + 1 :]:
            if first.get("duplicate_of") or second.get("duplicate_of"):
                continue
            first_key = (
                normalized_claim(str(first.get("subject") or "")),
                first.get("relation"),
                normalized_claim(str(first.get("object") or "")),
            )
            second_key = (
                normalized_claim(str(second.get("subject") or "")),
                second.get("relation"),
                normalized_claim(str(second.get("object") or "")),
            )
            if first_key == second_key and first.get("polarity") != second.get("polarity"):
                conflicts.append(
                    {
                        "type": "possible_contradiction",
                        "claim_ids": [first["claim_id"], second["claim_id"]],
                        "reason": "same normalized subject/relation/object with different polarity",
                        "resolution": "unresolved",
                    }
                )
    return conflicts


def numeric_tokens(value: Any) -> set[str]:
    text = json.dumps(value, ensure_ascii=False) if not isinstance(value, str) else value
    return set(re.findall(r"(?<![A-Za-z])\d+(?:\.\d+)?(?:[eE][+-]?\d+)?%?", text))


def write_trig(result: dict[str, Any], output_path: Path) -> None:
    base = f"https://evidence.example/nanopub/{result['case_id']}"

    def literal(value: Any) -> str:
        return json.dumps(value, ensure_ascii=False)

    lines = [
        "@prefix np: <http://www.nanopub.org/nschema#> .",
        "@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .",
        "@prefix prov: <http://www.w3.org/ns/prov#> .",
        "",
    ]
    for claim in result.get("claims", []):
        claim_uri = f"{base}/{claim['claim_id']}"
        head = f"{claim_uri}/Head"
        assertion = f"{claim_uri}/Assertion"
        provenance = f"{claim_uri}/Provenance"
        publication = f"{claim_uri}/PublicationInfo"
        lines.extend(
            [
                f"<{claim_uri}> {{",
                f"  <{head}> a np:Head; np:hasAssertion <{assertion}>; np:hasProvenance <{provenance}>; np:hasPublicationInfo <{publication}> .",
                "}",
                f"<{assertion}> {{",
                f"  <{claim_uri}/statement> a rdf:Statement;",
                f"    rdf:subject {literal(claim.get('subject'))};",
                f"    rdf:predicate {literal(claim.get('relation'))};",
                f"    rdf:object {literal(claim.get('object'))};",
                f"    prov:value {literal(claim.get('value'))} .",
                "}",
                f"<{provenance}> {{",
            ]
        )
        for evidence in claim.get("evidence", []):
            evidence_id = evidence.get("evidence_id") or stable_id("ev", evidence.get("quote", ""))
            lines.append(
                f"  <{claim_uri}/evidence/{evidence_id}> prov:value {literal(evidence.get('quote'))}; "
                f"prov:wasDerivedFrom <urn:source:{evidence.get('source_id')}> ."
            )
        lines.extend(
            [
                "}",
                f"<{publication}> {{",
                f"  <{claim_uri}/confidence> prov:value {claim.get('confidence', 0.0)} .",
                "}",
                "",
            ]
        )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def command_finalize(args: argparse.Namespace) -> int:
    index_path = Path(args.index)
    claims_path = Path(args.claims)
    case_path = Path(args.case)
    if not index_path.exists():
        raise SystemExit(f"source index does not exist: {index_path}")
    if not claims_path.exists():
        raise SystemExit(f"claims input does not exist: {claims_path}")
    if not case_path.exists():
        raise SystemExit(f"case file does not exist: {case_path}")
    index = read_json(index_path)
    claims_input = read_json(claims_path)
    case = read_json(case_path)
    result = base_result(infer_case_id(case, case_path), case)
    result["input_manifest"] = input_manifest(case_path, Path(args.task), Path(args.input_root))
    result["source_index"] = {
        "path": str(index_path.resolve()),
        "sha256": sha256_file(index_path),
        "schema_version": index.get("schema_version"),
        "counts": index.get("counts", {}),
    }
    result["status"] = str(claims_input.get("status") or "partial")
    result["status_detail"] = str(claims_input.get("status_detail") or "")

    source_overrides = claims_input.get("source_metadata") or {}
    if isinstance(source_overrides, list):
        source_overrides = {
            str(item.get("source_id")): item
            for item in source_overrides
            if isinstance(item, dict) and item.get("source_id")
        }
    sources = []
    errors: list[str] = []
    warnings: list[str] = []
    incomplete_metadata = []
    used_source_ids = set()
    for source in index.get("sources", []):
        metadata = clean_source_metadata(source, source_overrides.get(source["source_id"]))
        issues = metadata_issues(metadata)
        if issues:
            incomplete_metadata.extend(f"{source['path']}: {issue}" for issue in issues)
        sources.append(
            {
                "source_id": source["source_id"],
                "path": source["path"],
                "filename": source.get("filename"),
                "sha256": source["sha256"],
                "media_type": source.get("media_type"),
                "metadata": metadata,
                "metadata_candidates": source.get("metadata_candidates", {}),
                "extraction": source.get("extraction"),
                "metadata_complete": not issues,
            }
        )
    source_lookup = {source["source_id"]: source for source in sources}

    claims = []
    raw_claims = claims_input.get("claims")
    if not isinstance(raw_claims, list):
        errors.append("claims-input.claims must be a list")
        raw_claims = []
    seen_claim_text: dict[str, str] = {}
    for claim_index, raw_claim in enumerate(raw_claims, start=1):
        if not isinstance(raw_claim, dict):
            errors.append(f"claim {claim_index} is not an object")
            continue
        assertion = str(raw_claim.get("assertion") or "").strip()
        if not assertion:
            errors.append(f"claim {claim_index} has no assertion")
            continue
        claim_warnings = atomicity_check(assertion)
        warnings.extend(f"claim {claim_index}: {warning}" for warning in claim_warnings)
        normalized = normalized_claim(assertion)
        duplicate_of = None
        if normalized in seen_claim_text:
            duplicate_of = seen_claim_text[normalized]
        else:
            seen_claim_text[normalized] = str(raw_claim.get("claim_id") or f"c{claim_index:03d}")
        evidence_items = raw_claim.get("evidence")
        if not isinstance(evidence_items, list):
            evidence_items = []
        if not evidence_items:
            errors.append(f"claim {claim_index} has no evidence")
        anchored_evidence = []
        for evidence_index, item in enumerate(evidence_items, start=1):
            if not isinstance(item, dict):
                errors.append(f"claim {claim_index} evidence {evidence_index} is not an object")
                continue
            anchored, evidence_warnings, evidence_errors = anchor_evidence(item, index)
            warnings.extend(f"claim {claim_index}: {warning}" for warning in evidence_warnings)
            errors.extend(f"claim {claim_index}: {error}" for error in evidence_errors)
            anchored_evidence.append(anchored)
            if anchored.get("source_id"):
                used_source_ids.add(anchored["source_id"])
        support = str(raw_claim.get("support") or "").strip().lower()
        supports = {str(item.get("support") or "").lower() for item in anchored_evidence}
        if support not in SUPPORT_VALUES:
            if "indirect" in supports:
                support = "indirect"
            elif "direct" in supports:
                support = "direct"
            elif supports:
                support = sorted(supports)[0]
        if support not in SUPPORT_VALUES:
            errors.append(f"claim {claim_index} support must be direct or indirect")
        if support in SUPPORT_VALUES:
            for evidence in anchored_evidence:
                if evidence.get("support") not in SUPPORT_VALUES:
                    evidence["support"] = support
        relation = str(raw_claim.get("relation") or "other")
        claim_type = str(raw_claim.get("claim_type") or "other")
        polarity = str(raw_claim.get("polarity") or "positive")
        confidence = raw_claim.get("confidence", 0.5)
        try:
            confidence = float(confidence)
        except (TypeError, ValueError):
            confidence = 0.5
            warnings.append(f"claim {claim_index}: invalid confidence reset to 0.5")
        if not 0 <= confidence <= 1:
            confidence = min(1.0, max(0.0, confidence))
            warnings.append(f"claim {claim_index}: confidence clamped to [0,1]")
        if relation not in RELATIONS:
            warnings.append(f"claim {claim_index}: relation {relation!r} is not in the controlled vocabulary")
        if claim_type not in CLAIM_TYPES:
            warnings.append(f"claim {claim_index}: claim_type {claim_type!r} is not in the controlled vocabulary")
        if support == "indirect" and not raw_claim.get("premises"):
            errors.append(f"claim {claim_index}: indirect claim needs explicit premises")
        if not raw_claim.get("subject"):
            warnings.append(f"claim {claim_index}: subject is missing")
        if not raw_claim.get("object") and not raw_claim.get("value"):
            warnings.append(f"claim {claim_index}: object/value is missing")
        claim_id = str(
            raw_claim.get("claim_id")
            or stable_id("c-", f"{result['case_id']}:{assertion}", 10)
        )
        measurement = raw_claim.get("measurement")
        if measurement is not None and not isinstance(measurement, dict):
            warnings.append(f"claim {claim_index}: measurement must be an object or null")
            measurement = None
        evidence_numeric_text = " ".join(
            str(item.get("quote") or "") for item in anchored_evidence
        ) + " " + " ".join(str(item) for item in (raw_claim.get("premises") or []))
        checked_numbers = numeric_tokens(
            {
                "assertion": assertion,
                "value": raw_claim.get("value"),
                "measurement": measurement,
            }
        )
        unsupported_numbers = sorted(
            number for number in checked_numbers if number not in evidence_numeric_text
        )
        if unsupported_numbers:
            warnings.append(
                f"claim {claim_index}: numeric values absent from direct evidence/premises: {unsupported_numbers}"
            )
        evidence_ids = [item.get("evidence_id") for item in anchored_evidence if item.get("evidence_id")]
        claim_source_ids = sorted(
            {item.get("source_id") for item in anchored_evidence if item.get("source_id")}
        )
        claim_metadata_complete = bool(claim_source_ids) and all(
            source_lookup.get(source_id, {}).get("metadata_complete", False)
            for source_id in claim_source_ids
        )
        quote_lengths = [
            len(item.get("quote", "")) for item in anchored_evidence if item.get("quote")
        ]
        all_anchored = bool(anchored_evidence) and all(
            item.get("anchored") for item in anchored_evidence
        )
        review_reasons = []
        if claim_warnings:
            review_reasons.append("compound_or_broad_assertion")
        if not all_anchored:
            review_reasons.append("evidence_not_anchored")
        if any(length > 700 for length in quote_lengths):
            review_reasons.append("long_evidence_span")
        if not claim_metadata_complete:
            review_reasons.append("incomplete_provenance")
        if support == "indirect" and not raw_claim.get("premises"):
            review_reasons.append("indirect_without_premises")
        if unsupported_numbers:
            review_reasons.append("numeric_evidence_mismatch")
        if measurement is not None:
            missing_measurement_fields = [
                key
                for key in ("value", "unit", "statistic")
                if measurement.get(key) in (None, "")
            ]
            if missing_measurement_fields:
                review_reasons.append("measurement_incomplete")
                warnings.append(
                    f"claim {claim_index}: measurement fields missing: {missing_measurement_fields}"
                )
        review_status = "verified" if not review_reasons else "needs_review"
        claims.append(
            {
                "claim_id": claim_id,
                "assertion": assertion,
                "language": str(raw_claim.get("language") or "source-language"),
                "subject": raw_claim.get("subject"),
                "relation": relation,
                "object": raw_claim.get("object"),
                "value": raw_claim.get("value"),
                "measurement": measurement,
                "conditions": list(raw_claim.get("conditions") or []),
                "population_or_sample": raw_claim.get("population_or_sample"),
                "polarity": polarity,
                "claim_type": claim_type,
                "support": support,
                "evidence": anchored_evidence,
                "evidence_ids": evidence_ids,
                "premises": list(raw_claim.get("premises") or []),
                "confidence": confidence,
                "confidence_basis": list(raw_claim.get("confidence_basis") or []),
                "limitations": list(raw_claim.get("limitations") or []),
                "duplicate_of": duplicate_of,
                "atomicity_warnings": claim_warnings,
                "review_status": review_status,
                "review_reasons": review_reasons,
                "claim_quality": {
                    "all_evidence_anchored": all_anchored,
                    "metadata_complete": claim_metadata_complete,
                    "evidence_count": len(anchored_evidence),
                    "max_quote_characters": max(quote_lengths) if quote_lengths else 0,
                    "checked_numbers": sorted(checked_numbers),
                    "unsupported_numbers": unsupported_numbers,
                },
                "identifier": f"np:{result['case_id']}:{claim_id}",
            }
        )

    if result["status"] not in STATUS_VALUES:
        errors.append(f"invalid status: {result['status']}")
    if result["status"] == "success" and not claims:
        errors.append("success status requires at least one claim")
    if used_source_ids:
        sources = [source for source in sources if source["source_id"] in used_source_ids]
    contract, required = parse_contract(case)
    result["output_contract"] = contract
    result["required_contract_fields"] = required
    answer = claims_input.get("answer", {})
    if answer is None:
        answer = {}
    result["answer"] = answer
    if isinstance(answer, dict):
        reserved = set(result)
        for key, value in answer.items():
            if key not in reserved:
                result[key] = value
    elif answer:
        result["answer"] = answer
    missing_contract = [
        key
        for key in required
        if key not in result and not (isinstance(answer, dict) and key in answer)
    ]
    provided_contract = [key for key in required if key not in missing_contract]
    result["contract_coverage"] = {
        "required": required,
        "provided": provided_contract,
        "missing": missing_contract,
        "complete": not missing_contract,
    }
    if missing_contract:
        errors.append(f"missing output_contract fields at top level: {missing_contract}")
    raw_claim_map = claims_input.get("answer_claim_map") or {}
    if not isinstance(raw_claim_map, dict):
        warnings.append("answer_claim_map must be an object; no main-answer links recorded")
        raw_claim_map = {}
    known_claim_ids = {claim["claim_id"] for claim in claims}
    answer_claim_map = {}
    for field, value in raw_claim_map.items():
        values = value if isinstance(value, list) else [value]
        claim_ids = [str(item) for item in values if item is not None]
        unknown = sorted(set(claim_ids) - known_claim_ids)
        if unknown:
            errors.append(f"answer_claim_map[{field!r}] references unknown claims: {unknown}")
        answer_claim_map[str(field)] = claim_ids
    result["answer_claim_map"] = answer_claim_map
    mapped_required = [key for key in required if answer_claim_map.get(key)]
    unmapped_required = [key for key in required if not answer_claim_map.get(key)]
    if unmapped_required:
        warnings.append(f"required output fields not linked to claims: {unmapped_required}")
    result["claims"] = claims
    result["sources"] = sources
    result["uncertainties"] = list(claims_input.get("uncertainties") or [])
    result["uncertainties"].extend(
        {"kind": "metadata_gap", "detail": issue, "status": "unresolved"}
        for issue in incomplete_metadata
    )
    result["conflicts"] = list(claims_input.get("conflicts") or []) + contradiction_checks(claims)
    result["change_log"] = list(claims_input.get("change_log") or [])
    result["generated_at"] = utc_now()
    evidence_total = sum(len(claim["evidence"]) for claim in claims)
    anchored_total = sum(
        1 for claim in claims for evidence in claim["evidence"] if evidence.get("anchored")
    )
    direct_claims = sum(1 for claim in claims if claim.get("support") == "direct")
    review_claims = sum(1 for claim in claims if claim.get("review_status") == "needs_review")
    quote_lengths = [
        len(evidence.get("quote", ""))
        for claim in claims
        for evidence in claim["evidence"]
        if evidence.get("quote")
    ]
    complete_sources = sum(1 for source in sources if source.get("metadata_complete"))
    metrics = {
        "claim_count": len(claims),
        "source_count": len(sources),
        "evidence_count": evidence_total,
        "evidence_anchor_rate": round(anchored_total / evidence_total, 4)
        if evidence_total
        else 0.0,
        "direct_support_rate": round(direct_claims / len(claims), 4) if claims else 0.0,
        "source_metadata_complete_rate": round(complete_sources / len(sources), 4)
        if sources
        else 0.0,
        "needs_review_claim_count": review_claims,
        "needs_review_claim_rate": round(review_claims / len(claims), 4)
        if claims
        else 0.0,
        "average_quote_characters": round(sum(quote_lengths) / len(quote_lengths), 2)
        if quote_lengths
        else 0.0,
        "duplicate_claim_count": sum(1 for claim in claims if claim.get("duplicate_of")),
        "possible_conflict_count": len(result["conflicts"]),
        "measurement_claim_count": sum(
            1 for claim in claims if claim.get("measurement") is not None
        ),
        "claims_with_unsupported_numbers": sum(
            1
            for claim in claims
            if (claim.get("claim_quality") or {}).get("unsupported_numbers")
        ),
        "contract_field_coverage": round(len(provided_contract) / len(required), 4)
        if required
        else 1.0,
        "answer_claim_coverage": round(len(mapped_required) / len(required), 4)
        if required
        else 1.0,
    }
    result["quality_checks"] = {
        "passed": not errors,
        "errors": errors,
        "warnings": warnings,
        "metrics": metrics,
        "needs_human_review": review_claims > 0 or bool(unmapped_required) or bool(warnings),
        "checks": {
            "claims_present": bool(claims),
            "all_claims_have_evidence": all(claim["evidence"] for claim in claims),
            "all_quotes_anchored": all(
                evidence.get("anchored") for claim in claims for evidence in claim["evidence"]
            ),
            "all_claims_have_source": all(
                all(evidence.get("source_id") for evidence in claim["evidence"]) for claim in claims
            ),
            "metadata_complete_sources": len(incomplete_metadata) == 0,
            "contract_fields_present": not missing_contract,
            "contract_fields_linked_to_claims": not unmapped_required,
            "duplicate_claim_count": sum(1 for claim in claims if claim.get("duplicate_of")),
            "possible_conflict_count": len(result["conflicts"]),
        },
    }
    if errors and result["status"] == "success":
        result["status"] = "partial"
        result["status_detail"] = (
            (result["status_detail"] + " ").strip()
            + "Downgraded to partial because mechanical checks found errors."
        )
    append_change(
        result,
        "finalized",
        f"Indexed {len(sources)} used sources, {len(claims)} claims; "
        f"{len(errors)} errors and {len(warnings)} warnings.",
    )
    output_path = Path(args.out)
    write_json(output_path, result)
    jsonl_path = output_path.with_name("claims.jsonl")
    with jsonl_path.open("w", encoding="utf-8", newline="\n") as handle:
        for claim in claims:
            handle.write(
                json.dumps(
                    {
                        "schema_version": f"{SCHEMA_VERSION}/claim",
                        "case_id": result["case_id"],
                        **claim,
                    },
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
                + "\n"
            )
    assertions_path = output_path.with_name("assertions.jsonl")
    with assertions_path.open("w", encoding="utf-8", newline="\n") as handle:
        for claim in claims:
            handle.write(
                json.dumps(
                    {"schema_version": f"{SCHEMA_VERSION}/assertion", **claim},
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
                + "\n"
            )
    measured_path = output_path.with_name("measured_claims.jsonl")
    with measured_path.open("w", encoding="utf-8", newline="\n") as handle:
        for claim in claims:
            if claim.get("measurement") is not None:
                handle.write(
                    json.dumps(
                        {"schema_version": f"{SCHEMA_VERSION}/measured-claim", **claim},
                        ensure_ascii=False,
                        separators=(",", ":"),
                    )
                    + "\n"
                )
    write_trig(result, output_path.with_name("nanopubs.trig"))
    print(
        json.dumps(
            {
                "status": result["status"],
                "out": str(output_path.resolve()),
                "claims": len(claims),
                "sources": len(sources),
                "errors": errors,
                "warnings": warnings[:30],
                "quality_passed": result["quality_checks"]["passed"],
                "metrics": metrics,
                "claims_jsonl": str(jsonl_path.resolve()),
                "assertions_jsonl": str(assertions_path.resolve()),
                "measured_claims_jsonl": str(measured_path.resolve()),
                "nanopubs_trig": str(output_path.with_name("nanopubs.trig").resolve()),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if not errors else 2


def validate_result(result: dict[str, Any], case: dict[str, Any] | None = None) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    if result.get("schema_version") != SCHEMA_VERSION:
        warnings.append(f"unexpected schema_version: {result.get('schema_version')}")
    if not result.get("case_id"):
        errors.append("case_id is missing")
    if result.get("status") not in STATUS_VALUES:
        errors.append("status is missing or invalid")
    claims = result.get("claims")
    if not isinstance(claims, list):
        errors.append("claims must be a list")
        claims = []
    claim_ids = []
    for index, claim in enumerate(claims, start=1):
        if not isinstance(claim, dict):
            errors.append(f"claim {index} is not an object")
            continue
        claim_id = claim.get("claim_id")
        if not claim_id:
            errors.append(f"claim {index} has no claim_id")
        elif claim_id in claim_ids:
            errors.append(f"duplicate claim_id: {claim_id}")
        else:
            claim_ids.append(claim_id)
        if not str(claim.get("assertion") or "").strip():
            errors.append(f"claim {claim_id or index} has no assertion")
        evidence = claim.get("evidence")
        if not isinstance(evidence, list) or not evidence:
            errors.append(f"claim {claim_id or index} has no evidence")
            evidence = []
        for evidence_index, item in enumerate(evidence, start=1):
            location = item.get("location") if isinstance(item, dict) else None
            if not isinstance(location, dict):
                errors.append(f"claim {claim_id} evidence {evidence_index} has no location")
                continue
            if not item.get("source_id"):
                errors.append(f"claim {claim_id} evidence {evidence_index} has no source_id")
            if location.get("char_start") is None or location.get("char_end") is None:
                errors.append(f"claim {claim_id} evidence {evidence_index} lacks character offsets")
            if location.get("page") is None and not (
                location.get("row") is not None
                or location.get("json_path")
                or location.get("paragraph") is not None
            ):
                warnings.append(
                    f"claim {claim_id} evidence {evidence_index} has no page/row/json_path locator"
                )
            if not item.get("anchored"):
                errors.append(f"claim {claim_id} evidence {evidence_index} is not anchored")
        if claim.get("review_status") == "needs_review":
            warnings.append(
                f"claim {claim_id} needs review: {claim.get('review_reasons', ['unspecified'])}"
            )
    if result.get("status") == "success" and not claims:
        errors.append("success result has no claims")
    answer_claim_map = result.get("answer_claim_map")
    if not isinstance(answer_claim_map, dict):
        errors.append("answer_claim_map must be an object")
        answer_claim_map = {}
    for field, linked_claim_ids in answer_claim_map.items():
        if not isinstance(linked_claim_ids, list):
            errors.append(f"answer_claim_map[{field!r}] must be a list")
            continue
        unknown = sorted(set(map(str, linked_claim_ids)) - set(map(str, claim_ids)))
        if unknown:
            errors.append(f"answer_claim_map[{field!r}] references unknown claims: {unknown}")
    contract, required = parse_contract(case)
    if case is not None:
        if result.get("output_contract") != contract:
            warnings.append("output_contract differs from current case.json")
        missing = [key for key in required if key not in result]
        if missing:
            errors.append(f"required contract fields missing at top level: {missing}")
        coverage = result.get("contract_coverage")
        if required and (not isinstance(coverage, dict) or coverage.get("complete") is not True):
            errors.append("contract_coverage is not complete")
    quality = result.get("quality_checks") or {}
    if quality.get("passed") is not True:
        errors.extend(f"quality check error: {item}" for item in quality.get("errors", []))
    return {
        "valid": not errors,
        "errors": list(dict.fromkeys(errors)),
        "warnings": list(dict.fromkeys(warnings)),
        "claim_count": len(claims),
        "source_count": len(result.get("sources") or []),
        "status": result.get("status"),
    }


def command_validate(args: argparse.Namespace) -> int:
    result = read_json(Path(args.result))
    case = read_json(Path(args.case)) if args.case and Path(args.case).exists() else None
    report = validate_result(result, case)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["valid"] else 2


def command_selftest(args: argparse.Namespace) -> int:
    with tempfile.TemporaryDirectory(prefix="nanopub-selftest-") as temp_dir:
        root = Path(temp_dir)
        source = root / "example.md"
        source.write_text(
            "# EXAMPLE ONLY: controlled source\n\n"
            "## Results\n\n"
            "In the controlled example, treatment A reduced the mean error from "
            "4.0 units to 3.0 units in the stated 24-hour test (EXAMPLE ONLY).\n\n"
            "The example did not report uncertainty for this value.\n",
            encoding="utf-8",
        )
        case = {
            "case_id": "selftest-example",
            "output_contract": {"required_fields": ["main_result"]},
        }
        (root / "case.json").write_text(json.dumps(case), encoding="utf-8")
        (root / "task.md").write_text("Extract one falsifiable result. EXAMPLE ONLY.", encoding="utf-8")
        index = root / "source-index.json"
        index_args = argparse.Namespace(
            paths=[str(source)],
            input_root=str(root),
            search_root=[],
            out=str(index),
            ocr="auto",
        )
        index_exit = command_index(index_args)
        claims_path = root / "claims-input.json"
        claims = {
            "status": "partial",
            "status_detail": "EXAMPLE ONLY local mechanical self-test.",
            "answer": {
                "main_result": "Treatment A reduced mean error by 1.0 unit in the example.",
            },
            "answer_claim_map": {
                "main_result": ["c001"],
            },
            "source_metadata": {
                json.loads(index.read_text(encoding="utf-8"))["sources"][0]["source_id"]: {
                    "title": "EXAMPLE ONLY: controlled source",
                    "authors": ["Example Author"],
                    "year": 2026,
                    "version": "selftest-v1",
                    "identifiers": {"local": "selftest-example"},
                }
            },
            "claims": [
                {
                    "claim_id": "c001",
                    "assertion": "The example treatment reduced mean error by 1.0 unit.",
                    "subject": "treatment A",
                    "relation": "decreases",
                    "object": "mean error",
                    "value": "1.0 unit",
                    "measurement": {
                        "value": 1.0,
                        "unit": "unit",
                        "statistic": "difference",
                        "comparator": "pre-treatment mean",
                        "conditions": "EXAMPLE ONLY controlled setting",
                    },
                    "support": "indirect",
                    "premises": ["4.0 - 3.0 = 1.0"],
                    "confidence": 0.9,
                    "confidence_basis": ["arithmetic difference in the quoted example"],
                    "evidence": [
                        {
                            "source_id": json.loads(index.read_text(encoding="utf-8"))["sources"][0]["source_id"],
                            "quote": "from 4.0 units to 3.0 units",
                            "support": "direct",
                        }
                    ],
                }
            ],
            "uncertainties": [
                {"kind": "uncertainty_not_reported", "detail": "EXAMPLE ONLY", "status": "unresolved"}
            ],
        }
        write_json(claims_path, claims)
        result_path = root / "result.json"
        finalize_args = argparse.Namespace(
            index=str(index),
            claims=str(claims_path),
            case=str(root / "case.json"),
            task=str(root / "task.md"),
            input_root=str(root),
            out=str(result_path),
        )
        finalize_exit = command_finalize(finalize_args)
        validation = validate_result(read_json(result_path), case)
        passed = index_exit == 0 and finalize_exit == 0 and validation["valid"]
        print(
            json.dumps(
                {
                    "local_self_test": True,
                    "example_only": True,
                    "passed": passed,
                    "index_exit": index_exit,
                    "finalize_exit": finalize_exit,
                    "validation": validation,
                    "note": "This is a mechanical interface test, not a benchmark or formal case result.",
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0 if passed else 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Create and validate evidence-anchored nanopublication result.json files."
    )
    parser.add_argument("--version", action="version", version=SCHEMA_VERSION)
    subparsers = parser.add_subparsers(dest="command", required=True)

    init_parser = subparsers.add_parser("init", help="Write an honest partial result skeleton immediately.")
    init_parser.add_argument("--case", default="/input/case.json")
    init_parser.add_argument("--task", default="/input/task.md")
    init_parser.add_argument("--input-root", default="/input")
    init_parser.add_argument("--out", default="/app/output/result.json")
    init_parser.set_defaults(func=command_init)

    index_parser = subparsers.add_parser("index", help="Index source text with page/paragraph offsets.")
    index_parser.add_argument("paths", nargs="*")
    index_parser.add_argument("--input-root", default="/input")
    index_parser.add_argument("--search-root", action="append", default=[])
    index_parser.add_argument("--ocr", choices=["auto", "always", "never"], default="auto")
    index_parser.add_argument("--out", required=True)
    index_parser.set_defaults(func=command_index)

    search_parser = subparsers.add_parser("search", help="Find candidate source spans for a question.")
    search_parser.add_argument("--index", required=True)
    search_parser.add_argument("--query", required=True)
    search_parser.add_argument("--limit", type=int, default=10)
    search_parser.set_defaults(func=command_search)

    finalize_parser = subparsers.add_parser(
        "finalize", help="Anchor quotes, run checks, and write result.json."
    )
    finalize_parser.add_argument("--index", required=True)
    finalize_parser.add_argument("--claims", required=True)
    finalize_parser.add_argument("--case", default="/input/case.json")
    finalize_parser.add_argument("--task", default="/input/task.md")
    finalize_parser.add_argument("--input-root", default="/input")
    finalize_parser.add_argument("--out", default="/app/output/result.json")
    finalize_parser.set_defaults(func=command_finalize)

    validate_parser = subparsers.add_parser("validate", help="Validate a final result.json.")
    validate_parser.add_argument("--result", required=True)
    validate_parser.add_argument("--case")
    validate_parser.set_defaults(func=command_validate)

    selftest_parser = subparsers.add_parser("selftest", help="Run a local example-only mechanical test.")
    selftest_parser.set_defaults(func=command_selftest)
    return parser


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(encoding="utf-8", errors="replace")
    parser = build_parser()
    args = parser.parse_args()
    try:
        return int(args.func(args))
    except SystemExit:
        raise
    except Exception as error:
        print(
            json.dumps(
                {
                    "status": "failed",
                    "error_type": type(error).__name__,
                    "error": str(error),
                },
                ensure_ascii=False,
                indent=2,
            ),
            file=sys.stderr,
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
