"""Make the app icon (icon.ico + icon.png preview) with Pillow."""

import os
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
S = 1024


def rounded_mask(size, radius):
    m = Image.new("L", (size, size), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, size - 1, size - 1), radius=radius, fill=255)
    return m


def main():
    pad = 40
    inner = S - pad * 2
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))

    # Vertical cyan gradient (top light, bottom deep)
    grad = Image.new("RGBA", (inner, inner))
    gd = ImageDraw.Draw(grad)
    top = (125, 211, 252)
    bot = (14, 148, 222)
    for y in range(inner):
        t = y / (inner - 1)
        c = tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3))
        gd.line([(0, y), (inner, y)], fill=c + (255,))
    mask = rounded_mask(inner, 230)
    img.paste(grad, (pad, pad), mask)

    d = ImageDraw.Draw(img)
    # Subtle inner border
    d.rounded_rectangle((pad + 6, pad + 6, S - pad - 6, S - pad - 6), radius=225,
                        outline=(224, 244, 255, 110), width=10)

    # Soft top glass highlight
    hi = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    hd = ImageDraw.Draw(hi)
    hd.ellipse((pad - 140, pad - int(inner * 0.78), S - pad + 140, pad + int(inner * 0.42)),
               fill=(255, 255, 255, 46))
    hi_mask = rounded_mask(S, 230).point(lambda v: v)
    clip = Image.new("L", (S, S), 0)
    clip.paste(hi_mask, (0, 0))
    img = Image.composite(Image.alpha_composite(img, hi), img, Image.new("L", (S, S), 0))
    # Paste only inside the rounded square
    base = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    base.paste(img, (0, 0))
    inside = Image.new("L", (S, S), 0)
    ImageDraw.Draw(inside).rounded_rectangle((pad, pad, S - pad, S - pad), radius=230, fill=255)
    hi_cropped = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    hi_cropped.paste(hi, (0, 0), inside)
    img = Image.alpha_composite(base, hi_cropped)

    # Letter M
    font = None
    for name in ("segoeuib.ttf", "arialbd.ttf"):
        try:
            font = ImageFont.truetype(os.path.join("C:/Windows/Fonts", name), 560)
            break
        except Exception:
            continue
    d = ImageDraw.Draw(img)
    letter = "M"
    if font is not None:
        box = d.textbbox((0, 0), letter, font=font)
        w = box[2] - box[0]
        h = box[3] - box[1]
        x = (S - w) / 2 - box[0]
        y = (S - h) / 2 - box[1] - 10
        # soft shadow under letter
        sh = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        ImageDraw.Draw(sh).text((x, y + 10), letter, font=font, fill=(4, 18, 29, 90))
        img = Image.alpha_composite(img, sh)
        d = ImageDraw.Draw(img)
        d.text((x, y), letter, font=font, fill=(6, 20, 31, 255))

    img.save(os.path.join(HERE, "icon.png"))
    img.save(os.path.join(HERE, "icon.ico"), format="ICO",
             sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("icon.ico 16..256 written")


if __name__ == "__main__":
    main()
