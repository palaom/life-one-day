# -*- coding: utf-8 -*-
"""生成社交分享默认缩略图 og.png（1200×630），供 Open Graph / Twitter Card 抓取。"""
import os
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "deploy", "og.png")

W, H = 1200, 630
GREEN_TOP = (53, 128, 122)
GREEN_BOT = (36, 89, 85)
PAPER = (244, 241, 234)
GOLD = (201, 162, 75)
WHITE = (255, 255, 255)
MUTED = (178, 205, 201)

REG = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
BLACK = "/usr/share/fonts/opentype/noto/NotoSansCJK-Black.ttc"

def font(path, size, idx=2):
    try:
        return ImageFont.truetype(path, size, index=idx)
    except Exception:
        return ImageFont.truetype(path, size)

img = Image.new("RGB", (W, H), PAPER)
dr = ImageDraw.Draw(img)

# 墨绿渐变背景
for y in range(H):
    t = y / H
    r = int(GREEN_TOP[0] + (GREEN_BOT[0] - GREEN_TOP[0]) * t)
    g = int(GREEN_TOP[1] + (GREEN_BOT[1] - GREEN_TOP[1]) * t)
    b = int(GREEN_TOP[2] + (GREEN_BOT[2] - GREEN_TOP[2]) * t)
    dr.line([(0, y), (W, y)], fill=(r, g, b))

# 装饰圆（RGB 图无 alpha，用与背景相近的浅色纯色）
dr.ellipse([880, -120, 1240, 240], fill=(74, 148, 142))
dr.ellipse([-140, 420, 160, 700], fill=(74, 148, 142))
dr.ellipse([960, 360, 1100, 500], fill=GOLD)

def center(text, y, fnt, fill):
    bb = dr.textbbox((0, 0), text, font=fnt)
    w = bb[2] - bb[0]
    dr.text(((W - w) / 2, y), text, font=fnt, fill=fill)

center("一日人生体验", 190, font(BLACK, 96), WHITE)
center("换个躯壳，是否会更好……", 340, font(REG, 40), MUTED)
center("LIFE · ONE · DAY", 450, font(REG, 26), (255, 255, 255, 120))
center("V0.1.0 · 老猫出品", 530, font(REG, 28), GOLD)

os.makedirs(os.path.dirname(OUT), exist_ok=True)
img.save(OUT, "PNG")
print("og.png written:", OUT, f"{W}x{H}")
