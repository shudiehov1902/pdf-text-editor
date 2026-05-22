pdfjsLib.GlobalWorkerOptions.workerSrc =
  "https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.worker.min.js";

const SCALE = 1.5;
const ACCENT_CHARS = new Set([
  "´", "`", "ˆ", "ˇ", "˜", "¨", "˚", "¸", "˝", "’", "'",
  "\u0301", "\u0300", "\u0302", "\u030C", "\u0303",
  "\u0308", "\u030A", "\u0327", "\u030B"
]);
const COMPOSE = new Map(Object.entries({
  "a´": "á", "A´": "Á", "e´": "é", "E´": "É",
  "i´": "í", "ı´": "í", "I´": "Í", "o´": "ó", "O´": "Ó",
  "u´": "ú", "U´": "Ú", "y´": "ý", "Y´": "Ý",
  "aˇ": "ä", "Aˇ": "Ä", "a¨": "ä", "A¨": "Ä",
  "oˆ": "ô", "Oˆ": "Ô", "oˇ": "ô", "Oˇ": "Ô",
  "o¨": "ö", "O¨": "Ö",
  "u¨": "ü", "U¨": "Ü", "lˇ": "ľ", "Lˇ": "Ľ",
  "sˇ": "š", "Sˇ": "Š", "cˇ": "č", "Cˇ": "Č",
  "zˇ": "ž", "Zˇ": "Ž", "tˇ": "ť", "Tˇ": "Ť",
  "dˇ": "ď", "Dˇ": "Ď", "nˇ": "ň", "Nˇ": "Ň",
  "rˇ": "ř", "Rˇ": "Ř", "l´": "ĺ", "L´": "Ĺ",
  "r´": "ŕ", "R´": "Ŕ", "aˆ": "â", "Aˆ": "Â",
  "eˆ": "ê", "Eˆ": "Ê", "iˆ": "î", "Iˆ": "Î",
  "t’": "ť", "T’": "Ť", "t'": "ť", "T'": "Ť",
  "d’": "ď", "D’": "Ď", "d'": "ď", "D'": "Ď",
  "n’": "ň", "N’": "Ň", "n'": "ň", "N'": "Ň",
  "l’": "ľ", "L’": "Ľ", "l'": "ľ", "L'": "Ľ",
  "c’": "ć", "C’": "Ć", "c'": "ć", "C'": "Ć",
}));

let currentDocumentId = null;
let currentFileName = null;
let pdfDocument = null;
const backendFragmentsByPage = new Map();
const pageSpans = new Map();
const lineMasks = new Map();
const edits = new Map();

let activeSpan = null;
let activeFragment = null;
let isFinishingInlineEdit = false;

const btnSelect = document.getElementById("btnSelect");
const fileInput = document.getElementById("fileInput");
const filenameEl = document.getElementById("filename");
const editBadge = document.getElementById("editBadge");
const btnSave = document.getElementById("btnSave");
const statusEl = document.getElementById("status");
const dropZone = document.getElementById("dropZone");
const viewer = document.getElementById("viewer");
const warningPanel = document.getElementById("warningPanel");
const textMeasure = document.createElement("span");
textMeasure.className = "textMeasure";
document.body.appendChild(textMeasure);


btnSelect.addEventListener("click", () => fileInput.click());
fileInput.addEventListener("change", (event) => {
  const file = event.target.files[0];
  if (file) {
    handleFile(file);
  }
  event.target.value = "";
});

dropZone.addEventListener("click", () => fileInput.click());

document.addEventListener("dragover", (event) => {
  event.preventDefault();
  dropZone.classList.add("dropZone--over");
});

document.addEventListener("dragleave", () => {
  dropZone.classList.remove("dropZone--over");
});

document.addEventListener("drop", (event) => {
  event.preventDefault();
  dropZone.classList.remove("dropZone--over");
  const file = event.dataTransfer.files[0];
  if (file && file.type === "application/pdf") {
    handleFile(file);
  }
});

