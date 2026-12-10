"""วาดมาสคอต Hey AI + โลโก้ (ic_launcher) เป็นรูปทรงชุดเดียว → ออกทั้ง Android VectorDrawable และ SVG (ไว้พรีวิว)

ใช้: python3 gen_art.py ../app/src/main/res/drawable /tmp   (แก้รูปทรงที่สคริปต์นี้ แล้วรันใหม่)
"""
import math
import os
import sys

OUT_RES = sys.argv[1] if len(sys.argv) > 1 else "."
OUT_SVG = sys.argv[2] if len(sys.argv) > 2 else "."


def rrect(x, y, w, h, r):
    r = min(r, w / 2, h / 2)
    return (f"M{x + r},{y} H{x + w - r} A{r},{r} 0 0 1 {x + w},{y + r} V{y + h - r} "
            f"A{r},{r} 0 0 1 {x + w - r},{y + h} H{x + r} A{r},{r} 0 0 1 {x},{y + h - r} "
            f"V{y + r} A{r},{r} 0 0 1 {x + r},{y} Z")


def ellipse(cx, cy, rx, ry=None):
    ry = rx if ry is None else ry
    return f"M{cx - rx},{cy} A{rx},{ry} 0 1 0 {cx + rx},{cy} A{rx},{ry} 0 1 0 {cx - rx},{cy} Z"


def arc(cx, cy, r, a0, a1):
    """ส่วนโค้ง (องศา 0 = ขวา, 90 = ล่าง) จาก a0 ไป a1 ตามเข็ม"""
    p = lambda a: (cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a)))
    (x0, y0), (x1, y1) = p(a0), p(a1)
    large = 1 if (a1 - a0) % 360 > 180 else 0
    return f"M{x0:.2f},{y0:.2f} A{r},{r} 0 {large} 1 {x1:.2f},{y1:.2f}"


def lin(x1, y1, x2, y2, *stops):
    return ("lin", x1, y1, x2, y2, stops)


def rad(cx, cy, r, *stops):
    return ("rad", cx, cy, r, stops)


# ---------------------------------------------------------------- รูปทรง
def mascot():
    S = []
    add = lambda d, fill=None, stroke=None, w=0, cap="round", alpha=1.0: S.append(
        dict(d=d, fill=fill, stroke=stroke, w=w, cap=cap, alpha=alpha))
    # แสงเรืองด้านหลัง
    add(ellipse(100, 108, 98), fill=rad(100, 108, 98, (0, "#553B82F6"), (0.55, "#223B82F6"), (1, "#003B82F6")))
    # ตัว
    add(rrect(58, 150, 84, 56, 28), fill=lin(100, 150, 100, 206, (0, "#FFF4F7FF"), (1, "#FFAFBEEA")))
    add(rrect(58, 150, 84, 56, 28), stroke="#55FFFFFF", w=1.5)
    # ป้าย AI
    add(rrect(80, 166, 40, 26, 10), fill=lin(80, 166, 120, 192, (0, "#FF3B82F6"), (1, "#FF6D4AF0")))
    add("M88,186 L94,171 L100,186 M90.5,180.5 H97.5", stroke="#FFFFFFFF", w=3.2)   # A
    add("M106,171 V186", stroke="#FFFFFFFF", w=3.2)                                 # I
    # แขน
    add(rrect(44, 156, 16, 34, 8), fill=lin(44, 156, 60, 190, (0, "#FFE8EEFF"), (1, "#FF9FB0E0")))
    add(rrect(140, 156, 16, 34, 8), fill=lin(140, 156, 156, 190, (0, "#FFE8EEFF"), (1, "#FF9FB0E0")))
    # คอ
    add(rrect(86, 138, 28, 16, 6), fill="#FF8C9BD0")
    # ก้านหูฟัง
    add(arc(100, 92, 64, 200, 340), stroke=lin(36, 40, 164, 40, (0, "#FF3B82F6"), (1, "#FF8B5CF6")), w=9)
    # หัว
    add(rrect(42, 46, 116, 100, 46), fill=lin(100, 46, 100, 146, (0, "#FFFFFFFF"), (0.6, "#FFE3E9FB"), (1, "#FFB4C3EC")))
    # หน้าจอ (visor)
    add(rrect(56, 66, 88, 62, 30), fill=lin(56, 66, 144, 128, (0, "#FF151C44"), (1, "#FF070B1F")))
    add(rrect(56, 66, 88, 62, 30), stroke="#663B82F6", w=2)
    # ประกายบนจอ
    add("M70,80 Q78,72 92,72", stroke="#33FFFFFF", w=3)
    # ตา ∩ ∩ + ยิ้ม
    add(arc(80, 100, 9, 200, 340), stroke="#FF5BE4FF", w=5.5)
    add(arc(120, 100, 9, 200, 340), stroke="#FF5BE4FF", w=5.5)
    add(arc(100, 106, 11, 35, 145), stroke="#FF5BE4FF", w=4)
    # หูฟัง (ครอบหู)
    for x in (30, 150):
        add(rrect(x, 74, 20, 46, 10), fill=lin(x, 74, x + 20, 120, (0, "#FF60A5FA"), (1, "#FF4338CA")))
        add(rrect(x + 4, 82, 12, 30, 6), fill="#FF1E2A6B")
    return S, (200, 220)


