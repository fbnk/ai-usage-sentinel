"""Original vector-style icons in logical 72-pixel coordinates."""
from PIL import ImageDraw

def draw_icon(draw: ImageDraw.ImageDraw, kind, color, background, scale=3):
    def coords(values):
        return tuple(round(v * scale) for v in values)

    def line(points):
        draw.line([coords(p) for p in points], fill=color,
                  width=4, joint="curve")

    def rect(box):
        draw.rounded_rectangle(coords(box), radius=scale,
                               outline=color, width=4)

    def ellipse(box, fill=None):
        draw.ellipse(coords(box), outline=color, fill=fill, width=4)

    def arc(box, start, end):
        draw.arc(coords(box), start, end, fill=color, width=4)

    if kind == "clock":
        ellipse((29, 8, 43, 22))
        line([(36, 11), (36, 15), (39, 17)])
    elif kind == "calendar":
        rect((29, 9, 43, 22))
        line([(29, 13), (43, 13)])
        line([(33, 7), (33, 11)])
        line([(39, 7), (39, 11)])
    elif kind == "credits":
        ellipse((35, 13, 45, 23), background)
        line([(38.5, 16.5), (40, 15.5), (40, 20.5)])
        ellipse((27, 7, 37, 17), background)
        line([(30.5, 10.5), (32, 9.5), (32, 14.5)])
    elif kind == "reset":
        arc((29, 8, 43, 22), 40, 320)
        line([(43, 7), (43, 13), (37, 13)])
    elif kind == "sun":
        ellipse((32, 11, 40, 19))
        for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0),
                       (.7, .7), (-.7, .7), (.7, -.7), (-.7, -.7)):
            line([(36 + dx*6, 15 + dy*6), (36 + dx*8, 15 + dy*8)])
    elif kind == "page":
        line([(28,12),(36,7),(44,12),(36,17),(28,12)])
        line([(28,16),(36,21),(44,16)])
        line([(28,20),(36,25),(44,20)])
    elif kind == "activity":
        line([(28,15),(32,15),(35,8),(38,22),(41,15),(44,15)])
    else:
        raise ValueError("unknown icon")