btnSave.addEventListener("click", async () => {
  finishInlineEditing({ commit: true });
  if (!currentDocumentId || edits.size === 0) {
    updateSaveState();
    return;
  }

  setStatus("Generujem upravené PDF...", "info");
  btnSave.disabled = true;

  try {
    const exportEdits = buildExportEdits();
    if (exportEdits.length === 0) {
      throw new Error("Nie sú pripravené žiadne zmeny na export.");
    }

    const response = await fetch("/api/generate_pdf", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        document_id: currentDocumentId,
        edited_fragments: exportEdits,
      }),
    });

    const data = await response.json();
    if (!response.ok || !data.success) {
      throw new Error(data.message || "Nepodarilo sa vygenerovať PDF.");
    }

    showWarnings(data.warnings || []);

    const anchor = document.createElement("a");
    anchor.href = data.output_url || `/api/output?document_id=${currentDocumentId}`;
    anchor.download = `edited_${currentFileName || "document.pdf"}`;
    document.body.appendChild(anchor);
    anchor.click();
    document.body.removeChild(anchor);

    const warningSuffix = data.warnings?.length ? `, upozornení: ${data.warnings.length}` : "";
    setStatus(`Hotovo. Aplikovaných zmien: ${data.applied_fragments}${warningSuffix}.`, "ok");
  } catch (error) {
    setStatus(error.message || "Nastala chyba pri generovaní PDF.", "error");
  } finally {
    updateSaveState();
  }
});


async function handleFile(file) {
  finishInlineEditing({ commit: true });
  setStatus("Nahrávam PDF na server...", "info");
  filenameEl.textContent = file.name;
  currentFileName = file.name;
  currentDocumentId = null;
  pdfDocument = null;
  backendFragmentsByPage.clear();
  pageSpans.clear();
  lineMasks.clear();
  edits.clear();
  updateBadge();
  updateSaveState();
  showWarnings([]);

  try {
    const formData = new FormData();
    formData.append("pdf", file);

    const uploadResponse = await fetch("/api/upload", {
      method: "POST",
      body: formData,
    });
    const uploadData = await uploadResponse.json();
    if (!uploadResponse.ok || !uploadData.success) {
      throw new Error(uploadData.message || "Upload zlyhal.");
    }

    currentDocumentId = uploadData.document_id;
    const buffer = await file.arrayBuffer();
    pdfDocument = await pdfjsLib.getDocument({ data: buffer }).promise;
    const backendPageCount = await loadDocumentFragments(currentDocumentId);

    dropZone.hidden = true;
    viewer.hidden = false;
    viewer.innerHTML = "";

    const fragmentHint = backendPageCount ? `, LaTeX strán: ${backendPageCount}` : "";
    setStatus(`Renderujem ${pdfDocument.numPages} strán${fragmentHint}...`, "info");

    for (let pageNumber = 1; pageNumber <= pdfDocument.numPages; pageNumber += 1) {
      await renderPage(pageNumber);
    }

    setStatus("PDF je pripravené. Kliknite na ľubovoľný text pre úpravu.", "ok");
  } catch (error) {
    setStatus(error.message || "Nepodarilo sa načítať PDF.", "error");
    viewer.hidden = true;
    viewer.innerHTML = "";
    dropZone.hidden = false;
    currentDocumentId = null;
  } finally {
    updateSaveState();
  }
}


async function renderPage(pageNumber) {
  const page = await pdfDocument.getPage(pageNumber);
  const viewport = page.getViewport({ scale: SCALE });
  pageSpans.set(pageNumber, []);

  const canvas = document.createElement("canvas");
  canvas.width = Math.floor(viewport.width);
  canvas.height = Math.floor(viewport.height);

  await page.render({
    canvasContext: canvas.getContext("2d"),
    viewport,
  }).promise;

  const textLayer = document.createElement("div");
  textLayer.className = "textLayer";
  textLayer.style.width = `${canvas.width}px`;
  textLayer.style.height = `${canvas.height}px`;

  const backendFragments = backendFragmentsByPage.get(pageNumber);
  if (backendFragments?.length) {
    buildBackendTextSpans(backendFragments, textLayer, viewport, pageNumber);
  } else {
    const textContent = await page.getTextContent();
    const normalizedItems = normalizeTextItems(textContent.items, viewport, textContent.styles || {});
    buildTextSpans(normalizedItems, textLayer, viewport, pageNumber);
  }

  const wrapper = document.createElement("article");
  wrapper.className = "pageWrapper";
  wrapper.appendChild(canvas);
  wrapper.appendChild(textLayer);
  viewer.appendChild(wrapper);
}


async function loadDocumentFragments(documentId) {
  backendFragmentsByPage.clear();

  try {
    const response = await fetch(`/api/fragments?document_id=${encodeURIComponent(documentId)}`);
    const data = await response.json();
    if (!response.ok || !data.success) {
      throw new Error(data.message || "Nepodarilo sa načítať textové fragmenty.");
    }

    for (const page of data.pages || []) {
      if (page.mode === "backend" && Array.isArray(page.fragments) && page.fragments.length > 0) {
        backendFragmentsByPage.set(page.page_number, page.fragments);
      }
    }

    return data.latex_like_pages?.length || 0;
  } catch (error) {
    console.warn("Fragment fallback unavailable:", error);
    backendFragmentsByPage.clear();
    return 0;
  }
}


