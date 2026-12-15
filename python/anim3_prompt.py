"""Gemini 3칸(시작·중간·끝) 동작 그림 프롬프트. 주동근은 연한 빨강으로 칠하게 함.

사용: python anim3_prompt.py <id>   → 프롬프트 한 줄 출력
"""
import json
import sys
from pathlib import Path

P = json.loads((Path(__file__).parent / "anim_prompts.json").read_text("utf-8"))
STYLE = ("Black-and-white ink line illustration in the exact style of a classic fitness-manual exercise diagram "
         "(like the Everkinetic exercise drawings): one athletic, muscular adult man drawn with bold, clean, confident "
         "black contour lines of slightly varying thickness, plus a few simple anatomical lines for the main muscles. "
         "No shading, no gray tones, no hatching, no gradients, no text, no labels, no motion lines. His head is a smooth "
         "blank oval with no face, no hair and no ears. He wears plain shorts only and is barefoot. Pure white seamless "
         "background with no floor line, no shadow and no scenery.")
# 팔 돌리기: 위아래만 보인다는 지적 → 옆에서 본 4칸으로 원을 그림
SPECIAL = {
    "arm_circles": (4, "strict side view (pure profile), he faces the RIGHT edge of the image in every panel, standing tall, feet hip-width, both arms always fully straight and moving together",
                    ["both straight arms pointing straight forward at shoulder height", "both straight arms pointing straight up overhead",
                     "both straight arms pointing backward and up behind him at about 45 degrees above horizontal", "both straight arms hanging straight down beside his thighs"],
                    "In every panel draw the same large thin dashed circle with an arrowhead, centered on his shoulder, showing the circular path of the hands going forward, up, back and down. The dashed circle is identical in all four panels."),
}


# 4칸(시작·1/3·2/3·끝)으로 다시 그린 종목. 칸이 많을수록 이어 붙였을 때 덜 끊겨 보임
N4 = set(json.loads((Path(__file__).parent / "anim4_ids.json").read_text("utf-8")))
# 5칸(시작·1/4·1/2·3/4·끝)으로 다시 그린 종목. 몸통은 고정, 운동하는 관절만 고르게 움직임 (Chan 2026-12-12)
_f5 = Path(__file__).parent / "anim5_ids.json"
N5 = set(json.loads(_f5.read_text("utf-8"))) if _f5.exists() else set()
SAME_RED = ("Paint EXACTLY the same muscles with the same pale red in EVERY panel, with the same size and shape of the red areas; "
            "no panel may be left without red.")


