from __future__ import annotations

from app.services.prompt_loader import load_prompt


_AVATAR_PROMPT_TEMPLATE = load_prompt(
    "image/avatar_prompt.txt",
    fallback=(
        "Generate a realistic head-and-shoulders portrait photo of an adult East Asian person named {npc_name}, "
        "whose role is {role}. The portrait should feel {tone}, grounded, and believable, matching this vibe: {vibe}. "
        "Appearance and styling cues: {appearance_line}. "
        "Subtly reflect interests like {interest_line} through styling and atmosphere only, without props blocking the face. "
        "The result must look like a real person profile photo for a private social app: natural skin texture, realistic facial details, "
        "clean framing, direct camera or slightly off-camera gaze, soft natural lighting, neutral background or lightly contextual background, "
        "no collage, no split panels, no text, no watermark, no illustration, no CGI, and no exaggerated beauty filters. "
        "Clearly depict only one adult."
    ),
)


def build_npc_avatar_prompt(
    *,
    npc_name: str,
    role: str,
    vibe: str,
    interests: list[str],
    tone: str,
    appearance_hint: str = "",
) -> str:
    interest_line = "、".join(interests[:3]) if interests else "真实生活细节"
    appearance_line = appearance_hint.strip() or "age-appropriate styling, natural grooming, and a believable everyday look"
    return _AVATAR_PROMPT_TEMPLATE.format(
        npc_name=npc_name,
        role=role,
        tone=tone,
        vibe=vibe,
        appearance_line=appearance_line,
        interest_line=interest_line,
    )
