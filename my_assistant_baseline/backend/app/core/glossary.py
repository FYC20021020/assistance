from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, Field


class GlossaryTerm(BaseModel):
    term: str
    definition: str
    aliases: list[str] = Field(default_factory=list)


class ProjectGlossary(BaseModel):
    terms: list[GlossaryTerm] = Field(default_factory=list)

    @classmethod
    def from_yaml(cls, config_path: str | Path) -> "ProjectGlossary":
        path = Path(config_path)
        if not path.exists():
            return cls.default()
        try:
            import yaml  # type: ignore
        except Exception:
            return cls.default()
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        items = raw.get("terms", raw)
        if isinstance(items, dict):
            items = [dict(term=k, definition=v) for k, v in items.items()]
        if not isinstance(items, list):
            return cls.default()
        terms: list[GlossaryTerm] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            if "term" not in item or "definition" not in item:
                continue
            terms.append(GlossaryTerm(**item))
        return cls(terms=terms or cls.default().terms)

    @classmethod
    def default(cls) -> "ProjectGlossary":
        return cls(
            terms=[
                GlossaryTerm(
                    term="4B",
                    aliases=["fast_persona", "fast tier"],
                    definition="在本项目里，4B 指前台轻量人格模型层，用于日常对话、低延迟响应与语音前台交互；不是通信编码协议。",
                ),
                GlossaryTerm(
                    term="8B",
                    aliases=["main_assistant", "strong tier"],
                    definition="在本项目里，8B 指主助手增强模型层，用于复杂分析、代码、架构设计与深度整理；不是通信编码协议。",
                ),
                GlossaryTerm(
                    term="Transcript",
                    aliases=["transcript", "对话记录"],
                    definition="本项目中的 transcript 是按 session 保存的会话文字记录层，用于最近上下文回灌、调试与后续记忆治理，不是法庭或采访意义上的逐字稿。",
                ),
                GlossaryTerm(
                    term="Session State",
                    aliases=["session state", "会话状态"],
                    definition="本项目中的 session state 是当前会话运行态对象，负责 turn_count、当前 persona、当前模型层级与 runtime 标记；它不同于长期记忆。",
                ),
                GlossaryTerm(
                    term="Persona Registry",
                    aliases=["persona registry", "角色注册表"],
                    definition="本项目中的 persona registry 是人格配置加载层，负责 persona profile、voice profile 与角色边界；不是通用 RBAC 权限系统。",
                ),
            ]
        )

    def matched_terms(self, text: str | None = None, limit: int = 6) -> list[GlossaryTerm]:
        if not text:
            return []
        lowered = text.lower()
        matched: list[GlossaryTerm] = []
        matched_names: set[str] = set()
        for term in self.terms:
            keywords = [term.term, *term.aliases]
            if any(keyword.lower() in lowered for keyword in keywords):
                matched.append(term)
                matched_names.add(term.term)

        if {"Transcript", "Session State", "Persona Registry"} & matched_names:
            for bootstrap_term in ("4B", "8B"):
                if bootstrap_term in matched_names:
                    continue
                extra = next((item for item in self.terms if item.term == bootstrap_term), None)
                if extra is not None:
                    matched.append(extra)
                    matched_names.add(bootstrap_term)

        return matched[:limit]

    def relevant_terms(self, text: str | None = None, limit: int = 6) -> list[GlossaryTerm]:
        return self.matched_terms(text, limit=limit)

    def render_for_prompt(self, text: str | None = None, limit: int = 6) -> str:
        selected = self.matched_terms(text, limit=limit)
        if not selected:
            return ""
        lines = ["项目术语表（仅在当前输入命中相关术语时注入，优先按以下定义理解）："]
        for item in selected:
            lines.append(f"- {item.term}：{item.definition}")
        return "\n".join(lines)

    def matched_term_names(self, text: str | None = None, limit: int = 6) -> list[str]:
        return [item.term for item in self.matched_terms(text, limit=limit)]
