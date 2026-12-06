"""anim_prompts.json(종목별 기구·시점·시작 자세·끝 자세) → Gemini 에 보낼 영어 문장 2개.

1번 문장으로 시작 자세를 그리고, 같은 대화에서 2번 문장으로 '같은 그림에서 자세만 바꿔' 끝 자세를 그림.
사용: python anim_prompt.py <id>  → JSON [msg1, msg2] 출력
"""
import json
import sys
from pathlib import Path

STYLE = (
    "Black-and-white ink line illustration in the exact style of a classic fitness-manual exercise diagram "
    "(like the Everkinetic exercise drawings): one athletic, muscular adult man drawn with bold, clean, confident black "
    "contour lines of slightly varying thickness, plus a few simple anatomical lines for the main muscles. "
    "No shading, no gray tones, no hatching, no gradients, no color, no text, no labels, no arrows, no motion lines. "
    "His head is a smooth blank oval with no face, no hair and no ears. He wears plain shorts only and is barefoot. "
    "Pure white seamless background with no floor line, no shadow and no scenery."
)


def build(eid: str, e: list) -> list[str]:
    """종목 하나의 Gemini 문장 2개를 만듦."""
    eq, view, a, b = e
    short = eq.split(" (")[0] if eq else ""
    if eq:
        thing = f"the {short}"
        eq_rule = (f"The {eq} is filled solid pure black like a black silhouette, with thin white gaps only where its parts "
                   "overlap, so it is clearly separate from the man. The man himself stays white with black outlines and is never filled black.")
    else:
        thing, eq_rule = "his whole body", "There is no equipment and no props."
    m1 = (f"{STYLE} {eq_rule} Camera: {view}, eye level, the whole man and {thing} fully visible, centered, "
          f"with generous white margin on every side, landscape 4:3 image. Pose (start position): {a}.")
    m2 = ("Now redraw the image you just made with exactly ONE change. Keep identical: the same man (same body shape, "
          "proportions, shorts, blank oval head, line thickness and drawing style)"
          + (f", the same {short} in exactly the same place, size, angle and solid black fill" if eq else "")
          + ", the same camera viewpoint, zoom and framing, the same pure white background. "
          f"Change ONLY his pose to the end position: {b}. "
          + ("Only the parts of the equipment that he directly pushes, pulls or moves may move with him; every other part stays exactly where it was. " if eq else "")
          + "Do not move the camera, do not mirror the image, do not add anything.")
    return [m1, m2]


if __name__ == "__main__":
    E = json.loads((Path(__file__).parent / "anim_prompts.json").read_text(encoding="utf-8"))
    print(json.dumps(build(sys.argv[1], E[sys.argv[1]]), ensure_ascii=False))