def prompt(k: str) -> str:
    """종목 id 의 Gemini 프롬프트."""
    eq, view, a, b, red = P[k]
    short = eq.split(" (")[0] if eq else ""
    rule = (f"The {eq} is drawn with EVERY machine part filled SOLID PURE BLACK like a black silhouette, with thin white gaps "
            "only where its parts overlap, so it is clearly separate from the man. The man himself stays white with black "
            "outlines and is never filled black.") if eq else "There is no equipment and no props."
    col = (f"COLOR: the only color in the whole image is a soft pale red wash (light pink-red like #F4A0A0) filling the inside "
           f"of the main working muscles: {red}. Every other part of the man stays pure white inside his black outlines"
           + ("; the equipment stays solid black." if eq else "."))
    if k in SPECIAL and k not in N5:
        n, view, poses, extra = SPECIAL[k]
        names = ["FIRST (left)", "SECOND", "THIRD", "FOURTH (right)"]
        body = " ".join(f"{names[i]} panel: {p}." for i, p in enumerate(poses))
        return (f"{STYLE} {rule} {col} Camera: {view}, eye level, the whole man fully visible in every panel. LAYOUT: one wide "
                f"landscape image with FOUR panels side by side in one row, exactly the same width, separated by wide empty white "
                f"gaps, no borders, no labels, no numbers. The very same man at the very same size and position in every panel; "
                f"only his arms change. {body} {extra}")
    thing = f"the {short}" if eq else "his whole body"
    if k in N5:
        return (f"{STYLE} {rule} {col} {SAME_RED} Camera: {view}, eye level, the whole man and {thing} fully visible in every panel. LAYOUT: "
                "one very wide panoramic landscape image with FIVE panels side by side in one row, exactly the same width, separated by "
                "wide empty white gaps, no borders, no frames, no boxes, no labels, no numbers. "
                "Nothing may cross into a neighbouring panel: draw him small enough that his hands, feet and any equipment stay inside "
                "his own panel in every position. All five panels show the very same man"
                + (f" with the very same {short}" if eq else "") +
                ", drawn from the very same camera angle, at the very same size and the very same position inside each panel. "
                "KEEP THE BODY STEADY: he holds the correct exercise posture the whole time; his head, chest, torso and hips stay locked "
                "in exactly the same place and angle in all five panels unless this exercise itself is the movement of the torso, and "
                "even then only that intended movement happens, with no extra lean, wobble, twist or shift. Every body part and machine "
                "part that does not take part in the movement stays pixel-identical in all five panels; only the working joints (and the "
                "equipment part he directly moves) change. "
                f"PANEL 1 (far left) = start position: {a}. PANEL 5 (far right) = end position: {b}. PANEL 2 = one quarter of the way "
                "from panel 1 to panel 5, PANEL 3 = exactly halfway, PANEL 4 = three quarters of the way; every moving joint is evenly "
                "spaced along its path so the five panels play as one smooth animation. He faces the same direction in all five panels; "
                "never mirror or rotate him.")
    if k in N4:
        return (f"{STYLE} {rule} {col} {SAME_RED} Camera: {view}, eye level, the whole man and {thing} fully visible in every panel. LAYOUT: "
                "one wide landscape image with FOUR panels side by side in one row, exactly the same width, separated by wide "
                "empty white gaps, no borders, no labels, no numbers. "
                "Nothing may cross into a neighbouring panel: draw him small enough that his hands, feet and any equipment stay inside his own panel in every position. All four panels show the very same man"
                + (f" with the very same {short}" if eq else "") +
                ", drawn from the very same camera angle, at the very same size and the very same position inside each panel; every "
                "body part that does not take part in the movement stays pixel-identical in all four panels; only the moving "
                "joints (and any equipment part he directly moves) change. "
                f"PANEL 1 (far left) = start position: {a}. PANEL 4 (far right) = end position: {b}. PANEL 2 = one third of the way "
                "from panel 1 to panel 4, PANEL 3 = two thirds of the way, every moving joint evenly spaced along its path so the four "
                "panels play as a smooth animation. He faces the same direction in all four panels; never mirror or rotate him.")
    return (f"{STYLE} {rule} {col} Camera: {view}, eye level, the whole man and {thing} fully visible in every panel. LAYOUT: "
            "one wide landscape image with THREE panels side by side in one row, exactly the same width, separated by wide "
            "empty white gaps, no borders, no labels, no numbers. All three panels show the very same man"
            + (f" with the very same {short}" if eq else "") +
            ", drawn from the very same camera angle, at the very same size and the very same position inside each panel; only "
            "his pose (and any equipment part he directly moves) changes. "
            f"LEFT panel = start position: {a}. RIGHT panel = end position: {b}. MIDDLE panel = exactly halfway between the "
            "left and right poses, every moving joint at the midpoint of its path. He faces the same direction in all three "
            "panels; never mirror or rotate him.")


GRID = {"treadmill": (2, 4), "elliptical": (2, 4), "stair_climber": (2, 4), "stationary_bike": (2, 4),
        # 끊겨 보이던 것: 2줄×3칸 6장으로 중간 자세를 늘림
        "pushup_plus": (2, 3), "glute_kickback": (2, 3), "standing_quad": (2, 3),
        "hip_abduction_machine": (2, 3),}
_f8 = Path(__file__).parent / "anim8_ids.json"  # 8칸(2줄×4칸)으로 다시 그린 종목 (Chan 2026-12-16: 중간 동작 추가)
GRID.update(dict.fromkeys(json.loads(_f8.read_text("utf-8")) if _f8.exists() else [], (2, 4)))
CUT = {"cable_face_pull": 4}  # 5칸 중 앞 4칸만 씀: Gemini 가 5칸째에 손을 머리 위로 올려 자세가 틀림  # 걷기 한 사이클 8칸: 가로 한 줄에 다 넣으면 너무 작아서 2줄×4칸으로 그림
CUT = {k: v for k, v in CUT.items() if GRID.get(k) != (2, 4)}


def panels(k: str) -> int:
    """칸 수."""
    if k in GRID:
        return GRID[k][0] * GRID[k][1]
    if k in CUT:
        return CUT[k]
    return 5 if k in N5 else SPECIAL[k][0] if k in SPECIAL else 4 if k in N4 else 3


if __name__ == "__main__":
    print(prompt(sys.argv[1]))
