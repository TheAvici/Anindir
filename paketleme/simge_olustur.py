"""Anindir.exe simgesini (anindir.ico) çizer: kırmızı yuvarlak kare üzerinde beyaz indirme oku."""

import sys
from pathlib import Path

from PIL import Image, ImageDraw


def ciz(boyut=256):
    k = 4  # pürüzsüz kenarlar için büyük çizip küçült
    b = boyut * k
    img = Image.new("RGBA", (b, b), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, b - 1, b - 1), radius=int(b * 0.234), fill=(229, 9, 20, 255))
    s = b / 64  # simge.svg 64x64 tuvaline göre
    kalin = int(6 * s)
    d.line((32 * s, 14 * s, 32 * s, 38 * s), fill="white", width=kalin)
    d.line((22 * s, 28 * s, 32 * s, 38 * s, 42 * s, 28 * s), fill="white", width=kalin, joint="curve")
    for x, y in ((32 * s, 14 * s), (22 * s, 28 * s), (42 * s, 28 * s)):
        d.ellipse((x - kalin / 2, y - kalin / 2, x + kalin / 2, y + kalin / 2), fill="white")
    d.rounded_rectangle((17 * s, 44 * s, 47 * s, 50 * s), radius=int(3 * s), fill="white")
    return img.resize((boyut, boyut), Image.LANCZOS)


if __name__ == "__main__":
    hedef = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).with_name("anindir.ico"))
    ciz().save(hedef, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("simge:", hedef)
