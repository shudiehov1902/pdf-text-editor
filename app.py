from __future__ import annotations

import glob
import hashlib
import json
import math
import re
import unicodedata
from collections import defaultdict
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

import fitz
from flask import Flask, jsonify, request, send_file, send_from_directory


app = Flask(__name__, static_folder="static", static_url_path="")

BASE_DIR = Path(__file__).resolve().parent
PROJECT_FONTS_DIR = BASE_DIR / "fonts"
UPLOAD_DIR = BASE_DIR / "storage" / "uploads"
OUTPUT_DIR = BASE_DIR / "storage" / "output"
TEMP_DIR = BASE_DIR / "storage" / "temp"

for directory in (UPLOAD_DIR, OUTPUT_DIR, TEMP_DIR):
    directory.mkdir(parents=True, exist_ok=True)


DOC_ID_RE = re.compile(r"^[0-9a-f]{32}$")
LATEX_MARKS = "´`ˇˆ¨~˘˙˚˛˝’'"
LATEX_TRANSLATION = str.maketrans({"ı": "i", **{char: "" for char in LATEX_MARKS}})
FRAGMENT_ACCENT_CHARS = set(
    [
        "´",
        "`",
        "ˆ",
        "ˇ",
        "˜",
        "¨",
        "˚",
        "¸",
        "˝",
        "’",
        "'",
        "\u0301",
        "\u0300",
        "\u0302",
        "\u030C",
        "\u0303",
        "\u0308",
        "\u030A",
        "\u0327",
        "\u030B",
    ]
)
VISIBLE_FRAGMENT_MARKS = set("´`ˇˆ¨˜˚¸˝")
LATEX_COMPOSE_MAP = {
    "a´": "á",
    "A´": "Á",
    "e´": "é",
    "E´": "É",
    "i´": "í",
    "ı´": "í",
    "I´": "Í",
    "o´": "ó",
    "O´": "Ó",
    "u´": "ú",
    "U´": "Ú",
    "y´": "ý",
    "Y´": "Ý",
    "aˇ": "ä",
    "Aˇ": "Ä",
    "a¨": "ä",
    "A¨": "Ä",
    "oˆ": "ô",
    "Oˆ": "Ô",
    "oˇ": "ô",
    "Oˇ": "Ô",
    "u¨": "ü",
    "U¨": "Ü",
    "o¨": "ö",
    "O¨": "Ö",
    "lˇ": "ľ",
    "Lˇ": "Ľ",
    "l’": "ľ",
    "L’": "Ľ",
    "l'": "ľ",
    "L'": "Ľ",
    "sˇ": "š",
    "Sˇ": "Š",
    "cˇ": "č",
    "Cˇ": "Č",
    "zˇ": "ž",
    "Zˇ": "Ž",
    "tˇ": "ť",
    "Tˇ": "Ť",
    "t’": "ť",
    "T’": "Ť",
    "t'": "ť",
    "T'": "Ť",
    "dˇ": "ď",
    "Dˇ": "Ď",
    "d’": "ď",
    "D’": "Ď",
    "d'": "ď",
    "D'": "Ď",
    "nˇ": "ň",
    "Nˇ": "Ň",
    "n’": "ň",
    "N’": "Ň",
    "n'": "ň",
    "N'": "Ň",
    "rˇ": "ř",
    "Rˇ": "Ř",
    "l´": "ĺ",
    "L´": "Ĺ",
    "r´": "ŕ",
    "R´": "Ŕ",
    "aˆ": "â",
    "Aˆ": "Â",
    "eˆ": "ê",
    "Eˆ": "Ê",
    "iˆ": "î",
    "Iˆ": "Î",
    "c’": "ć",
    "C’": "Ć",
    "c'": "ć",
    "C'": "Ć",
}


def existing_path(*patterns: str) -> Path | None:
    for pattern in patterns:
        matches = sorted(glob.glob(pattern))
        for match in matches:
            path = Path(match)
            if path.exists():
                return path
    return None


TIMES_REGULAR = existing_path(
    str(PROJECT_FONTS_DIR / "Times New Roman.ttf"),
    str(PROJECT_FONTS_DIR / "times-new-roman.ttf"),
    "/System/Library/Fonts/Supplemental/Times New Roman.ttf",
)
TIMES_BOLD = existing_path(
    str(PROJECT_FONTS_DIR / "Times New Roman Bold.ttf"),
    str(PROJECT_FONTS_DIR / "times-new-roman-bold.ttf"),
    "/System/Library/Fonts/Supplemental/Times New Roman Bold.ttf",
)
TIMES_ITALIC = existing_path(
    str(PROJECT_FONTS_DIR / "Times New Roman Italic.ttf"),
    str(PROJECT_FONTS_DIR / "times-new-roman-italic.ttf"),
    "/System/Library/Fonts/Supplemental/Times New Roman Italic.ttf",
)
TIMES_BOLD_ITALIC = existing_path(
    str(PROJECT_FONTS_DIR / "Times New Roman Bold Italic.ttf"),
    str(PROJECT_FONTS_DIR / "times-new-roman-bold-italic.ttf"),
    "/System/Library/Fonts/Supplemental/Times New Roman Bold Italic.ttf",
)

CM_REGULAR = existing_path(
    str(PROJECT_FONTS_DIR / "cmunrm.otf"),
    str(PROJECT_FONTS_DIR / "cmunrm.ttf"),
    "/usr/local/texlive/*/texmf-dist/fonts/opentype/public/cm-unicode/cmunrm.otf",
)
CM_BOLD = existing_path(
    str(PROJECT_FONTS_DIR / "cmunbx.otf"),
    str(PROJECT_FONTS_DIR / "cmunbx.ttf"),
    "/usr/local/texlive/*/texmf-dist/fonts/opentype/public/cm-unicode/cmunbx.otf",
)
CM_ITALIC = existing_path(
    str(PROJECT_FONTS_DIR / "cmunti.otf"),
    str(PROJECT_FONTS_DIR / "cmunti.ttf"),
    "/usr/local/texlive/*/texmf-dist/fonts/opentype/public/cm-unicode/cmunti.otf",
)
CM_CAPS = existing_path(
    str(PROJECT_FONTS_DIR / "lmromancaps10-regular.otf"),
    "/usr/local/texlive/*/texmf-dist/fonts/opentype/public/lm/lmromancaps10-regular.otf",
)
CM_SYMBOL = existing_path(
    str(PROJECT_FONTS_DIR / "cmsy10.pfb"),
    "/usr/local/texlive/*/texmf-dist/fonts/type1/public/amsfonts/cm/cmsy10.pfb",
)
NEW_CM_REGULAR = existing_path(
    str(PROJECT_FONTS_DIR / "NewCM10-Regular.otf"),
    "/usr/local/texlive/*/texmf-dist/fonts/opentype/public/newcomputermodern/NewCM10-Regular.otf",
)