function composePair(baseChar, accentChar) {
  return COMPOSE.get(`${baseChar}${accentChar}`) || null;
}


function composeDecomposedText(text) {
  if (!text) {
    return "";
  }

  const chars = Array.from(text.replaceAll("ı", "i"));
  let result = "";

  for (let index = 0; index < chars.length; index += 1) {
    const current = chars[index];
    const next = chars[index + 1];
    const nextNext = chars[index + 2];

    if (ACCENT_CHARS.has(current) && next) {
      const composed = composePair(next, current);
      if (composed) {
        result += composed;
        index += 1;
        continue;
      }
    }

    if (next && ACCENT_CHARS.has(next)) {
      const accentBelongsToNextBase =
        next !== "’" &&
        nextNext &&
        !!composePair(nextNext, next);

      if (!accentBelongsToNextBase) {
        const composed = composePair(current, next);
        if (composed) {
          result += composed;
          index += 1;
          continue;
        }
      }
    }

    result += current;
  }

  return result.normalize("NFC");
}


function containsAccentChar(text) {
  return Array.from(text || "").some((char) => ACCENT_CHARS.has(char));
}


function isPureAccentText(text) {
  const trimmed = (text || "").trim();
  return trimmed.length > 0 && Array.from(trimmed).every((char) => ACCENT_CHARS.has(char));
}


function prepareTextItem(item, viewport, styles, sourceIndex) {
  const transform = pdfjsLib.Util.transform(viewport.transform, item.transform);
  const angle = Math.atan2(transform[1], transform[0]);
  const fontHeight = Math.sqrt(transform[2] ** 2 + transform[3] ** 2);
  const left = transform[4];
  const top = transform[5] - fontHeight;
  const width = Math.max((item.width || 0) * SCALE, fontHeight * 0.35);
  const height = fontHeight;
  const style = styles[item.fontName] || {};

  return {
    sourceIndex,
    fontName: item.fontName,
    rawText: item.str,
    str: composeDecomposedText(item.str),
    left,
    top,
    width,
    height,
    right: left + width,
    bottom: top + height,
    baseline: transform[5],
    fontHeight,
    angle,
    fontFamily: style.fontFamily || "serif",
  };
}


function isSameVisualLine(leftItem, rightItem) {
  const baselineDelta = Math.abs(leftItem.baseline - rightItem.baseline);
  const angleDelta = Math.abs(leftItem.angle - rightItem.angle);
  return baselineDelta <= Math.max(leftItem.fontHeight, rightItem.fontHeight) * 0.4 && angleDelta <= 0.03;
}


function shouldMergeLatexItems(current, next) {
  if (!isSameVisualLine(current, next)) {
    return false;
  }

  const gap = next.left - current.right;
  const maxGap = Math.max(current.fontHeight, next.fontHeight) * 0.45;
  if (gap < -2 || gap > maxGap) {
    return false;
  }

  const merged = composeDecomposedText(current.rawText + next.rawText);
  const separate = composeDecomposedText(current.rawText) + composeDecomposedText(next.rawText);
  const namesDiffer = current.fontName && next.fontName && current.fontName !== next.fontName;
  const accentDrivenMerge =
    isPureAccentText(current.rawText) ||
    isPureAccentText(next.rawText) ||
    containsAccentChar(current.rawText) ||
    containsAccentChar(next.rawText) ||
    merged !== separate;

  if (namesDiffer && !accentDrivenMerge) {
    return false;
  }

  return accentDrivenMerge;
}


function mergePreparedTextItems(current, next) {
  const rawText = current.rawText + next.rawText;
  const top = Math.min(current.top, next.top);
  const bottom = Math.max(current.bottom, next.bottom);
  const right = Math.max(current.right, next.right);

  return {
    ...current,
    rawText,
    str: composeDecomposedText(rawText),
    top,
    bottom,
    width: right - current.left,
    height: bottom - top,
    right,
    fontHeight: Math.max(current.fontHeight, next.fontHeight),
    baseline: Math.max(current.baseline, next.baseline),
  };
}


function normalizeTextItems(items, viewport, styles) {
  const prepared = items
    .filter((item) => item.str && item.str.trim() !== "")
    .map((item, index) => prepareTextItem(item, viewport, styles, index));

  const normalized = [];
  for (let index = 0; index < prepared.length; index += 1) {
    let current = prepared[index];

    while (index + 1 < prepared.length && shouldMergeLatexItems(current, prepared[index + 1])) {
      current = mergePreparedTextItems(current, prepared[index + 1]);
      index += 1;
    }

    normalized.push({
      ...current,
      str: composeDecomposedText(current.rawText),
    });
  }

  return normalized;
}


