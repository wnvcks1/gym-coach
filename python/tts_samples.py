import asyncio, edge_tts
T = "다음은 레그 프레스. 40킬로, 12회 3세트입니다. 호흡. 발판을 밀 때 내쉬고, 무릎을 굽혀 내려올 때 들이쉬세요. 삼, 이, 일, 시작! 하나, 둘, 셋. 좋아요, 잘하고 있어요."
S = [
 ("1-선희-기본", "ko-KR-SunHiNeural", "+0%", "+0Hz"),
 ("2-선희-밝고빠르게", "ko-KR-SunHiNeural", "+8%", "+25Hz"),
 ("3-선희-차분하게", "ko-KR-SunHiNeural", "-8%", "-15Hz"),
 ("4-에바-다국어", "en-US-AvaMultilingualNeural", "+0%", "+0Hz"),
 ("5-엠마-다국어", "en-US-EmmaMultilingualNeural", "+0%", "+0Hz"),
 ("6-비비안-다국어", "fr-FR-VivienneMultilingualNeural", "+0%", "+0Hz"),
]
async def main():
    for n, v, r, p in S:
        await edge_tts.Communicate(T, v, rate=r, pitch=p).save(n + ".mp3")
        print(n)
asyncio.run(main())
