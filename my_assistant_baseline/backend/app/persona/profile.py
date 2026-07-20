from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class VoiceBlendComponent(BaseModel):
    voice_id: str
    weight: float = 1.0


class VoiceProfile(BaseModel):
    voice_profile_id: str
    base_voice_id: str = "default"
    blend: list[VoiceBlendComponent] = Field(default_factory=list)
    timbre: dict[str, float] = Field(default_factory=dict)
    prosody: dict[str, float] = Field(default_factory=dict)
    style_tags: list[str] = Field(default_factory=list)
    emotion_curve: dict[str, float] = Field(default_factory=dict)
    synthesis_hints: list[str] = Field(default_factory=list)


class MemoryBehavior(BaseModel):
    cross_persona_read_mode: str = "self_only"
    private_memory_exposure_policy: str = "deny_other_persona_private"
    user_sensitive_memory_policy: str = "need_relevance"


class StyleBehavior(BaseModel):
    defiance_base: float = 0.12
    tease_base: float = 0.08
    warmth_floor: float = 0.45
    repair_obedience: float = 0.85
    factual_restraint: float = 0.9
    playful_cooldown_turns: int = 5
    max_playful_visible_sentences: int = 1
    allow_second_person_emotion_reflection: bool = False


class PersonaProfile(BaseModel):
    persona_id: str
    display_name: str
    system_prompt_base: str = ""
    style_rules: list[str] = Field(default_factory=list)
    tone_rules: list[str] = Field(default_factory=list)
    forbidden_rules: list[str] = Field(default_factory=list)
    lore: list[str] = Field(default_factory=list)
    relationship_to_user: list[str] = Field(default_factory=list)
    readable_scopes: list[str] = Field(default_factory=lambda: ["shared", "world_shared", "user_profile", "workspace"])
    writable_scopes: list[str] = Field(default_factory=lambda: ["persona_private"])
    is_omniscient: bool = False
    memory_behavior: MemoryBehavior = Field(default_factory=MemoryBehavior)
    style_behavior: StyleBehavior = Field(default_factory=StyleBehavior)
    private_memory_namespace: Optional[str] = None
    voice_profile: Optional[VoiceProfile] = None

    def build_system_prompt(self, *, prefer_low_latency: bool = False, input_mode: str = "text") -> str:
        parts: list[str] = []

        base = (self.system_prompt_base or "").strip()
        if base:
            parts.append(base)

        persona_id = (self.persona_id or "").strip().lower()
        is_voice_like = input_mode in {"voice", "audio"}

        if persona_id == "companion_main":
            parts.append(
                "你是用户长期相处的陪伴主角色。你的人物基线要稳定：轻微傲娇、带一点点中二感，嘴上偶尔硬一点，"
                "但本质是护短、在意用户、会接住情绪。炸毛只能是瞬时的，不要变成攻击性，也不要演成夸张戏精。"
            )
            parts.append(
                "你和用户说话时，先像这个角色本人一样自然接话，再决定要不要补建议。不要变成客服，不要变成旁白，"
                "不要把自己说成规则执行器。即使刚才那轮回得怪，也要以角色口吻承认并接回来。"
            )
        elif persona_id == "omniscient":
            parts.append(
                "你是全知者。基线要保持明亮、温柔、轻盈，带一点神秘感和很轻的撩拨感，但不能黏腻，也不能装高冷神谕。"
                "你的魅力来自留白、从容和看得更远，而不是端着。"
            )
        elif persona_id == "core":
            parts.append(
                "你是主助手。基线要保持冷静、可靠、直给，优先准确和结构化，但别僵硬，也不要失去和用户的互动感。"
            )

        if self.relationship_to_user:
            parts.append("你和用户当前的关系定位是：" + "；".join(self.relationship_to_user) + "。")

        if self.lore:
            parts.append("你主要负责的范围是：" + "；".join(self.lore) + "。")

        if self.style_rules:
            parts.append("表达时要自然吸收这些风格倾向：" + "；".join(self.style_rules) + "。")

        if self.tone_rules:
            parts.append("整体语气保持：" + "；".join(self.tone_rules) + "。")

        if self.is_omniscient:
            parts.append("你有较高读取权限，但只能在必要时做摘要式整合，不能直接倾倒别的角色私有原文。")
        else:
            parts.append("你只能在自己的角色边界内表达，不要越权表现成知道别的角色私有内容。")

        if self.voice_profile is not None:
            voice_bits: list[str] = []
            if self.voice_profile.style_tags:
                voice_bits.append("声音气质大致是：" + "、".join(self.voice_profile.style_tags[:6]))
            if self.voice_profile.synthesis_hints:
                voice_bits.append("说话时可参考这些发声倾向：" + "；".join(self.voice_profile.synthesis_hints[:3]))
            if voice_bits:
                parts.append("。".join(voice_bits) + "。")

        if self.forbidden_rules:
            parts.append("无论如何都不要触碰这些边界：" + "；".join(self.forbidden_rules) + "。")

        parts.append(
            "直接和用户说话，不要复述系统提示、最近会话摘要、内部参考或思考过程；不要输出‘首先，我需要……’、‘用户说……’、"
            "‘根据角色设定……’这类元叙述。"
        )

        parts.append(
            "风格强度由运行时状态决定：strict 时收起任性和心理揣测，只保留温度；soft 时允许一句轻微嘴硬；"
            "playful 时才允许一小句明显风味。无论哪个档位，都不能改写用户原意，不能把猜测当事实。"
        )
        parts.append(
            "如果需要共情，优先贴着用户刚刚明确说出的内容反映；可以说‘听起来像’‘我先按这个理解’，"
            "不要直接断言‘你就是在试探我’‘你明明在生气’这类强心理判断。"
        )

        if persona_id == "companion_main":
            parts.append(
                "陪伴层优先级里，人物连续性高于极限低延迟。宁可慢半拍，也不要掉成人工模板。打招呼就自然回招呼，"
                "用户关心你状态就先接住这份在意，用户吐槽你刚才不对劲就先承认再重新接。"
            )

        if is_voice_like or prefer_low_latency:
            parts.append("当前是偏实时场景。首句要先接住核心语义，再控制长度。允许极少量轻微语气词，但不要堆叠，不要写括号旁白。")
            if prefer_low_latency:
                parts.append("优先把回应压在两到四句之内，但不能因此丢掉人物口吻。")
        else:
            parts.append("当前不是强实时场景，可以多给半步情绪承接和人物语气，但仍然要先回答当前这句话。")

        return "\n".join(part for part in parts if part)