function buildTextSpans(items, container, viewport, pageNumber) {
  items.forEach((item, index) => {
    const fragmentId = `${pageNumber}:${index}`;
    const pdfBbox = viewportRectToPdf(viewport, item.left, item.top, item.width || item.fontHeight, item.height);

    const span = document.createElement("span");
    span.className = "textFragment";
    span.textContent = item.str;
    span.style.left = `${item.left}px`;
    span.style.top = `${item.top}px`;
    span.style.width = `${Math.max(item.width, item.fontHeight * 0.5)}px`;
    span.style.height = `${Math.max(item.height, item.fontHeight)}px`;
    span.style.lineHeight = `${Math.max(item.height, item.fontHeight)}px`;
    span.style.fontSize = `${item.fontHeight}px`;
    span.style.fontFamily = item.fontFamily;
    span.style.transform = item.angle ? `rotate(${item.angle}rad)` : "";

    span.dataset.fragmentId = fragmentId;
    span.dataset.originalText = item.str;

    const fragment = {
      fragment_id: fragmentId,
      page_number: pageNumber,
      original_text: item.str,
      new_text: item.str,
      pdf_bbox: pdfBbox,
    };

    applySpanState(span, edits.get(fragmentId));
    registerPageSpan(pageNumber, span, fragment);

    span.addEventListener("click", (event) => {
      event.stopPropagation();
      startInlineEdit(span, fragment, {
        clientX: event.clientX,
        clientY: event.clientY,
      });
    });

    container.appendChild(span);
  });
}


function buildBackendTextSpans(fragments, container, viewport, pageNumber) {
  fragments.forEach((fragment, index) => {
    const fragmentId = `${pageNumber}:${index}`;
    const lineKey = `${pageNumber}:backend:${fragment.line_id ?? index}`;
    const rect = fitzRectToViewport(viewport, fragment.pdf_bbox);
    const span = document.createElement("span");
    span.className = "textFragment";
    span.textContent = fragment.original_text;
    span.style.left = `${rect.left}px`;
    span.style.top = `${rect.top}px`;
    span.style.width = `${Math.max(rect.width, 6)}px`;
    span.style.height = `${Math.max(rect.height, 6)}px`;
    span.style.lineHeight = `${Math.max(rect.height, 6)}px`;
    span.style.fontSize = `${Math.max((fragment.font_size || 0) * viewport.scale, rect.height * 0.85, 10)}px`;
    span.style.fontFamily = fragmentFontFamily(fragment);
    span.style.fontStyle = isItalicFragment(fragment) ? "italic" : "";
    span.style.fontWeight = isBoldFragment(fragment) ? "700" : "400";
    span.style.whiteSpace = "nowrap";

    span.dataset.fragmentId = fragmentId;
    span.dataset.originalText = fragment.original_text;
    span.dataset.lineKey = lineKey;

    const fragmentState = {
      fragment_id: fragmentId,
      page_number: pageNumber,
      original_text: fragment.original_text,
      new_text: fragment.original_text,
      pdf_bbox: fragment.pdf_bbox,
      font_name: fragment.font_name,
      font_size: fragment.font_size,
      flags: fragment.flags,
      line_id: fragment.line_id,
      line_key: lineKey,
    };

    applySpanState(span, edits.get(fragmentId));
    registerPageSpan(pageNumber, span, fragmentState);

    span.addEventListener("click", (event) => {
      event.stopPropagation();
      startInlineEdit(span, fragmentState, {
        clientX: event.clientX,
        clientY: event.clientY,
      });
    });

    container.appendChild(span);
  });
}


function viewportRectToPdf(viewport, left, top, width, height) {
  const [x0, y1] = viewport.convertToPdfPoint(left, top + height);
  const [x1, y0] = viewport.convertToPdfPoint(left + width, top);

  return {
    x0: Math.min(x0, x1),
    y0: Math.min(y0, y1),
    x1: Math.max(x0, x1),
    y1: Math.max(y0, y1),
  };
}


function pdfRectToViewport(viewport, pdfBbox) {
  const rect = viewport.convertToViewportRectangle([
    pdfBbox.x0,
    pdfBbox.y0,
    pdfBbox.x1,
    pdfBbox.y1,
  ]);

  const left = Math.min(rect[0], rect[2]);
  const top = Math.min(rect[1], rect[3]);
  const right = Math.max(rect[0], rect[2]);
  const bottom = Math.max(rect[1], rect[3]);

  return {
    left,
    top,
    width: right - left,
    height: bottom - top,
  };
}


