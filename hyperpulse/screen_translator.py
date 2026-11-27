"""Instant Screen Translator that bypasses Xiaomi's xiaoai_recognize_appblacklist."""

from __future__ import annotations

import base64
import io
import os
import re
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass
from typing import List, Optional

import pytesseract
import requests
from PIL import Image

from .adb_client import AdbClient

BOUNDS_RE = re.compile(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]")


@dataclass
class TextBlock:
    """Represents a localized text snippet and its screen bounding box."""

    text: str
    translated: str
    x1: int
    y1: int
    x2: int
    y2: int
    source: str  # "xml" | "ocr"


def parse_ui_xml_blocks(xml_text: str) -> List[TextBlock]:
    """Extract unique visible text/content-desc nodes with exact coordinates from uiautomator XML."""
    root = ET.fromstring(xml_text)
    seen = set()
    blocks: List[TextBlock] = []
    for node in root.iter("node"):
        text = (node.attrib.get("text") or "").strip()
        desc = (node.attrib.get("content-desc") or "").strip()
        val = text or desc
        if not val:
            continue
        bounds = node.attrib.get("bounds", "")
        m = BOUNDS_RE.match(bounds)
        if not m:
            continue
        x1, y1, x2, y2 = map(int, m.groups())
        if x2 <= x1 or y2 <= y1:
            continue
        key = (val, x1, y1, x2, y2)
        if key in seen:
            continue
        seen.add(key)
        blocks.append(TextBlock(text=val, translated="", x1=x1, y1=y1, x2=x2, y2=y2, source="xml"))
    return blocks


def extract_ocr_blocks(png_bytes: bytes, lang: str = "eng+vie") -> List[TextBlock]:
    """Fallback OCR extraction using local Tesseract for non-XML canvases/images."""
    img = Image.open(io.BytesIO(png_bytes))
    data = pytesseract.image_to_data(img, lang=lang, output_type=pytesseract.Output.DICT)
    lines: dict[tuple[int, int, int], List[tuple[str, int, int, int, int]]] = {}
    n = len(data["text"])
    for i in range(n):
        word = (data["text"][i] or "").strip()
        if not word:
            continue
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        x, y, w, h = data["left"][i], data["top"][i], data["width"][i], data["height"][i]
        lines.setdefault(key, []).append((word, x, y, x + w, y + h))

    blocks: List[TextBlock] = []
    for items in lines.values():
        txt = " ".join(w for w, *_ in items)
        x1 = min(i[1] for i in items)
        y1 = min(i[2] for i in items)
        x2 = max(i[3] for i in items)
        y2 = max(i[4] for i in items)
        blocks.append(TextBlock(text=txt, translated="", x1=x1, y1=y1, x2=x2, y2=y2, source="ocr"))
    return blocks


def translate_batch_byok(
    texts: List[str],
    target_lang: str = "Vietnamese",
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
    model: Optional[str] = None,
) -> List[str]:
    """Translate extracted lines via user-supplied OpenAI-compatible or Gemini API."""
    if not texts:
        return []
    key = api_key or os.getenv("HYPERPULSE_LLM_API_KEY") or os.getenv("OPENAI_API_KEY") or os.getenv("GEMINI_API_KEY")
    if not key:
        return texts  # Graceful offline fallback: return source text unchanged

    endpoint = (base_url or os.getenv("HYPERPULSE_LLM_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
    mdl = model or os.getenv("HYPERPULSE_LLM_MODEL") or "gpt-4o-mini"

    numbered = "\n".join(f"[{i}] {t}" for i, t in enumerate(texts))
    prompt = (
        f"Translate each numbered UI label below into natural, concise {target_lang}. "
        "Keep the exact [index] prefix on every line and do not add explanations.\n\n"
        f"{numbered}"
    )

    resp = requests.post(
        f"{endpoint}/chat/completions",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        json={
            "model": mdl,
            "temperature": 0.1,
            "messages": [{"role": "user", "content": prompt}],
        },
        timeout=25,
    )
    resp.raise_for_status()
    content = resp.json()["choices"][0]["message"]["content"]

    translated = list(texts)
    for line in content.splitlines():
        m = re.match(r"^\[(\d+)\]\s*(.+)$", line.strip())
        if m:
            idx = int(m.group(1))
            if 0 <= idx < len(translated):
                translated[idx] = m.group(2).strip()
    return translated


class ScreenTranslator:
    """Captures phone screen & UI hierarchy directly via ADB, bypassing XiaoAI blacklist."""

    def __init__(self, adb: AdbClient) -> None:
        self.adb = adb

    def capture_and_translate(
        self,
        target_lang: str = "Vietnamese",
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
    ) -> dict:
        """Capture current device screen and return base64 PNG + coordinate-mapped translations."""
        fg_pkg = self.adb.get_foreground_package()
        png_bytes = self.adb.exec_out_bytes(["screencap", "-p"], timeout=15)
        img = Image.open(io.BytesIO(png_bytes))
        width, height = img.size

        # Prefer exact UTF-8 UI tree extraction (handles Chinese/VN/EN with zero OCR loss)
        blocks: List[TextBlock] = []
        xml_res = self.adb.shell("uiautomator dump /data/local/tmp/hp_trans.xml >/dev/null 2>&1 && cat /data/local/tmp/hp_trans.xml && rm -f /data/local/tmp/hp_trans.xml")
        if xml_res.ok and "<hierarchy" in xml_res.stdout:
            xml_start = xml_res.stdout.find("<?xml")
            if xml_start == -1:
                xml_start = xml_res.stdout.find("<hierarchy")
            if xml_start != -1:
                blocks = parse_ui_xml_blocks(xml_res.stdout[xml_start:])

        if not blocks:
            blocks = extract_ocr_blocks(png_bytes)

        # Limit batch size for snappy overlay rendering
        blocks = blocks[:60]
        translated_texts = translate_batch_byok(
            [b.text for b in blocks],
            target_lang=target_lang,
            api_key=api_key,
            base_url=base_url,
            model=model,
        )
        for b, tr in zip(blocks, translated_texts):
            b.translated = tr

        return {
            "foreground_package": fg_pkg,
            "width": width,
            "height": height,
            "image_base64": base64.b64encode(png_bytes).decode("ascii"),
            "blocks": [asdict(b) for b in blocks],
            "translation_used_llm": bool(
                api_key or os.getenv("HYPERPULSE_LLM_API_KEY") or os.getenv("OPENAI_API_KEY") or os.getenv("GEMINI_API_KEY")
            ),
        }
