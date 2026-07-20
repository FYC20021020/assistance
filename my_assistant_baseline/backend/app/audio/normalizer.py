from __future__ import annotations

import re
import unicodedata


def normalize_asr_text(text: str | None) -> str:
    """Normalize ASR output into the shared dialogue/text runtime form.

    Keep the transformation intentionally conservative: collapse whitespace,
    strip control characters, and normalize punctuation spacing without trying
    to rewrite the user's intent.
    """
    raw = unicodedata.normalize("NFKC", text or "")
    raw = raw.replace("\u3000", " ")
    raw = re.sub(r"[\t\r\n]+", " ", raw)
    raw = re.sub(r"\s+", " ", raw).strip()
    raw = re.sub(r"\s+([，。！？；：,.!?;:])", r"\1", raw)
    raw = re.sub(r"([（(【\[])[\s]+", r"\1", raw)
    raw = re.sub(r"[\s]+([）)】\]])", r"\1", raw)
    return raw