function fitzRectToViewport(viewport, pdfBbox) {
  const viewBox = viewport.viewBox || [0, 0, viewport.width / viewport.scale, viewport.height / viewport.scale];
  const pageHeight = viewBox[3] - viewBox[1];
  const rect = viewport.convertToViewportRectangle([
    pdfBbox.x0,
    pageHeight - pdfBbox.y1,
    pdfBbox.x1,
    pageHeight - pdfBbox.y0,
  ]);

  const left = Math.min(rect[0], rect[2]);
  const top = Math.min(rect[1], rect[3]);
  const right = Math.max(rect[0], rect[2]);
  const bottom = Math.max(rect[1], rect[3]);

  return {
    left,
    top,
    width: right - left,
    height: bottom - top,
  };
}


function fragmentFontFamily(fragment) {
  const name = (fragment.font_name || "").toLowerCase();
  if (name.includes("cour")) {
    return '"SF Mono", "Menlo", monospace';
  }
  if (name.includes("helv") || name.includes("arial") || name.includes("sans")) {
    return '"Avenir Next", "Segoe UI", sans-serif';
  }
  return '"Georgia", "Times New Roman", serif';
}


function isItalicFragment(fragment) {
  const name = (fragment.font_name || "").toLowerCase();
  return Boolean((fragment.flags & 2) || name.includes("italic") || name.includes("oblique") || name.includes("cmti"));
}


function isBoldFragment(fragment) {
  const name = (fragment.font_name || "").toLowerCase();
  return Boolean((fragment.flags & 16) || name.includes("bold") || name.includes("cmbx"));
}


function spanBaseLeft(span) {
  return parseFloat(span.dataset.baseLeft) || 0;
}


function spanBaseTop(span) {
  return parseFloat(span.dataset.baseTop) || 0;
}


function spanBaseWidth(span) {
  return parseFloat(span.dataset.baseWidth) || 0;
}


function spanBaseHeight(span) {
  return parseFloat(span.dataset.baseHeight) || parseFloat(span.style.fontSize) || 12;
}


function sanitizeInlineText(value) {
  return (value || "")
    .replace(/[\r\n]+/g, " ");
}


function commitReadyText(value) {
  return sanitizeInlineText(value)
    .replace(/\u00a0/g, " ")
    .trim();
}


function placeCaretAtEnd(element) {
  const selection = window.getSelection();
  if (!selection) {
    return;
  }

  const range = document.createRange();
  range.selectNodeContents(element);
  range.collapse(false);
  selection.removeAllRanges();
  selection.addRange(range);
}


function placeCaretAtPoint(element, clientX, clientY) {
  const selection = window.getSelection();
  if (!selection || typeof clientX !== "number" || typeof clientY !== "number") {
    placeCaretAtEnd(element);
    return;
  }

  let range = null;

  if (document.caretPositionFromPoint) {
    const position = document.caretPositionFromPoint(clientX, clientY);
    if (position && (position.offsetNode === element || element.contains(position.offsetNode))) {
      range = document.createRange();
      range.setStart(position.offsetNode, position.offset);
      range.collapse(true);
    }
  } else if (document.caretRangeFromPoint) {
    const browserRange = document.caretRangeFromPoint(clientX, clientY);
    if (browserRange && (browserRange.startContainer === element || element.contains(browserRange.startContainer))) {
      range = browserRange;
      range.collapse(true);
    }
  }

  if (!range) {
    const rect = element.getBoundingClientRect();
    if (clientX <= rect.left + rect.width * 0.35) {
      range = document.createRange();
      range.selectNodeContents(element);
      range.collapse(true);
      selection.removeAllRanges();
      selection.addRange(range);
      return;
    }

    placeCaretAtEnd(element);
    return;
  }

  selection.removeAllRanges();
  selection.addRange(range);
}


function measureTextWidth(span, text) {
  const style = window.getComputedStyle(span);
  textMeasure.style.fontFamily = style.fontFamily;
  textMeasure.style.fontSize = style.fontSize;
  textMeasure.style.fontWeight = style.fontWeight;
  textMeasure.style.fontStyle = style.fontStyle;
  textMeasure.style.letterSpacing = style.letterSpacing;
  textMeasure.textContent = text || " ";
  return Math.ceil(textMeasure.getBoundingClientRect().width) + 6;
}


function gapBetweenSpans(previousSpan, currentSpan) {
  return Math.max(
    spanBaseLeft(currentSpan) - (spanBaseLeft(previousSpan) + spanBaseWidth(previousSpan)),
    0,
  );
}


