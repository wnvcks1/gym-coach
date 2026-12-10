"""4칸으로 다시 그릴 종목의 Gemini 요청문과 참고 그림(이전 그림 JPG)을 준비함.

    python anim4_prep.py <id> <참고그림.jpg 저장 경로> <요청문.txt 저장 경로>
"""
import sys
from pathlib import Path

from PIL import Image

import anim3_prompt as A

k, jpg, txt = sys.argv[1:4]
A.N4.add(k)
Image.open(Path(__file__).parent.parent / "result" / "gemini_anim3" / f"{k}-tri.png").convert("RGB").save(jpg, quality=88)
Path(txt).write_text("Generate an image. The attached image is the previous version of this drawing: keep the very same drawing style, "
                     "man, equipment and camera angle, but redraw it as FOUR panels and fix the red muscle colouring. " + A.prompt(k), "utf-8")