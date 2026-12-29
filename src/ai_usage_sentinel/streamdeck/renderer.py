"""Pure image rendering; no USB access or provider requests."""
from functools import lru_cache
from PIL import Image, ImageDraw, ImageFont
from .icons import draw_icon

GREEN = "#57D69B"
AMBER = "#FFB000"
RED = "#FF6262"
GRAY = "#B5B5B8"
BG = "#222225"
TRACK = "#414146"
LAVENDER = "#AF87FF"
SCALE = 3
SIZE = 72


class Renderer:
    def __init__(self, font="DejaVuSans.ttf", bold_font="DejaVuSans-Bold.ttf"):
        self.font = str(font)
        self.bold_font = str(bold_font)
        self._font(9, False)
        self._font(20, True)

    @lru_cache(maxsize=128)
    def _font(self, size, bold):
        return ImageFont.truetype(self.bold_font if bold else self.font,
                                  size * SCALE)

    def canvas(self):
        return Image.new("RGB", (SIZE*SCALE, SIZE*SCALE), BG)

    def text(self, draw, y, value, size, color=GRAY, bold=False):
        value = str(value)
        while size >= 6:
            font = self._font(size, bold)
            bounds = draw.textbbox((0, 0), value, font=font)
            if bounds[2] - bounds[0] <= 58*SCALE:
                break
            size -= 1
        else:
            value = "--"
            font = self._font(8, bold)
            bounds = draw.textbbox((0, 0), value, font=font)
        x = 36*SCALE - (bounds[0]+bounds[2])/2
        yy = y*SCALE - (bounds[1]+bounds[3])/2
        draw.text((round(x), round(yy)), value, font=font, fill=color)

    @staticmethod
    def finish(image):
        return image.resize((SIZE, SIZE), Image.Resampling.LANCZOS)

    def tile(self, kind, label, value, footer, color=GRAY, *,
             icon_color=None, footer_color=GRAY, value_size=18,
             value_bold=True, label_y=30):
        image = self.canvas()
        draw = ImageDraw.Draw(image)
        draw_icon(draw, kind, icon_color or color, BG)
        self.text(draw, label_y, label, 9)
        self.text(draw, 46, value, value_size, color, value_bold)
        self.text(draw, 61, footer, 8, footer_color)
        return self.finish(image)

    def usage(self, label, percent, footer, weekly=False):
        kind = "calendar" if weekly else "clock"
        if (type(percent) not in (int, float)
                or not 0 <= percent <= 100):
            return self.tile(kind, label, "--", footer)
        color = RED if percent < 20 else AMBER if percent < 40 else GREEN
        image = self.canvas()
        draw = ImageDraw.Draw(image)
        draw_icon(draw, kind, GRAY, BG)
        self.text(draw, 29, label, 9)
        self.text(draw, 43.5, f"{percent:g}%", 20, color, True)
        draw.rounded_rectangle((11*SCALE,54*SCALE,61*SCALE,57*SCALE),
                               radius=SCALE, fill=TRACK)
        if percent > 0:
            end = 11 + 50*percent/100
            draw.rounded_rectangle((11*SCALE,54*SCALE,round(end*SCALE),57*SCALE),
                                   radius=min(SCALE,max(1,round((end-11)*SCALE/2))),
                                   fill=color)
        self.text(draw, 63, footer, 8)
        return self.finish(image)

    def power(self):
        image = self.canvas()
        draw = ImageDraw.Draw(image)
        draw.arc((22*SCALE,23*SCALE,50*SCALE,51*SCALE),
                 310,230,fill=GRAY,width=8)
        draw.line([(36*SCALE,19*SCALE),(36*SCALE,36*SCALE)],
                  fill=GRAY,width=8)
        return self.finish(image)

    @staticmethod
    def blank():
        return Image.new("RGB", (SIZE, SIZE), "#000000")