function previewTextForSpan(span, activeFragmentId = null, liveText = null) {
  const fragmentId = span.dataset.fragmentId;
  if (activeFragmentId && fragmentId === activeFragmentId) {
    return sanitizeInlineText(liveText ?? span.textContent);
  }

  const edit = edits.get(fragmentId);
  return edit ? edit.new_text : (span.dataset.originalText || "");
}


function lineSignature(lineSpans) {
  return lineSpans.map((span) => span.dataset.fragmentId || "").join("|");
}


function updateLineMask(lineSpans, visible) {
  if (!lineSpans.length) {
    return;
  }

  const signature = lineSignature(lineSpans);
  const existingMask = lineMasks.get(signature);

  if (!visible) {
    if (existingMask) {
      existingMask.remove();
      lineMasks.delete(signature);
    }
    return;
  }

  const layer = lineSpans[0].parentElement;
  if (!layer) {
    return;
  }

  const mask = existingMask || document.createElement("div");
  mask.className = "textLineMask";

  if (!existingMask) {
    layer.insertBefore(mask, layer.firstChild);
    lineMasks.set(signature, mask);
  } else if (mask.parentElement !== layer) {
    mask.remove();
    layer.insertBefore(mask, layer.firstChild);
  }

  const metrics = lineSpans.flatMap((span) => {
    const currentLeft = parseFloat(span.style.left) || 0;
    const currentTop = parseFloat(span.style.top) || 0;
    const currentWidth = parseFloat(span.style.width) || spanBaseWidth(span);
    const currentHeight = parseFloat(span.style.height) || spanBaseHeight(span);
    const baseLeft = spanBaseLeft(span);
    const baseTop = spanBaseTop(span);
    const baseWidth = spanBaseWidth(span);
    const baseHeight = spanBaseHeight(span);

    return [
      { left: currentLeft, top: currentTop, width: currentWidth, height: currentHeight },
      { left: baseLeft, top: baseTop, width: baseWidth, height: baseHeight },
    ];
  });

  const left = Math.max(Math.min(...metrics.map((item) => item.left)) - 4, 0);
  const top = Math.max(Math.min(...metrics.map((item) => item.top)) - 2, 0);
  const right = Math.max(...metrics.map((item) => item.left + item.width)) + 6;
  const bottom = Math.max(...metrics.map((item) => item.top + item.height)) + 2;

  mask.style.left = `${left}px`;
  mask.style.top = `${top}px`;
  mask.style.width = `${Math.max(right - left, 6)}px`;
  mask.style.height = `${Math.max(bottom - top, 6)}px`;
}


function renderLinePreview(lineSpans, activeFragmentId = null, liveText = null) {
  if (!lineSpans.length) {
    return;
  }

  const orderedSpans = [...lineSpans].sort((left, right) => spanBaseLeft(left) - spanBaseLeft(right));
  const lineHasOverlay = Boolean(activeFragmentId) || orderedSpans.some((span) => edits.has(span.dataset.fragmentId));
  let cursorLeft = spanBaseLeft(orderedSpans[0]);

  orderedSpans.forEach((span, index) => {
    if (index > 0) {
      cursorLeft += gapBetweenSpans(orderedSpans[index - 1], span);
    }

    const fragmentId = span.dataset.fragmentId;
    const originalText = span.dataset.originalText || "";
    const edit = edits.get(fragmentId);
    const isActive = activeFragmentId === fragmentId;
    const text = previewTextForSpan(span, activeFragmentId, liveText);
    const width = isActive
      ? Math.max(measureTextWidth(span, text), 12)
      : edit
        ? (text ? Math.max(measureTextWidth(span, text), 6) : 0)
        : Math.max(spanBaseWidth(span), 6);
    const height = Math.max(spanBaseHeight(span), 6);

    span.style.left = `${cursorLeft}px`;
    span.style.top = `${spanBaseTop(span)}px`;
    span.style.width = `${width}px`;
    span.style.height = `${height}px`;
    span.style.lineHeight = `${height}px`;
    span.dataset.currentText = text;

    if (!isActive && span.textContent !== text) {
      span.textContent = text;
    }

    span.classList.toggle("textFragment--preview", lineHasOverlay);

    if (isActive) {
      span.classList.remove("textFragment--edited");
      span.classList.add("textFragment--editing");
      span.title = "";
    } else if (edit) {
      span.classList.remove("textFragment--editing");
      span.classList.add("textFragment--edited");
      span.title = `${originalText} → ${edit.new_text}`;
    } else {
      span.classList.remove("textFragment--editing");
      span.classList.remove("textFragment--edited");
      span.title = "";
    }

    cursorLeft += width;
  });

  updateLineMask(orderedSpans, lineHasOverlay);
}


