from __future__ import annotations

import argparse
from pathlib import Path

PROMPT_GROUPS = {
    "01_identity.txt": [
        "你好，我来了。",
        "今天我们继续吧。",
        "嗯，我在听。",
        "你可以慢一点说。",
        "我先把这句说清楚。",
        "没事，我们重新来。",
        "你直接说重点也可以。",
        "好，我记住了。",
    ],
    "02_short_dialogue.txt": [
        "哈？这还用问吗。",
        "哼，我当然记得。",
        "行吧，我听你说。",
        "你先别急。",
        "嗯？你刚才那句我听到了。",
        "这次我会好好接住。",
        "你继续，我没走神。",
        "别怕，我在。",
    ],
    "03_question_and_reply.txt": [
        "你现在更想先解决哪一部分？",
        "要我直接给结论，还是先把原因讲清楚？",
        "你是想让我温和一点，还是直接一点？",
        "如果这件事继续拖下去，你最担心什么？",
        "刚才那句让你不舒服的点，具体是哪一块？",
        "你更在意效率，还是更在意人物感？",
    ],
    "04_longer_lines.txt": [
        "我知道你不是只想要一个会回答问题的工具，你要的是一个能长期陪你、还能保持人物感的语音助手。",
        "现在这一步先别急着追求所有事情都一次到位，我们先把语音入口、自动开始结束和唤醒逻辑稳住，再去做声线的定制。",
        "如果后面真的要做长期版，那干音素材一定要在同样的环境、同样的设备下录，不然最后出来的声音会飘。",
        "我可以嘴上别扭一点，但该接住你的时候还是要接住，这种感觉不只靠文本，也要靠声音和停顿一起撑起来。",
    ],
}


def main() -> None:
    parser = argparse.ArgumentParser(description="Initialize a local dry-voice dataset scaffold.")
    parser.add_argument("--persona-id", default="companion_main", help="target persona id")
    parser.add_argument("--output-dir", default="runtime/voice_dataset", help="dataset root")
    args = parser.parse_args()

    root = Path(args.output_dir).expanduser().resolve() / args.persona_id
    prompts_dir = root / "prompts"
    raw_dir = root / "raw"
    processed_dir = root / "processed"
    prompts_dir.mkdir(parents=True, exist_ok=True)
    raw_dir.mkdir(parents=True, exist_ok=True)
    processed_dir.mkdir(parents=True, exist_ok=True)

    for filename, lines in PROMPT_GROUPS.items():
        (prompts_dir / filename).write_text("\n".join(lines) + "\n", encoding="utf-8")

    readme = root / "README.txt"
    readme.write_text(
        """
Dry voice dataset scaffold initialized.

Recommended recording format:
- mono
- 24-bit or 16-bit WAV
- 44.1kHz or 48kHz
- quiet room / no BGM / no reverb
- fixed mouth-to-mic distance

Suggested structure:
- prompts/: recording texts
- raw/: original recordings
- processed/: denoised / trimmed wav files

Do not normalize aggressively before you keep one untouched backup in raw/.
""".strip()
        + "\n",
        encoding="utf-8",
    )

    print(f"Initialized voice dataset scaffold at: {root}")


if __name__ == "__main__":
    main()