def logo():
    """วงกลมเรืองแสง + คลื่นเสียง (ม่วง-ฟ้า) แบบมุมซ้ายบนของภาพตัวอย่าง"""
    S = []
    add = lambda d, fill=None, stroke=None, w=0, cap="round", alpha=1.0: S.append(
        dict(d=d, fill=fill, stroke=stroke, w=w, cap=cap, alpha=alpha))
    add(ellipse(54, 54, 50), fill=rad(54, 54, 50, (0, "#FF1B2A6E"), (0.75, "#FF0E1640"), (1, "#FF070B1F")))
    add(ellipse(54, 54, 47), stroke=lin(8, 8, 100, 100, (0, "#FF60A5FA"), (1, "#FFC084FC")), w=3)
    # คลื่น: เส้นตั้งสูงต่ำ
    xs = [24, 33, 42, 51, 60, 69, 78, 86]
    hs = [10, 22, 36, 26, 42, 30, 18, 8]
    for x, h in zip(xs, hs):
        add(f"M{x},{54 - h / 2} V{54 + h / 2}", stroke=lin(20, 20, 90, 90, (0, "#FF5BE4FF"), (0.5, "#FF818CF8"), (1, "#FFE879F9")), w=5)
    return S, (108, 108)


# ---------------------------------------------------------------- ส่งออก
def _hex_svg(c):
    a = int(c[1:3], 16) / 255
    return f"#{c[3:]}", a


def to_svg(shapes, size, scale=1):
    w, h = size
    defs, body = [], []
    for i, s in enumerate(shapes):
        attrs = []
        for key in ("fill", "stroke"):
            v = s[key]
            if v is None:
                attrs.append(f'{key}="none"')
            elif isinstance(v, str):
                col, a = _hex_svg(v)
                attrs.append(f'{key}="{col}" {key}-opacity="{a:.3f}"')
            else:
                gid = f"g{i}{key[0]}"
                if v[0] == "lin":
                    _, x1, y1, x2, y2, stops = v
                    g = f'<linearGradient id="{gid}" gradientUnits="userSpaceOnUse" x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}">'
                else:
                    _, cx, cy, r, stops = v
                    g = f'<radialGradient id="{gid}" gradientUnits="userSpaceOnUse" cx="{cx}" cy="{cy}" r="{r}">'
                for off, c in stops:
                    col, a = _hex_svg(c)
                    g += f'<stop offset="{off}" stop-color="{col}" stop-opacity="{a:.3f}"/>'
                g += "</linearGradient>" if v[0] == "lin" else "</radialGradient>"
                defs.append(g)
                attrs.append(f'{key}="url(#{gid})"')
        if s["stroke"]:
            attrs.append(f'stroke-width="{s["w"]}" stroke-linecap="{s["cap"]}" stroke-linejoin="round"')
        body.append(f'<path d="{s["d"]}" {" ".join(attrs)}/>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w * scale}" height="{h * scale}" viewBox="0 0 {w} {h}">'
            f'<defs>{"".join(defs)}</defs>{"".join(body)}</svg>')


def _grad_xml(v, ind):
    if v[0] == "lin":
        _, x1, y1, x2, y2, stops = v
        g = (f'{ind}<gradient android:type="linear" android:startX="{x1}" android:startY="{y1}" '
             f'android:endX="{x2}" android:endY="{y2}">\n')
    else:
        _, cx, cy, r, stops = v
        g = (f'{ind}<gradient android:type="radial" android:centerX="{cx}" android:centerY="{cy}" '
             f'android:gradientRadius="{r}">\n')
    for off, c in stops:
        g += f'{ind}    <item android:offset="{off}" android:color="{c}"/>\n'
    return g + f"{ind}</gradient>\n"


def to_vector(shapes, size, dp):
    w, h = size
    out = ['<?xml version="1.0" encoding="utf-8"?>',
           '<!-- สร้างจาก gen_art.py (มาสคอต/โลโก้ Hey AI) — แก้ที่สคริปต์ แล้วสร้างใหม่ -->',
           '<vector xmlns:android="http://schemas.android.com/apk/res/android"',
           '    xmlns:aapt="http://schemas.android.com/aapt"',
           f'    android:width="{dp[0]}dp" android:height="{dp[1]}dp"',
           f'    android:viewportWidth="{w}" android:viewportHeight="{h}">']
    for s in shapes:
        p = [f'    <path android:pathData="{s["d"]}"']
        inner = ""
        for key, attr in (("fill", "fillColor"), ("stroke", "strokeColor")):
            v = s[key]
            if isinstance(v, str):
                p.append(f'        android:{attr}="{v}"')
            elif v is not None:
                inner += f'        <aapt:attr name="android:{attr}">\n' + _grad_xml(v, "            ") + "        </aapt:attr>\n"
        if s["stroke"]:
            p.append(f'        android:strokeWidth="{s["w"]}" android:strokeLineCap="{s["cap"]}" '
                     f'android:strokeLineJoin="round"')
        if inner:
            out.append("\n".join(p) + ">")
            out.append(inner.rstrip("\n"))
            out.append("    </path>")
        else:
            out.append("\n".join(p) + "/>")
    out.append("</vector>\n")
    return "\n".join(out)


for name, (shapes, size), dp in (("ic_mascot", mascot(), (200, 220)), ("ic_launcher", logo(), (108, 108))):
    with open(os.path.join(OUT_RES, name + ".xml"), "w", encoding="utf-8") as f:
        f.write(to_vector(shapes, size, dp))
    with open(os.path.join(OUT_SVG, name + ".svg"), "w", encoding="utf-8") as f:
        f.write(to_svg(shapes, size, 3))
print("ok")