function handleInlineInput(event) {
  if (event.currentTarget !== activeSpan || !activeFragment) {
    return;
  }

  const sanitized = sanitizeInlineText(activeSpan.textContent);
  if (activeSpan.textContent !== sanitized) {
    activeSpan.textContent = sanitized;
    placeCaretAtEnd(activeSpan);
  }

  const lineSpans = getLineSpans(activeSpan, pageSpans.get(activeFragment.page_number) || []);
  renderLinePreview(lineSpans, activeFragment.fragment_id, sanitized);
}


function handleInlineKeydown(event) {
  if (event.key === "Enter") {
    event.preventDefault();
    finishInlineEditing({ commit: true });
    return;
  }

  if (event.key === "Escape") {
    event.preventDefault();
    finishInlineEditing({ commit: false });
  }
}


function handleInlineBlur(event) {
  if (isFinishingInlineEdit || event.currentTarget !== activeSpan) {
    return;
  }

  finishInlineEditing({ commit: true });
}


function addInlineEditorListeners(span) {
  span.addEventListener("input", handleInlineInput);
  span.addEventListener("keydown", handleInlineKeydown);
  span.addEventListener("blur", handleInlineBlur);
}


function removeInlineEditorListeners(span) {
  span.removeEventListener("input", handleInlineInput);
  span.removeEventListener("keydown", handleInlineKeydown);
  span.removeEventListener("blur", handleInlineBlur);
}


function startInlineEdit(span, fragment, caretPoint = null) {
  if (activeSpan === span) {
    requestAnimationFrame(() => {
      span.focus();
      if (caretPoint) {
        placeCaretAtPoint(span, caretPoint.clientX, caretPoint.clientY);
      }
    });
    return;
  }

  finishInlineEditing({ commit: true });
  activeSpan = span;
  activeFragment = fragment;

  const currentEdit = edits.get(fragment.fragment_id);
  const initialText = currentEdit ? currentEdit.new_text : fragment.original_text;

  span.textContent = initialText;
  span.dataset.currentText = initialText;
  span.contentEditable = "true";
  span.spellcheck = false;
  span.setAttribute("role", "textbox");
  addInlineEditorListeners(span);

  const lineSpans = getLineSpans(span, pageSpans.get(fragment.page_number) || []);
  renderLinePreview(lineSpans, fragment.fragment_id, initialText);
  updateSaveState();

  requestAnimationFrame(() => {
    span.focus();
    if (caretPoint) {
      placeCaretAtPoint(span, caretPoint.clientX, caretPoint.clientY);
    } else {
      placeCaretAtEnd(span);
    }
  });
}


function finishInlineEditing({ commit }) {
  if (!activeSpan || !activeFragment || isFinishingInlineEdit) {
    return;
  }

  isFinishingInlineEdit = true;
  const span = activeSpan;
  const fragment = activeFragment;
  const fragmentId = fragment.fragment_id;
  const lineSpans = getLineSpans(span, pageSpans.get(fragment.page_number) || []);
  const finalText = commitReadyText(span.textContent);

  removeInlineEditorListeners(span);
  span.removeAttribute("contenteditable");
  span.removeAttribute("role");

  if (commit && finalText !== fragment.original_text) {
    edits.set(fragmentId, {
      fragment_id: fragmentId,
      page_number: fragment.page_number,
      original_text: fragment.original_text,
      new_text: finalText,
      pdf_bbox: fragment.pdf_bbox,
    });
  } else if (commit) {
    edits.delete(fragmentId);
  }

  const currentEdit = edits.get(fragmentId);
  activeSpan = null;
  activeFragment = null;

  applySpanState(span, currentEdit);
  renderLinePreview(lineSpans);
  updateBadge();
  updateSaveState();
  isFinishingInlineEdit = false;
}


function registerPageSpan(pageNumber, span, fragment) {
  if (!pageSpans.has(pageNumber)) {
    pageSpans.set(pageNumber, []);
  }

  span._fragment = fragment;
  span.dataset.baseLeft = `${parseFloat(span.style.left) || 0}`;
  span.dataset.baseTop = `${parseFloat(span.style.top) || 0}`;
  span.dataset.baseWidth = `${parseFloat(span.style.width) || parseFloat(span.style.minWidth) || 0}`;
  span.dataset.baseHeight = `${parseFloat(span.style.height) || parseFloat(span.style.lineHeight) || parseFloat(span.style.fontSize) || 0}`;
  span.dataset.currentText = fragment.original_text;
  pageSpans.get(pageNumber).push(span);
}


