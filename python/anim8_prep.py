"""8칸(2줄×4칸)으로 다시 그릴 종목의 Gemini 요청문과 참고 그림(지금 그림 JPG)을 준비함.

중간 자세를 늘려 한 장씩 끊어 보여도 부드럽게 보이게 함 (Chan 2026-12-16: 잔상 없이 중간 동작 추가).

    python anim8_prep.py <id> <참고그림.jpg 저장 경로> <요청문.txt 저장 경로>
"""
import sys
from pathlib import Path

from PIL import Image

import anim3_prompt as A

ARM = ("both straight arms pointing straight forward at shoulder height", "both arms pointing forward and up at 45 degrees",
       "both arms pointing straight up overhead", "both arms pointing up and backward at 45 degrees behind his head",
       "both arms pointing backward and slightly down behind him, about 20 degrees below shoulder height", "both arms pointing down and backward at 45 degrees",
       "both arms hanging straight down beside his thighs", "both arms pointing down and forward at 45 degrees")


def prompt8(k: str) -> str:
    """8칸 요청문."""
    base = A.prompt(k)
    head = base.split(" LAYOUT:")[0] if " LAYOUT:" in base else base
    lay = ("LAYOUT: one landscape image with EIGHT panels arranged in TWO ROWS of FOUR (panels 1-4 on the top row left to right, "
           "panels 5-8 on the bottom row left to right), all panels the same size, separated by wide empty white gaps, no borders, "
           "no frames, no boxes, no labels, no numbers. Nothing may cross into a neighbouring panel: draw him small enough that his "
           "hands, feet and any equipment stay inside his own panel. All eight panels show the very same man at the very same size, "
           "position and camera angle. KEEP THE BODY STEADY: every body part and machine part that does not take part in the movement "
           "stays pixel-identical in all eight panels; only the working joints (and the equipment part he directly moves) change. ")
    if k == "arm_circles":
        head = head.split(" Camera:")[0] + " Camera: " + A.SPECIAL[k][1] + ", eye level, the whole man fully visible in every panel."
        body = " ".join(f"PANEL {i + 1}: {p}." for i, p in enumerate(ARM))
        return (head + " " + lay + body + " The eight panels are eight evenly spaced moments of one full arm circle, so panel 8 flows "
                "straight back into panel 1. Draw the same thin dashed circle with an arrowhead around his shoulder in every panel.")
    a, b = A.P[k][2], A.P[k][3]
    return (head + " " + lay + f"PANEL 1 = start position: {a}. PANEL 8 = end position: {b}. The eight panels are ONE continuous movement read like a book, left to right, top row then bottom row: "
            "PANEL 2 = the movement has only just begun (1/7 of the way). PANEL 3 = 2/7 of the way. PANEL 4 = 3/7 of the way, a bit less than halfway. "
            "PANEL 5 (first panel of the bottom row) = 4/7 of the way, a bit MORE than halfway: it continues on from panel 4 and must NOT go back to "
            "the start position. PANEL 6 = 5/7 of the way. PANEL 7 = 6/7 of the way, almost at the end. PANEL 8 = the end position. "
            "The bottom row must never repeat the top row: every bottom-row panel is further along than every top-row panel. "
            "Every moving joint moves the same small step from one panel to the next. He faces the same direction in all eight panels; never mirror or rotate him.")


if __name__ == "__main__":
    k, jpg, txt = sys.argv[1:4]
    Image.open(Path(__file__).parent.parent / "result" / "gemini_anim3" / f"{k}-tri.png").convert("RGB").save(jpg, quality=88)
    Path(txt).write_text("Generate an image. The attached image is the previous version of this drawing: keep the very same drawing "
                         "style, man, equipment, camera angle and red muscle colouring, but redraw it as EIGHT panels with smaller "
                         "steps between them. " + prompt8(k), "utf-8")