@app.route("/")
def index() -> Any:
    return send_from_directory("static", "index.html")


@app.route("/api/upload", methods=["POST"])
def upload() -> Any:
    if "pdf" not in request.files:
        return jsonify({"success": False, "message": "No file provided."}), 400

    file = request.files["pdf"]
    data = file.read()

    if not data.startswith(b"%PDF"):
        return jsonify({"success": False, "message": "Uploaded file is not a PDF."}), 400

    document_id = hashlib.md5(data).hexdigest()
    filename = Path(file.filename or "document.pdf").name

    pdf_path = UPLOAD_DIR / f"{document_id}.pdf"
    meta_path = UPLOAD_DIR / f"{document_id}.json"

    pdf_path.write_bytes(data)
    meta_path.write_text(
        json.dumps(
            {
                "document_id": document_id,
                "original_name": filename,
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    return jsonify(
        {
            "success": True,
            "document_id": document_id,
            "original_name": filename,
        }
    )


@app.route("/api/document")
def get_document() -> Any:
    document_id = request.args.get("document_id", "")
    if not DOC_ID_RE.fullmatch(document_id):
        return jsonify({"success": False, "message": "Invalid document id."}), 400

    path = UPLOAD_DIR / f"{document_id}.pdf"
    if not path.exists():
        return jsonify({"success": False, "message": "Document not found."}), 404

    return send_file(path, mimetype="application/pdf")


@app.route("/api/fragments")
def get_fragments() -> Any:
    document_id = request.args.get("document_id", "")
    if not DOC_ID_RE.fullmatch(document_id):
        return jsonify({"success": False, "message": "Invalid document id."}), 400

    path = UPLOAD_DIR / f"{document_id}.pdf"
    if not path.exists():
        return jsonify({"success": False, "message": "Document not found."}), 404

    doc = fitz.open(path)
    try:
        pages: list[dict[str, Any]] = []
        latex_like_pages: list[int] = []

        for page_number in range(len(doc)):
            page = doc[page_number]
            page_index = build_page_index(page)
            latex_like = is_latex_like_page(page_index)
            fragments = extract_page_fragments(page_index)

            if latex_like:
                latex_like_pages.append(page_number + 1)

            pages.append(
                {
                    "page_number": page_number + 1,
                    "mode": "backend" if fragments else "pdfjs",
                    "fragments": fragments,
                }
            )

        return jsonify(
            {
                "success": True,
                "document_id": document_id,
                "latex_like_pages": latex_like_pages,
                "pages": pages,
            }
        )
    finally:
        doc.close()


@app.route("/api/generate_pdf", methods=["POST"])
def generate_pdf() -> Any:
    payload = request.get_json(silent=True) or {}
    document_id = payload.get("document_id", "")
    fragments = payload.get("edited_fragments", [])

    if not DOC_ID_RE.fullmatch(document_id):
        return jsonify({"success": False, "message": "Invalid document id."}), 400

    if not isinstance(fragments, list):
        return jsonify({"success": False, "message": "edited_fragments must be a list."}), 400

    source = UPLOAD_DIR / f"{document_id}.pdf"
    if not source.exists():
        return jsonify({"success": False, "message": "Source PDF not found."}), 404

    output = OUTPUT_DIR / f"{document_id}_edited.pdf"

    try:
        result = apply_edits(source, output, fragments)
    except Exception as exc:  # pragma: no cover - defensive JSON response
        return jsonify({"success": False, "message": str(exc)}), 500

    return jsonify(
        {
            "success": True,
            "output_url": f"/api/output?document_id={document_id}",
            "applied_fragments": result["applied"],
            "warnings": result["warnings"],
        }
    )


@app.route("/api/output")
def get_output() -> Any:
    document_id = request.args.get("document_id", "")
    if not DOC_ID_RE.fullmatch(document_id):
        return jsonify({"success": False, "message": "Invalid document id."}), 400

    path = OUTPUT_DIR / f"{document_id}_edited.pdf"
    if not path.exists():
        return jsonify({"success": False, "message": "Edited PDF not found."}), 404

    original_name = "document.pdf"
    meta_path = UPLOAD_DIR / f"{document_id}.json"
    if meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        original_name = meta.get("original_name") or original_name

    return send_file(
        path,
        as_attachment=True,
        download_name=f"edited_{Path(original_name).name}",
        mimetype="application/pdf",
    )


def normalize_text(text: str) -> str:
    if not text:
        return ""

    text = text.translate(LATEX_TRANSLATION)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(char for char in text if not unicodedata.combining(char))
    text = text.casefold()
    text = "".join(char if char.isalnum() else " " for char in text)
    return re.sub(r"\s+", " ", text).strip()


def compose_pair(base_char: str, accent_char: str) -> str | None:
    return LATEX_COMPOSE_MAP.get(f"{base_char}{accent_char}")


def compose_decomposed_text(text: str) -> str:
    if not text:
        return ""

    chars = list(text.replace("ı", "i"))
    result: list[str] = []
    index = 0

    while index < len(chars):
        current = chars[index]
        nxt = chars[index + 1] if index + 1 < len(chars) else None
        nxt2 = chars[index + 2] if index + 2 < len(chars) else None

        if current in FRAGMENT_ACCENT_CHARS and nxt:
            composed = compose_pair(nxt, current)
            if composed:
                result.append(composed)
                index += 2
                continue

        if nxt and nxt in FRAGMENT_ACCENT_CHARS:
            accent_belongs_to_next_base = (
                nxt not in {"’", "'"}
                and nxt2 is not None
                and compose_pair(nxt2, nxt) is not None
            )
            if not accent_belongs_to_next_base:
                composed = compose_pair(current, nxt)
                if composed:
                    result.append(composed)
                    index += 2
                    continue

        result.append(current)
        index += 1

    return unicodedata.normalize("NFC", "".join(result))


def color_to_rgb(color_value: Any) -> tuple[float, float, float]:
    if isinstance(color_value, (list, tuple)) and len(color_value) == 3:
        return tuple(float(component) for component in color_value)

    if not isinstance(color_value, int):
        return (0.0, 0.0, 0.0)

    return (
        ((color_value >> 16) & 0xFF) / 255.0,
        ((color_value >> 8) & 0xFF) / 255.0,
        (color_value & 0xFF) / 255.0,
    )


def union_rects(rects: list[fitz.Rect]) -> fitz.Rect:
    rect = fitz.Rect(rects[0])
    for current in rects[1:]:
        rect |= current
    return rect


def rect_from_payload(data: Any) -> fitz.Rect | None:
    if not isinstance(data, dict):
        return None

    try:
        x0 = float(data["x0"])
        y0 = float(data["y0"])
        x1 = float(data["x1"])
        y1 = float(data["y1"])
    except (KeyError, TypeError, ValueError):
        return None

    rect = fitz.Rect(x0, y0, x1, y1)
    return rect if rect.is_valid and not rect.is_empty else None


def rect_to_payload(rect: fitz.Rect) -> dict[str, float]:
    return {
        "x0": round(float(rect.x0), 3),
        "y0": round(float(rect.y0), 3),
        "x1": round(float(rect.x1), 3),
        "y1": round(float(rect.y1), 3),
    }


def rect_intersection_ratio(a: fitz.Rect | None, b: fitz.Rect | None) -> float:
    if not a or not b:
        return 0.0

    intersection = a & b
    if intersection.is_empty:
        return 0.0

    denominator = max(a.get_area(), b.get_area(), 1.0)
    return intersection.get_area() / denominator


def rect_distance(a: fitz.Rect | None, b: fitz.Rect | None) -> float:
    if not a or not b:
        return 0.0

    ax = (a.x0 + a.x1) / 2
    ay = (a.y0 + a.y1) / 2
    bx = (b.x0 + b.x1) / 2
    by = (b.y0 + b.y1) / 2
    return math.hypot(ax - bx, ay - by)


def rect_overlap_lengths(a: fitz.Rect, b: fitz.Rect) -> tuple[float, float]:
    horizontal = max(0.0, min(a.x1, b.x1) - max(a.x0, b.x0))
    vertical = max(0.0, min(a.y1, b.y1) - max(a.y0, b.y0))
    return horizontal, vertical


def sequence_ratio(left: str, right: str) -> float:
    if not left or not right:
        return 0.0
    return SequenceMatcher(None, left, right).ratio()


def raw_span_text(span: dict[str, Any]) -> str:
    chars = span.get("chars") or []
    return "".join(char.get("c", "") for char in chars)


def span_style(span: dict[str, Any]) -> dict[str, Any]:
    origin = span.get("origin")
    point = fitz.Point(origin[0], origin[1]) if origin else None
    return {
        "font_name": span.get("font"),
        "font_size": float(span.get("size", 11.0)),
        "color": color_to_rgb(span.get("color")),
        "flags": int(span.get("flags", 0)),
        "origin": point,
    }


def build_page_index(page: fitz.Page) -> dict[str, Any]:
    raw = page.get_text("rawdict")
    spans: list[dict[str, Any]] = []
    lines: list[dict[str, Any]] = []

    for block in raw.get("blocks", []):
        for line in block.get("lines", []):
            line_parts: list[str] = []
            line_rects: list[fitz.Rect] = []
            line_style: dict[str, Any] | None = None

            for span in line.get("spans", []):
                text = raw_span_text(span)
                if not text:
                    continue

                rect = fitz.Rect(span["bbox"])
                style = span_style(span)
                span_candidate = {
                    "kind": "span",
                    "text": text.strip(),
                    "norm": normalize_text(text),
                    "bbox": rect,
                    **style,
                }

                if span_candidate["text"]:
                    spans.append(span_candidate)

                line_parts.append(text)
                line_rects.append(rect)
                if line_style is None and text.strip():
                    line_style = style

            line_text = "".join(line_parts).strip()
            if line_text and line_rects and line_style:
                lines.append(
                    {
                        "kind": "line",
                        "text": line_text,
                        "norm": normalize_text(line_text),
                        "bbox": union_rects(line_rects),
                        **line_style,
                    }
                )

    words: list[dict[str, Any]] = []
    for entry in page.get_text("words", sort=True):
        x0, y0, x1, y1, text, *_ = entry
        if not text.strip():
            continue
        words.append(
            {
                "kind": "word",
                "text": text,
                "norm": normalize_text(text),
                "bbox": fitz.Rect(x0, y0, x1, y1),
            }
        )

    font_refs: dict[str, int] = {}
    for row in page.get_fonts(full=True):
        xref, _, _, base_font, alias, *_ = row
        for key in {alias, base_font, base_font.split("+", 1)[-1]}:
            if key:
                font_refs[key] = xref

    return {
        "page_rect": fitz.Rect(page.rect),
        "spans": spans,
        "lines": lines,
        "words": words,
        "font_refs": font_refs,
    }


def is_latex_like_page(page_index: dict[str, Any]) -> bool:
    for word in page_index["words"]:
        raw_text = word["text"]
        if compose_decomposed_text(raw_text) != raw_text and any(char in VISIBLE_FRAGMENT_MARKS for char in raw_text):
            return True

    for span in page_index["spans"]:
        stripped = span["text"].strip()
        if stripped and all(char in FRAGMENT_ACCENT_CHARS for char in stripped):
            return True

    return False


def same_visual_line(left: dict[str, Any], right: dict[str, Any]) -> bool:
    left_bbox = fitz.Rect(left["bbox"])
    right_bbox = fitz.Rect(right["bbox"])
    left_center = (left_bbox.y0 + left_bbox.y1) / 2
    right_center = (right_bbox.y0 + right_bbox.y1) / 2
    tolerance = max(left_bbox.height, right_bbox.height) * 0.45
    return abs(left_center - right_center) <= tolerance


def style_signature(style: dict[str, Any]) -> tuple[str, int, float]:
    font_name = style.get("font_name") or ""
    flags = int(style.get("flags", 0))
    font_size = round(float(style.get("font_size", 0.0)), 1)
    return (font_name, flags, font_size)


def can_merge_fragment_word(current: dict[str, Any], word: dict[str, Any]) -> bool:
    current_bbox = fitz.Rect(current["bbox"])
    next_bbox = fitz.Rect(word["bbox"])
    gap = next_bbox.x0 - current_bbox.x1
    font_size = max(float(current["font_size"]), float(word["font_size"]), 1.0)
    max_gap = max(font_size * 1.1, 10.5)

    if gap < -2.0 or gap > max_gap:
        return False

    if current["style_signature"] != word["style_signature"]:
        return False

    return True


def merge_fragment_word(current: dict[str, Any], word: dict[str, Any]) -> dict[str, Any]:
    merged_bbox = fitz.Rect(current["bbox"])
    merged_bbox |= fitz.Rect(word["bbox"])

    return {
        **current,
        "text": f'{current["text"]} {word["text"]}'.strip(),
        "bbox": merged_bbox,
        "word_count": current["word_count"] + 1,
    }


def extract_page_fragments(page_index: dict[str, Any]) -> list[dict[str, Any]]:
    prepared_words: list[dict[str, Any]] = []
    for word in page_index["words"]:
        text = compose_decomposed_text(word["text"]).strip()
        if not text:
            continue

        bbox = fitz.Rect(word["bbox"])
        style = find_style_near_rect(page_index, bbox, prefer_spans_only=True) or {}
        prepared_words.append(
            {
                "text": text,
                "bbox": bbox,
                "font_name": style.get("font_name"),
                "font_size": round(float(style.get("font_size", bbox.height)), 2),
                "flags": int(style.get("flags", 0)),
                "style_signature": style_signature(style),
            }
        )

    if not prepared_words:
        return []

    lines: list[list[dict[str, Any]]] = []
    current_line = [prepared_words[0]]
    for word in prepared_words[1:]:
        if same_visual_line(current_line[-1], word):
            current_line.append(word)
        else:
            lines.append(current_line)
            current_line = [word]
    lines.append(current_line)

    grouped_fragments: list[dict[str, Any]] = []
    for line_id, line_words in enumerate(lines):
        current = {
            **line_words[0],
            "word_count": 1,
            "line_id": line_id,
        }

        for word in line_words[1:]:
            if can_merge_fragment_word(current, word):
                current = merge_fragment_word(current, word)
            else:
                grouped_fragments.append(current)
                current = {
                    **word,
                    "word_count": 1,
                    "line_id": line_id,
                }

        grouped_fragments.append(current)

    fragments: list[dict[str, Any]] = []
    for fragment in grouped_fragments:
        bbox = fitz.Rect(fragment["bbox"])
        fragments.append(
            {
                "original_text": fragment["text"],
                "pdf_bbox": rect_to_payload(bbox),
                "font_size": fragment["font_size"],
                "font_name": fragment["font_name"],
                "flags": fragment["flags"],
                "line_id": fragment["line_id"],
            }
        )

    return fragments


def text_match_score(candidate_text: str, original_text: str) -> float:
    if not candidate_text or not original_text:
        return 0.0

    candidate_compact = candidate_text.replace(" ", "")
    original_compact = original_text.replace(" ", "")
    length_ratio = min(len(candidate_compact), len(original_compact)) / max(len(candidate_compact), len(original_compact), 1)

    if candidate_text == original_text:
        return 5.0
    if candidate_compact == original_compact:
        return 4.5
    if candidate_text in original_text or original_text in candidate_text:
        return 2.4 * length_ratio

    ratio = sequence_ratio(candidate_text, original_text)
    return ratio * length_ratio * 2.5 if ratio >= 0.72 else 0.0


def candidate_score(candidate: dict[str, Any], original_norm: str, target_rect: fitz.Rect | None, page_rect: fitz.Rect) -> float:
    text_score = text_match_score(candidate["norm"], original_norm)
    if text_score <= 0:
        return 0.0

    overlap_score = rect_intersection_ratio(candidate["bbox"], target_rect) * 2.5 if target_rect else 0.0
    page_diagonal = math.hypot(page_rect.width, page_rect.height) or 1.0
    distance_penalty = rect_distance(candidate["bbox"], target_rect) / page_diagonal if target_rect else 0.0

    target_area = target_rect.get_area() if target_rect else candidate["bbox"].get_area()
    candidate_area = candidate["bbox"].get_area()
    area_penalty = abs(math.log((candidate_area + 1.0) / (target_area + 1.0))) * 0.2 if target_area else 0.0
    kind_bonus = {"span": 0.25, "line": 0.1}.get(candidate["kind"], 0.0)

    return text_score + overlap_score + kind_bonus - distance_penalty - area_penalty


def find_best_candidate(page_index: dict[str, Any], original_text: str, target_rect: fitz.Rect | None) -> dict[str, Any] | None:
    original_norm = normalize_text(original_text)
    if not original_norm:
        return None

    candidates = page_index["spans"] + page_index["lines"]
    scored = [
        (candidate_score(candidate, original_norm, target_rect, page_index["page_rect"]), candidate)
        for candidate in candidates
    ]
    scored = [entry for entry in scored if entry[0] > 1.0]
    if not scored:
        return None

    scored.sort(key=lambda entry: entry[0], reverse=True)
    return scored[0][1]


def choose_best_rect(rects: list[fitz.Rect], target_rect: fitz.Rect | None) -> fitz.Rect | None:
    if not rects:
        return None
    if not target_rect:
        return rects[0]
    return min(rects, key=lambda rect: rect_distance(rect, target_rect))


def strip_combining_marks(text: str) -> str:
    nfd = unicodedata.normalize("NFD", text)
    return "".join(char for char in nfd if unicodedata.category(char) != "Mn")


def search_rects(page: fitz.Page, text: str) -> list[fitz.Rect]:
    rects = list(page.search_for(text))
    if rects:
        return rects

    quads = page.search_for(text, quads=True)
    return [quad.rect for quad in quads]


def search_text_robust(
    page: fitz.Page,
    page_index: dict[str, Any],
    original_text: str,
    target_rect: fitz.Rect | None,
) -> fitz.Rect | None:
    search_variants = [original_text]

    nfc = unicodedata.normalize("NFC", original_text)
    if nfc not in search_variants:
        search_variants.append(nfc)

    ascii_only = strip_combining_marks(nfc)
    if ascii_only and ascii_only not in search_variants and ascii_only != nfc:
        search_variants.append(ascii_only)

    original_norm = normalize_text(original_text)
    for candidate in page_index["spans"] + page_index["lines"]:
        if candidate["norm"] == original_norm and candidate["text"] not in search_variants:
            search_variants.append(candidate["text"])

    for variant in search_variants:
        best = choose_best_rect(search_rects(page, variant), target_rect)
        if best:
            return best

    words = [word for word in original_text.split() if len(strip_combining_marks(word)) > 2]
    if words:
        best = choose_best_rect(search_rects(page, words[0]), target_rect)
        if best:
            return best

    tokens = normalize_text(original_text).split()
    words = page_index["words"]
    if not tokens or not words:
        return None

    best_rect = None
    best_score = -1.0
    span_length = len(tokens)

    for start in range(0, len(words) - span_length + 1):
        sample = words[start : start + span_length]
        if [word["norm"] for word in sample] != tokens:
            continue

        rect = union_rects([word["bbox"] for word in sample])
        overlap_score = rect_intersection_ratio(rect, target_rect) * 2.5 if target_rect else 0.0
        distance_penalty = rect_distance(rect, target_rect) if target_rect else 0.0
        score = overlap_score - distance_penalty / 1000.0
        if score > best_score:
            best_score = score
            best_rect = rect

    return best_rect


def search_with_variants(page: fitz.Page, page_index: dict[str, Any], original_text: str, target_rect: fitz.Rect | None) -> fitz.Rect | None:
    return search_text_robust(page, page_index, original_text, target_rect)


def find_words_rect(page_index: dict[str, Any], original_text: str, target_rect: fitz.Rect | None) -> fitz.Rect | None:
    tokens = normalize_text(original_text).split()
    words = page_index["words"]
    if not tokens or not words:
        return None

    best_rect = None
    best_score = -1.0
    span_length = len(tokens)

    for start in range(0, len(words) - span_length + 1):
        sample = words[start : start + span_length]
        if [word["norm"] for word in sample] != tokens:
            continue

        rect = union_rects([word["bbox"] for word in sample])
        overlap_score = rect_intersection_ratio(rect, target_rect) * 2.5 if target_rect else 0.0
        distance_penalty = rect_distance(rect, target_rect) if target_rect else 0.0
        score = overlap_score - distance_penalty / 1000.0
        if score > best_score:
            best_score = score
            best_rect = rect

    return best_rect


def find_style_near_rect(
    page_index: dict[str, Any],
    target_rect: fitz.Rect,
    prefer_spans_only: bool = False,
) -> dict[str, Any] | None:
    target_area = max(target_rect.get_area(), 1.0)
    overlapping: list[tuple[tuple[float, float, float, float], dict[str, Any]]] = []
    nearby: list[tuple[tuple[float, float, float], dict[str, Any]]] = []
    candidates = page_index["spans"] if prefer_spans_only else page_index["spans"] + page_index["lines"]

    for candidate in candidates:
        candidate_rect = fitz.Rect(candidate["bbox"])
        horizontal, vertical = rect_overlap_lengths(candidate_rect, target_rect)
        candidate_area = max(candidate_rect.get_area(), 1.0)
        area_penalty = abs(math.log(candidate_area / target_area)) if candidate_area and target_area else 0.0

        if horizontal > 0 and vertical >= min(target_rect.height, candidate_rect.height) * 0.45:
            overlap_area = horizontal * vertical
            coverage = overlap_area / target_area
            overlapping.append(
                (
                    (
                        coverage,
                        -area_penalty,
                        -abs(candidate_rect.x0 - target_rect.x0),
                        1.0 if candidate["kind"] == "span" else 0.0,
                    ),
                    candidate,
                )
            )
            continue

        center_delta_y = abs(((candidate_rect.y0 + candidate_rect.y1) / 2) - ((target_rect.y0 + target_rect.y1) / 2))
        if center_delta_y <= max(candidate_rect.height, target_rect.height) * 0.9:
            nearby.append(
                (
                    (
                        -center_delta_y,
                        -abs(candidate_rect.x0 - target_rect.x0),
                        1.0 if candidate["kind"] == "span" else 0.0,
                    ),
                    candidate,
                )
            )

    if overlapping:
        overlapping.sort(key=lambda entry: entry[0], reverse=True)
        return overlapping[0][1]

    if nearby:
        nearby.sort(key=lambda entry: entry[0], reverse=True)
        return nearby[0][1]

    return None


def estimate_write_width(page_index: dict[str, Any], plan: dict[str, Any]) -> float:
    origin = plan["origin"]
    rect = plan["rect"]
    page_rect = page_index["page_rect"]
    default_width = max(page_rect.x1 - origin.x - 28.0, rect.width)

    similar_lines: list[dict[str, Any]] = []
    for line in page_index["lines"]:
        same_indent = abs(line["bbox"].x0 - rect.x0) <= 36
        same_size = abs(float(line.get("font_size", 0.0)) - float(plan["font_size"])) <= 1.2
        if same_indent and same_size:
            similar_lines.append(line)

    if not similar_lines:
        return default_width

    farthest_right = max(line["bbox"].x1 for line in similar_lines)
    return max(default_width, farthest_right - origin.x + 6.0)


def font_candidates(font_name: str | None) -> list[Path]:
    if not font_name:
        return [path for path in (TIMES_REGULAR, CM_REGULAR, NEW_CM_REGULAR) if path]

    name = font_name.split("+", 1)[-1]
    upper_name = name.upper()
    candidates: list[Path | None] = []

    if name == "TimesNewRomanPSMT":
        candidates.extend([TIMES_REGULAR])
    elif name == "TimesNewRomanPS-BoldMT":
        candidates.extend([TIMES_BOLD])
    elif name == "TimesNewRomanPS-ItalicMT":
        candidates.extend([TIMES_ITALIC])
    elif name == "TimesNewRomanPS-BoldItalicMT":
        candidates.extend([TIMES_BOLD_ITALIC])
    elif name.startswith("CMBX"):
        candidates.extend([CM_BOLD])
    elif name.startswith("CMTI"):
        candidates.extend([CM_ITALIC])
    elif name.startswith("CMCSC"):
        candidates.extend([CM_CAPS, CM_REGULAR])
    elif name.startswith("CMSY"):
        candidates.extend([CM_SYMBOL, CM_REGULAR])
    elif name.startswith("SFRM"):
        candidates.extend([NEW_CM_REGULAR, CM_REGULAR])
    elif name.startswith("CMR"):
        candidates.extend([CM_REGULAR, NEW_CM_REGULAR])

    is_cm_font = upper_name.startswith(("CM", "SFRM", "EUFM", "LMR"))
    is_bold = "BOLD" in upper_name or "BOLDMT" in upper_name or "CMBX" in upper_name
    is_italic = any(token in upper_name for token in ("ITALIC", "OBLIQUE", "SLANTED", "CMTI"))

    if is_cm_font:
        if is_bold and is_italic:
            candidates.extend([CM_BOLD, CM_ITALIC, TIMES_BOLD_ITALIC, TIMES_BOLD, TIMES_ITALIC])
        elif is_bold:
            candidates.extend([CM_BOLD, TIMES_BOLD, TIMES_REGULAR, CM_REGULAR, NEW_CM_REGULAR])
        elif is_italic:
            candidates.extend([CM_ITALIC, TIMES_ITALIC, TIMES_REGULAR, CM_REGULAR, NEW_CM_REGULAR])
        else:
            candidates.extend([CM_REGULAR, NEW_CM_REGULAR, TIMES_REGULAR, TIMES_ITALIC, TIMES_BOLD])
    elif is_bold and is_italic:
        candidates.extend([TIMES_BOLD_ITALIC, TIMES_BOLD, TIMES_ITALIC, TIMES_REGULAR, CM_REGULAR, NEW_CM_REGULAR])
    elif is_bold:
        candidates.extend([TIMES_BOLD, TIMES_REGULAR, TIMES_ITALIC, CM_REGULAR, NEW_CM_REGULAR])
    elif is_italic:
        candidates.extend([TIMES_ITALIC, TIMES_REGULAR, TIMES_BOLD, CM_REGULAR, NEW_CM_REGULAR])
    else:
        candidates.extend([TIMES_REGULAR, TIMES_ITALIC, TIMES_BOLD, CM_REGULAR, NEW_CM_REGULAR])
    return [path for path in candidates if path and path.exists()]


def font_supports_text(font: fitz.Font, text: str) -> bool:
    for char in text:
        if char.isspace():
            continue
        if not font.has_glyph(ord(char)):
            return False
    return True


def resolve_font(
    doc: fitz.Document,
    page_index: dict[str, Any],
    style_source: dict[str, Any],
    new_text: str,
    font_cache: dict[str, fitz.Font],
    embedded_cache: dict[int, fitz.Font],
) -> tuple[fitz.Font, str | None]:
    font_name = style_source.get("font_name")

    for path in font_candidates(font_name):
        key = str(path)
        font = font_cache.get(key)
        if font is None:
            font = fitz.Font(fontfile=str(path))
            font_cache[key] = font
        if font_supports_text(font, new_text):
            return font, None

    xref = page_index["font_refs"].get(font_name or "")
    if xref:
        font = embedded_cache.get(xref)
        if font is None:
            _, _, _, buffer = doc.extract_font(xref)
            if buffer:
                font = fitz.Font(fontbuffer=buffer)
                embedded_cache[xref] = font
        if font and font_supports_text(font, new_text):
            return font, None

    fallback_candidates = font_candidates(font_name)
    fallback_path = fallback_candidates[0] if fallback_candidates else (TIMES_REGULAR or CM_REGULAR or NEW_CM_REGULAR)
    if fallback_path:
        key = str(fallback_path)
        font = font_cache.get(key)
        if font is None:
            font = fitz.Font(fontfile=str(fallback_path))
            font_cache[key] = font
        return font, f'Font fallback used for "{new_text[:40]}".'

    return fitz.Font("helv"), f'Fallback Helvetica used for "{new_text[:40]}".'


def fit_font_size(font: fitz.Font, text: str, preferred_size: float, max_width: float) -> tuple[float, bool]:
    if not text.strip():
        return preferred_size, False

    max_width = max(max_width, 1.0)
    size = preferred_size
    current_length = font.text_length(text, fontsize=size)
    if current_length <= max_width:
        return size, False

    minimum_allowed = max(preferred_size * 0.92, 6.5)
    scaled_size = size * max_width / max(current_length, 1.0)

    if scaled_size < minimum_allowed:
        return preferred_size, True

    size = max(scaled_size, minimum_allowed)

    while size > minimum_allowed and font.text_length(text, fontsize=size) > max_width:
        size -= 0.2

    return round(max(size, minimum_allowed), 2), False


def unique_warnings(warnings: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for warning in warnings:
        if warning not in seen:
            result.append(warning)
            seen.add(warning)
    return result


def line_fragments_from_payload(fragment: dict[str, Any]) -> list[dict[str, Any]]:
    raw = fragment.get("line_fragments")
    if raw is None:
        raw = fragment.get("lineFragments")
    return raw if isinstance(raw, list) else []


def line_payload_key(page_number: int, line_fragments: list[dict[str, Any]]) -> str:
    parts: list[str] = []
    for item in line_fragments:
        bbox = rect_from_payload(item.get("pdf_bbox"))
        if bbox is None:
            continue
        parts.append(f"{bbox.x0:.2f}:{bbox.y0:.2f}:{bbox.x1:.2f}:{bbox.y1:.2f}")
    return f"{page_number}|{'|'.join(parts)}"


def spans_for_fragment_bbox(page_index: dict[str, Any], bbox: fitz.Rect) -> list[dict[str, Any]]:
    matches: list[dict[str, Any]] = []
    bbox_center_y = (bbox.y0 + bbox.y1) / 2

    for span in page_index["spans"]:
        span_bbox = fitz.Rect(span["bbox"])
        span_center_y = (span_bbox.y0 + span_bbox.y1) / 2
        tolerance = max(span_bbox.height, bbox.height) * 0.75
        if abs(span_center_y - bbox_center_y) > tolerance:
            continue

        overlap = span_bbox & bbox
        overlap_area = overlap.get_area() if not overlap.is_empty else 0.0
        if overlap_area <= 0:
            continue

        matches.append(
            {
                "span": span,
                "score": overlap_area,
            }
        )

    matches.sort(key=lambda item: (item["span"]["bbox"].x0, -item["score"]))
    return matches


def style_from_local_spans(
    page_index: dict[str, Any],
    fragment: dict[str, Any],
    bbox: fitz.Rect,
) -> dict[str, Any] | None:
    matches = spans_for_fragment_bbox(page_index, bbox)
    if not matches:
        return None

    grouped: dict[tuple[str, int, float], dict[str, Any]] = {}
    for match in matches:
        span = match["span"]
        key = style_signature(span)
        bucket = grouped.setdefault(
            key,
            {
                "score": 0.0,
                "spans": [],
            },
        )
        bucket["score"] += match["score"]
        bucket["spans"].append(span)

    dominant = max(
        grouped.values(),
        key=lambda bucket: (
            bucket["score"],
            len(bucket["spans"]),
            -min(span["bbox"].x0 for span in bucket["spans"]),
        ),
    )
    dominant_spans = sorted(dominant["spans"], key=lambda span: span["bbox"].x0)
    lead_span = dominant_spans[0]
    baseline_candidates = [
        float(span["origin"].y)
        for span in dominant_spans
        if span.get("origin") is not None
    ]
    baseline_y = baseline_candidates[len(baseline_candidates) // 2] if baseline_candidates else float(bbox.y1 - 1)

    return {
        "kind": "fragment_style",
        "text": fragment.get("original_text") or lead_span.get("text"),
        "bbox": fitz.Rect(bbox),
        "font_name": lead_span.get("font_name") or fragment.get("font_name"),
        "font_size": float(lead_span.get("font_size") or fragment.get("font_size") or max(bbox.height, 11.0)),
        "flags": int(lead_span.get("flags", fragment.get("flags", 0)) or 0),
        "color": lead_span.get("color", (0.0, 0.0, 0.0)),
        "origin": fitz.Point(bbox.x0, baseline_y),
    }


def style_for_line_fragment(page_index: dict[str, Any], fragment: dict[str, Any]) -> dict[str, Any] | None:
    bbox = rect_from_payload(fragment.get("pdf_bbox"))
    if bbox is None:
        return None

    local_style = style_from_local_spans(page_index, fragment, bbox)
    if local_style is not None:
        return local_style

    candidate = find_style_near_rect(page_index, bbox)
    if candidate:
        origin = candidate.get("origin") or fitz.Point(bbox.x0, bbox.y1 - 1)
        return {
            "kind": "fragment_style_fallback",
            "text": fragment.get("original_text") or candidate.get("text"),
            "bbox": fitz.Rect(bbox),
            "font_name": candidate.get("font_name") or fragment.get("font_name"),
            "font_size": float(candidate.get("font_size") or fragment.get("font_size") or max(bbox.height, 11.0)),
            "flags": int(candidate.get("flags", fragment.get("flags", 0)) or 0),
            "color": candidate.get("color", (0.0, 0.0, 0.0)),
            "origin": fitz.Point(bbox.x0, float(origin.y)),
        }

    return {
        "bbox": bbox,
        "font_name": fragment.get("font_name"),
        "font_size": float(fragment.get("font_size") or max(bbox.height, 11.0)),
        "flags": int(fragment.get("flags", 0)),
        "color": (0.0, 0.0, 0.0),
        "origin": fitz.Point(bbox.x0, bbox.y1 - 1),
    }


def reflow_line(
    doc: fitz.Document,
    page: fitz.Page,
    page_index: dict[str, Any],
    line_fragments: list[dict[str, Any]],
    font_cache: dict[str, fitz.Font],
    embedded_cache: dict[int, fitz.Font],
) -> tuple[bool, list[str]]:
    warnings: list[str] = []
    prepared: list[dict[str, Any]] = []

    for fragment in line_fragments:
        original_text = (fragment.get("original_text") or "").strip()
        new_text = (fragment.get("new_text") or "").strip()
        bbox = rect_from_payload(fragment.get("pdf_bbox"))
        if not original_text or bbox is None:
            continue

        style_source = style_for_line_fragment(page_index, fragment)
        if style_source is None:
            continue

        prepared.append(
            {
                "original_text": original_text,
                "new_text": new_text,
                "bbox": fitz.Rect(bbox),
                "style_source": style_source,
            }
        )

    if not prepared:
        return False, ['Could not collect line fragments for reflow.']

    prepared.sort(key=lambda item: item["bbox"].x0)
    line_rect = union_rects([item["bbox"] for item in prepared])
    line_rect = fitz.Rect(line_rect.x0 - 2, line_rect.y0 - 2, line_rect.x1 + 2, line_rect.y1 + 2)

    line_baselines = sorted(
        float((item["style_source"].get("origin") or fitz.Point(item["bbox"].x0, item["bbox"].y1 - 1)).y)
        for item in prepared
    )
    line_origin_y = line_baselines[len(line_baselines) // 2] if line_baselines else float(prepared[0]["bbox"].y1 - 1)

    for index, item in enumerate(prepared):
        font, font_warning = resolve_font(
            doc,
            page_index,
            item["style_source"],
            item["new_text"],
            font_cache,
            embedded_cache,
        )
        if font_warning:
            warnings.append(font_warning)

        font_size = float(item["style_source"].get("font_size", item["bbox"].height))
        item["font"] = font
        item["font_size"] = font_size
        item["color"] = item["style_source"].get("color", (0.0, 0.0, 0.0))
        item["origin_y"] = line_origin_y
        item["text_width"] = font.text_length(item["new_text"], fontsize=font_size)

    page.add_redact_annot(line_rect, fill=(1, 1, 1))
    page.apply_redactions()

    cursor_x = prepared[0]["bbox"].x0
    previous_written_index = None
    for index, item in enumerate(prepared):
        if previous_written_index is not None:
            left_boundary = max(
                prepared[previous_written_index + 1]["bbox"].x0 - prepared[previous_written_index]["bbox"].x1,
                0.0,
            ) if previous_written_index + 1 < len(prepared) else 0.0
            right_boundary = max(item["bbox"].x0 - prepared[index - 1]["bbox"].x1, 0.0) if index > 0 else 0.0
            cursor_x += max(left_boundary, right_boundary)

        if not item["new_text"]:
            continue

        writer = fitz.TextWriter(page.rect, color=item["color"])
        writer.append(
            fitz.Point(cursor_x, item["origin_y"]),
            item["new_text"],
            font=item["font"],
            fontsize=item["font_size"],
        )
        writer.write_text(page, overlay=True)

        cursor_x += item["text_width"]
        previous_written_index = index

    return True, warnings


def apply_single_fragment_edit(
    doc: fitz.Document,
    page: fitz.Page,
    page_index: dict[str, Any],
    fragment: dict[str, Any],
    font_cache: dict[str, fitz.Font],
    embedded_cache: dict[int, fitz.Font],
) -> tuple[bool, list[str]]:
    warnings: list[str] = []
    original_text = (fragment.get("original_text") or "").strip()
    new_text = (fragment.get("new_text") or "").strip()
    target_rect = rect_from_payload(fragment.get("pdf_bbox"))

    candidate = find_best_candidate(page_index, original_text, target_rect)
    edit_rect = candidate["bbox"] if candidate else None
    style_source = candidate

    if edit_rect is None:
        edit_rect = search_with_variants(page, page_index, original_text, target_rect)
        if edit_rect:
            style_source = find_style_near_rect(page_index, edit_rect)

    if edit_rect is None:
        edit_rect = find_words_rect(page_index, original_text, target_rect)
        if edit_rect:
            style_source = find_style_near_rect(page_index, edit_rect)

    if edit_rect is None or style_source is None:
        return False, [f'Text not found on page {page.number + 1}: "{original_text[:50]}"']

    plan = {
        "page_number": page.number,
        "original_text": original_text,
        "new_text": new_text,
        "rect": fitz.Rect(edit_rect),
        "origin": style_source.get("origin") or fitz.Point(edit_rect.x0, edit_rect.y1 - 1),
        "font_name": style_source.get("font_name"),
        "font_size": float(style_source.get("font_size", 11.0)),
        "color": style_source.get("color", (0.0, 0.0, 0.0)),
    }

    page.add_redact_annot(plan["rect"], fill=(1, 1, 1))
    page.apply_redactions()

    if not new_text:
        return True, warnings

    font, font_warning = resolve_font(doc, page_index, plan, new_text, font_cache, embedded_cache)
    if font_warning:
        warnings.append(font_warning)

    max_width = estimate_write_width(page_index, plan)
    font_size, kept_original_size = fit_font_size(font, new_text, plan["font_size"], max_width)
    if kept_original_size:
        warnings.append(
            f'Text on page {plan["page_number"] + 1} kept its original font size and may extend past the original box: "{new_text[:50]}"'
        )

    writer = fitz.TextWriter(page.rect, color=plan["color"])
    writer.append(plan["origin"], new_text, font=font, fontsize=font_size)
    writer.write_text(page, overlay=True)
    return True, warnings


def apply_edits(source_path: Path, output_path: Path, fragments: list[dict[str, Any]]) -> dict[str, Any]:
    doc = fitz.open(source_path)
    page_cache: dict[int, dict[str, Any]] = {}
    font_cache: dict[str, fitz.Font] = {}
    embedded_cache: dict[int, fitz.Font] = {}
    warnings: list[str] = []
    processed_lines: set[str] = set()
    applied = 0

    def get_page_index(page_number: int, refresh: bool = False) -> dict[str, Any]:
        if refresh or page_number not in page_cache:
            page_cache[page_number] = build_page_index(doc[page_number])
        return page_cache[page_number]

    for fragment in fragments:
        original_text = (fragment.get("original_text") or "").strip()
        new_text = (fragment.get("new_text") or "").strip()

        try:
            page_number = int(fragment.get("page_number", 1)) - 1
        except (TypeError, ValueError):
            warnings.append("Invalid page number in one of the edits.")
            continue

        if not original_text or original_text == new_text:
            continue

        if page_number < 0 or page_number >= len(doc):
            warnings.append(f"Page {page_number + 1} is out of range.")
            continue

        page = doc[page_number]
        line_fragments = line_fragments_from_payload(fragment)
        if line_fragments:
            payload_key = line_payload_key(page_number, line_fragments)
            if payload_key in processed_lines:
                continue

            success, line_warnings = reflow_line(
                doc,
                page,
                get_page_index(page_number),
                line_fragments,
                font_cache,
                embedded_cache,
            )
            warnings.extend(line_warnings)
            if success:
                applied += 1
                processed_lines.add(payload_key)
                page_cache.pop(page_number, None)
            else:
                warnings.append(f'Could not reflow line containing: "{original_text[:30]}"')
            continue

        success, fragment_warnings = apply_single_fragment_edit(
            doc,
            page,
            get_page_index(page_number),
            fragment,
            font_cache,
            embedded_cache,
        )
        warnings.extend(fragment_warnings)
        if success:
            applied += 1
            page_cache.pop(page_number, None)

    doc.save(output_path, garbage=4, deflate=True, clean=True)
    doc.close()
    return {"applied": applied, "warnings": unique_warnings(warnings)}


if __name__ == "__main__":
    app.run(debug=True, port=5001)