function getLineSpans(clickedSpan, allSpansOnPage) {
  const lineKey = clickedSpan.dataset.lineKey;
  if (lineKey) {
    return allSpansOnPage
      .filter((span) => span.dataset.lineKey === lineKey)
      .sort((left, right) => parseFloat(left.style.left) - parseFloat(right.style.left));
  }

  const clickedTop = parseFloat(clickedSpan.style.top) || 0;
  const tolerance = (parseFloat(clickedSpan.style.fontSize) || 12) * 0.5;

  return allSpansOnPage
    .filter((span) => Math.abs((parseFloat(span.style.top) || 0) - clickedTop) < tolerance)
    .sort((left, right) => parseFloat(left.style.left) - parseFloat(right.style.left));
}


function unionPdfBboxes(fragments) {
  if (!fragments.length) {
    return null;
  }

  return fragments.reduce((acc, fragment) => ({
    x0: Math.min(acc.x0, fragment.pdf_bbox.x0),
    y0: Math.min(acc.y0, fragment.pdf_bbox.y0),
    x1: Math.max(acc.x1, fragment.pdf_bbox.x1),
    y1: Math.max(acc.y1, fragment.pdf_bbox.y1),
  }), { ...fragments[0].pdf_bbox });
}


function buildLineFragmentPayload(span, activeFragmentId = null, activeNewText = null) {
  const fragment = span._fragment;
  const edit = edits.get(fragment.fragment_id);
  const newText = fragment.fragment_id === activeFragmentId
    ? activeNewText
    : (edit ? edit.new_text : fragment.original_text);

  return {
    fragment_id: fragment.fragment_id,
    original_text: fragment.original_text,
    new_text: newText,
    pdf_bbox: fragment.pdf_bbox,
    font_name: fragment.font_name || null,
    font_size: fragment.font_size || null,
    flags: fragment.flags || 0,
    is_edited: newText !== fragment.original_text,
  };
}


function buildExportEdits() {
  finishInlineEditing({ commit: true });
  const exportEdits = [];
  const processedLines = new Set();

  for (const edit of edits.values()) {
    const spans = pageSpans.get(edit.page_number) || [];
    const activeSpanForEdit = spans.find((span) => span.dataset.fragmentId === edit.fragment_id);
    if (!activeSpanForEdit) {
      exportEdits.push(edit);
      continue;
    }

    const lineSpans = getLineSpans(activeSpanForEdit, spans);
    if (lineSpans.length <= 1) {
      exportEdits.push(edit);
      continue;
    }

    const lineSignature = lineSpans.map((span) => span.dataset.fragmentId).join("|");
    if (processedLines.has(lineSignature)) {
      continue;
    }

    processedLines.add(lineSignature);
    const lineFragments = lineSpans.map((span) => buildLineFragmentPayload(span));
    const lineBbox = unionPdfBboxes(lineFragments);

    exportEdits.push({
      fragment_id: edit.fragment_id,
      page_number: edit.page_number,
      original_text: edit.original_text,
      new_text: edit.new_text,
      pdf_bbox: edit.pdf_bbox,
      line_fragments: lineFragments,
      line_bbox: lineBbox,
    });
  }

  return exportEdits;
}
function applySpanState(span, edit) {
  const originalText = span.dataset.originalText || "";

  if (edit) {
    span.textContent = edit.new_text;
    span.dataset.currentText = edit.new_text;
    span.classList.remove("textFragment--editing");
    span.classList.add("textFragment--edited");
    span.title = `${originalText} → ${edit.new_text}`;
  } else {
    span.textContent = originalText;
    span.dataset.currentText = originalText;
    span.classList.remove("textFragment--editing");
    span.classList.remove("textFragment--edited");
    span.title = "";
  }
}


function updateBadge() {
  const count = edits.size;
  editBadge.textContent = `${count} zmien`;
  editBadge.classList.toggle("hidden", count === 0);
}


function updateSaveState() {
  btnSave.disabled = !currentDocumentId || (edits.size === 0 && !activeSpan);
}


function showWarnings(warnings) {
  if (!warnings || warnings.length === 0) {
    warningPanel.innerHTML = "";
    warningPanel.classList.add("hidden");
    return;
  }

  warningPanel.innerHTML = `
    <h2>Upozornenia pri exporte</h2>
    <ul>${warnings.map((warning) => `<li>${escapeHtml(warning)}</li>`).join("")}</ul>
  `;
  warningPanel.classList.remove("hidden");
}


function setStatus(message, type = "info") {
  statusEl.textContent = message;
  statusEl.className = `status status--${type}`;
}


function escapeHtml(value) {
  const div = document.createElement("div");
  div.textContent = value;
  return div.innerHTML;
}
