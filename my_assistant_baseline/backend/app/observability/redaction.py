from __future__ import annotations

import re

from backend.app.schemas.core import (
    LogMode,
    PrivacyAssessment,
    PrivacyLevel,
    SourceType,
    TrustLevel,
)


class SimplePrivacyClassifier:
    EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
    PHONE_RE = re.compile(r"(?<!\d)(?:\+?1[-.\s]?)?(?:\(?\d{3}\)?[-.\s]?)\d{3}[-.\s]?\d{4}(?!\d)")
    API_KEY_RE = re.compile(r"\b(?:sk-[A-Za-z0-9]{16,}|AIza[0-9A-Za-z\-_]{20,}|ghp_[A-Za-z0-9]{20,})\b")
    BEARER_RE = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._\-]+\b")
    PASSWORD_RE = re.compile(r"(?i)\b(password|passwd|api[_\- ]?key|secret|token)\s*[:=]\s*\S+")
    ADDRESS_HINT_RE = re.compile(r"(?i)\b(street|st\.|avenue|ave\.|road|rd\.|apt|apartment|zip)\b")

    STRICT_TOPIC_HINTS = {
        "medical", "diagnosis", "prescription", "hospital",
        "lawsuit", "attorney", "divorce", "abuse", "trauma",
        "sex", "sexual", "suicide", "depression",
        "病历", "诊断", "处方", "医院", "离婚", "官司", "创伤", "性", "抑郁", "自杀"
    }

    def assess(self, text: str, source_type: SourceType = SourceType.USER) -> PrivacyAssessment:
        lowered = text.lower()
        evidence: list[str] = []
        tags: list[str] = []

        if self.API_KEY_RE.search(text) or self.BEARER_RE.search(text) or self.PASSWORD_RE.search(text):
            if self.API_KEY_RE.search(text):
                tags.append("cred.api_key")
            if self.BEARER_RE.search(text):
                tags.append("cred.bearer")
            if self.PASSWORD_RE.search(text):
                tags.append("cred.password_like")
            evidence.append("secret-pattern-detected")
            return PrivacyAssessment(
                level=PrivacyLevel.SECRET_CREDENTIAL,
                confidence=0.99,
                tags=tags,
                evidence=evidence,
                trust_level=self._trust_from_source(source_type),
                recommended_log_mode=LogMode.NONE,
            )

        found_email = bool(self.EMAIL_RE.search(text))
        found_phone = bool(self.PHONE_RE.search(text))
        found_address_hint = bool(self.ADDRESS_HINT_RE.search(text))
        strict_topic_hit = any(token in lowered for token in self.STRICT_TOPIC_HINTS)

        if found_email:
            tags.append("pii.email")
            evidence.append("email-pattern")
        if found_phone:
            tags.append("pii.phone")
            evidence.append("phone-pattern")
        if found_address_hint:
            tags.append("pii.address_hint")
            evidence.append("address-hint")
        if strict_topic_hit:
            tags.append("topic.strict_private")
            evidence.append("strict-topic-hint")

        if strict_topic_hit or found_address_hint:
            return PrivacyAssessment(
                level=PrivacyLevel.STRICT_PRIVATE,
                confidence=0.85,
                tags=tags,
                evidence=evidence,
                trust_level=self._trust_from_source(source_type),
                recommended_log_mode=LogMode.NONE,
            )

        if found_email or found_phone:
            return PrivacyAssessment(
                level=PrivacyLevel.LOCAL_PRIVATE,
                confidence=0.90,
                tags=tags,
                evidence=evidence,
                trust_level=self._trust_from_source(source_type),
                recommended_log_mode=LogMode.REDACTED,
            )

        default_level = PrivacyLevel.SHAREABLE
        if source_type == SourceType.WEB:
            default_level = PrivacyLevel.PUBLIC

        return PrivacyAssessment(
            level=default_level,
            confidence=0.60,
            tags=tags,
            evidence=evidence or ["default-conservative-classification"],
            trust_level=self._trust_from_source(source_type),
            recommended_log_mode=LogMode.REDACTED,
        )

    def redact_text(self, text: str) -> str:
        text = self.EMAIL_RE.sub("[REDACTED_EMAIL]", text)
        text = self.PHONE_RE.sub("[REDACTED_PHONE]", text)
        text = self.API_KEY_RE.sub("[REDACTED_API_KEY]", text)
        text = self.BEARER_RE.sub("Bearer [REDACTED_TOKEN]", text)
        text = self.PASSWORD_RE.sub("[REDACTED_SECRET_KV]", text)
        return text

    def summarize_text(self, text: str, max_chars: int = 180) -> str:
        compact = " ".join(text.split())
        if len(compact) <= max_chars:
            return compact
        return compact[: max_chars - 3] + "..."

    def redact_dict(self, data):
        if isinstance(data, dict):
            return {k: self.redact_dict(v) for k, v in data.items()}
        if isinstance(data, list):
            return [self.redact_dict(x) for x in data]
        if isinstance(data, str):
            return self.redact_text(data)
        return data

    def _trust_from_source(self, source_type: SourceType) -> TrustLevel:
        if source_type in {SourceType.WEB, SourceType.TOOL}:
            return TrustLevel.UNTRUSTED
        if source_type == SourceType.USER:
            return TrustLevel.HIGH
        return TrustLevel.MEDIUM