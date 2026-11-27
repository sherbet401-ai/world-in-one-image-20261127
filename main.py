#!/usr/bin/env python3
"""Draw a newspaper front page that sums up the world news of 27 November 2026.

Standard library only. No network, no clock, no randomness: every run writes the
same bytes to /output/entry.png, a 1024x1024 PNG.

Type is a bitmap pack in assets/, rasterised at build time from the DejaVu faces
(free licence); this program only measures and blits it.
"""
import json
import os
import struct
import sys
import zlib

W = H = 1024

PAPER = (243, 237, 226)
INK = (22, 19, 15)
SOFT = (76, 68, 58)
RULE = (48, 43, 36)
ACCENT = (140, 28, 20)
PANEL = (230, 222, 206)

HERE = os.path.dirname(os.path.abspath(__file__))


# ------------------------------------------------------------------ type
class Pack:
    def __init__(self, folder=None):
        folder = folder or os.path.join(HERE, "assets")
        with open(os.path.join(folder, "fontpack.json"), "r", encoding="utf-8") as f:
            self.index = json.load(f)
        with open(os.path.join(folder, "fontpack.bin"), "rb") as f:
            self.blob = zlib.decompress(f.read())


PACK = Pack()


class Font:
    _cache = {}

    def __new__(cls, name, size):
        key = (name, size)
        if key not in cls._cache:
            inst = object.__new__(cls)
            inst.name, inst.size = name, size
            inst.data = PACK.index["%s-%d" % key]
            inst.glyphs = inst.data["glyphs"]
            inst.ascent = inst.data["ascent"]
            inst.descent = inst.data["descent"]
            cls._cache[key] = inst
        return cls._cache[key]

    def width(self, text, tracking=0.0):
        if not text:
            return 0.0
        return sum((self.glyphs.get(c) or self.glyphs["?"])[4] + tracking
                   for c in text) - tracking

    def lh(self, leading=1.0):
        return (self.ascent - self.descent) * leading


def wrap(text, font, max_w, tracking=0.0):
    words, lines, cur = text.split(), [], ""
    for word in words:
        trial = word if not cur else cur + " " + word
        if font.width(trial, tracking) <= max_w:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


# ---------------------------------------------------------------- canvas
class Canvas:
    def __init__(self, w=W, h=H, bg=PAPER):
        self.w, self.h = w, h
        self.buf = bytearray(bg * (w * h))

    def px(self, x, y, color, alpha=255):
        if x < 0 or y < 0 or x >= self.w or y >= self.h:
            return
        i = (y * self.w + x) * 3
        if alpha >= 255:
            self.buf[i:i + 3] = bytes(color)
            return
        a = alpha / 255.0
        inv = 1.0 - a
        self.buf[i] = int(self.buf[i] * inv + color[0] * a + 0.5)
        self.buf[i + 1] = int(self.buf[i + 1] * inv + color[1] * a + 0.5)
        self.buf[i + 2] = int(self.buf[i + 2] * inv + color[2] * a + 0.5)

    def rect(self, x, y, w, h, color, alpha=255):
        for yy in range(int(y), int(y + h)):
            for xx in range(int(x), int(x + w)):
                self.px(xx, yy, color, alpha)

    def hline(self, x, y, w, color=RULE, alpha=255):
        for xx in range(int(x), int(x + w)):
            self.px(xx, int(y), color, alpha)

    def vline(self, x, y, h, color=RULE, alpha=255):
        for yy in range(int(y), int(y + h)):
            self.px(int(x), yy, color, alpha)

    def text(self, x, baseline, s, font, color=INK, tracking=0.0, align="left"):
        if align != "left":
            width = font.width(s, tracking)
            x -= width / 2.0 if align == "center" else width
        pen = float(x)
        base = int(round(baseline))
        for ch in s:
            off, gw, gh, gx, adv, gy = font.glyphs.get(ch) or font.glyphs["?"]
            if gw:
                for j in range(gh):
                    row = off + j * gw
                    py = base + gy + j
                    if py < 0 or py >= self.h:
                        continue
                    px0 = int(round(pen)) + gx
                    for i in range(gw):
                        v = PACK.blob[row + i]
                        if v:
                            self.px(px0 + i, py, color, v)
            pen += adv + tracking

    def lines(self, x, y, texts, font, leading, color=INK, tracking=0.0):
        for s in texts:
            self.text(x, y + font.ascent, s, font, color, tracking)
            y += leading
        return y


def png_write(path, canvas):
    raw = bytearray()
    stride = canvas.w * 3
    for y in range(canvas.h):
        raw.append(0)
        raw.extend(canvas.buf[y * stride:(y + 1) * stride])

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    body = (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", canvas.w, canvas.h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(body)
    os.replace(tmp, path)
    return len(body)


# --------------------------------------------------------------- content
MASTHEAD = "THE WORLD IN ONE IMAGE"
DATELINE = "FRIDAY 27 NOVEMBER 2026"
STRAP = "SIXTEEN STORIES FROM ONE DAY, ACROSS FIVE CONTINENTS"

LEAD_KICKER = "LEAD STORY \u00b7 MIDDLE EAST"
LEAD_HEAD = "IRAN WAR: DRONES KILL TWO ITALIANS IN KUWAIT"
LEAD_DECK = ("Strikes in the Gulf state drew blame on Tehran while Washington said "
             "victory is near. Oil opened at $95.95 a barrel, a fourth day of gains.")
LEAD_BODY = [
    "Drone attacks on targets in Kuwait killed two Italian nationals and wounded "
    "others, officials said, and several governments pointed at Iran.",
    "The United States said the war was nearing its end. Shipping and energy "
    "markets stayed on edge across the Gulf.",
]

ITEMS = [
    ("AMERICAS", "STORM LEAVES A MILLION WITHOUT POWER",
     "Thanksgiving winds and floods hit the East Coast; Macy's parade was postponed."),
    ("EUROPE", "KYIV HIT AS RUSSIA READIES A MASS STRIKE",
     "Overnight ballistic missiles wounded seven in the capital, Ukraine says."),
    ("EUROPE", "MERZ THREATENS VETO OVER \u20ac45BN KYIV LOAN",
     "Germany's chancellor wants all 27 EU states to back the 2027 loan."),
    ("ASIA-PACIFIC", "NVIDIA HALTS AI SERVER SHIPMENTS TO ASIA",
     "Deliveries to Malaysia, Singapore, Thailand and Indonesia paused over US chip rules."),

    ("AFRICA", "13 NIGER GUARDS KILLED NEAR MALI BORDER",
     "Assailants overran a compound at Sanam and wounded 20, the defence ministry said."),
    ("MIDDLE EAST", "GAZA: ONE IN EIGHT CHILDREN STUNTED",
     "A new report finds delayed bone growth across the strip as treatment stays scarce."),
    ("AMERICAS", "TRUMP TO TOUR TSMC'S PHOENIX CHIP PLANT",
     "The president visits one of the largest advanced-chip factories, a supplier to Nvidia."),
    ("ECONOMY", "OIL CLIMBS A FOURTH DAY ON GULF ATTACKS",
     "Brent opened at $95.95 and WTI at $84.90 as strikes on tankers and plants hit supply."),

    ("OCEANIA", "NEW ZEALAND: LUXON LEFT ONE SEAT SHORT",
     "Final results give the National-led bloc 65 of 130 seats; it needs the centrist Opportunity."),
    ("SPORT", "IRELAND FACE WALLABIES IN WORLD CUP DRY RUN",
     "Andy Farrell's side close their November against Australia before next year's tournament."),
    ("SCIENCE", "US CLEARS SPACEX FOR ORBITING DATA CENTRES",
     "Regulators opened the way for up to a million satellites carrying computing payloads."),
    ("POLITICS", "CONGRESS OPENS AN INQUIRY INTO FIFA",
     "House Democrats sought interviews over the failed FIFA Forward Enterprise scheme."),
]

BRIEFS = [
    ("LATIN AMERICA", "Costa Rica bars UN rapporteur Francesca Albanese"),
    ("JUSTICE", "AI fabrications found in 25 courts in England and Wales"),
    ("SPORT", "Cricket Australia widens ball-tampering inquiry to the 2017-18 Ashes"),
]

NUMBERS = [
    ("$95.95", "BRENT CRUDE, OPENING PRICE"),
    ("$84.90", "WTI CRUDE, OPENING PRICE"),
    ("\u20ac45BN", "EU LOAN SOUGHT FOR UKRAINE"),
    ("13", "NIGER GUARDS KILLED AT SANAM"),
    ("65/130", "SEATS FOR LUXON'S BLOC"),
]

FOOT = "REPORTED EVENTS OF FRIDAY 27 NOVEMBER 2026 \u00b7 COMPILED FROM WIRE AND BROADCAST REPORTS"


# ---------------------------------------------------------------- layout
M = 26
LEAD_W = 588
PANEL_X = 636
PANEL_W = W - M - PANEL_X
COL_W = 302
COL_GAP = 20


def masthead(c):
    f = Font("serifb", 50)
    d = Font("sansb", 21)
    s = Font("sans", 10)
    c.hline(M, 22, W - 2 * M)
    c.hline(M, 25, W - 2 * M)
    y = 28
    c.text(W / 2, y + f.ascent, MASTHEAD, f, INK, tracking=4.0, align="center")
    y += f.ascent + 8
    c.hline(M, y, W - 2 * M)
    c.hline(M, y + 3, W - 2 * M)
    y += 9
    c.text(W / 2, y + d.ascent, DATELINE, d, ACCENT, tracking=7.0, align="center")
    y += d.ascent + 7
    c.text(W / 2, y + s.ascent, STRAP, s, SOFT, tracking=2.4, align="center")
    y += s.ascent + 8
    c.hline(M, y, W - 2 * M, RULE, 140)
    return y + 12


def lead_block(c, top, dry=False):
    kick = Font("sansb", 10)
    head = Font("serifb", 48)
    deck = Font("serifi", 14)
    body = Font("serif", 11)

    head_lines = wrap(LEAD_HEAD, head, LEAD_W)
    deck_lines = wrap(LEAD_DECK, deck, LEAD_W)[:3]
    body_lines = [wrap(p, body, LEAD_W)[:3] for p in LEAD_BODY]

    y = top
    if not dry:
        c.rect(M, y, 64, 3, ACCENT)
        c.text(M, y + kick.ascent + 6, LEAD_KICKER, kick, ACCENT, tracking=2.4)
    y += kick.ascent + 15
    hl = head.lh(1.0)
    if not dry:
        c.lines(M, y, head_lines, head, hl, INK)
    y += hl * len(head_lines) + 3
    if not dry:
        c.hline(M, y, LEAD_W, RULE, 120)
    y += 7
    dl = deck.lh(1.08)
    if not dry:
        c.lines(M, y, deck_lines, deck, dl, INK)
    y += dl * len(deck_lines) + 6
    bl = body.lh(1.06)
    for lines in body_lines:
        if not dry:
            c.lines(M, y, lines, body, bl, SOFT)
        y += bl * len(lines) + 5

    # more headlines, under the lead
    y += 2
    if not dry:
        c.hline(M, y, LEAD_W, RULE, 120)
    y += 8
    tag = Font("sansb", 8)
    more = Font("serifb", 10)
    if not dry:
        c.text(M, y + tag.ascent, "MORE HEADLINES", tag, ACCENT, tracking=2.2)
    y += tag.ascent + 6
    for region, text in BRIEFS:
        one = region + ": " + text
        line = wrap(one, more, LEAD_W)[0]
        if not dry:
            c.text(M, y + more.ascent, line, more, INK)
        y += more.lh(1.1) + 3
    return y


def numbers_block(c, top, dry=False):
    kick = Font("sansb", 10)
    big = Font("sansb", 26)
    lab = Font("sans", 9)

    rows = [(v, wrap(l, lab, PANEL_W - 30, 0.5)[:2]) for v, l in NUMBERS]
    pad = 12
    height = pad + kick.ascent + 8
    for _, lines in rows:
        height += 4 + big.ascent - big.descent + 2 + len(lines) * (lab.lh() + 1) + 6 + 1 + 5
    height += pad
    height = max(height, 10)

    if not dry:
        c.rect(PANEL_X, top, PANEL_W, height, PANEL)
        c.hline(PANEL_X, top, PANEL_W, RULE)
        c.hline(PANEL_X, top + height - 1, PANEL_W, RULE)
        x = PANEL_X + 14
        y = top + pad
        c.text(x, y + kick.ascent, "THE DAY IN NUMBERS", kick, ACCENT, tracking=2.2)
        y += kick.ascent + 8
        for value, lines in rows:
            y += 4
            c.text(x, y + big.ascent, value, big, INK)
            y += big.ascent - big.descent + 2
            for line in lines:
                c.text(x, y + lab.ascent, line, lab, SOFT, tracking=0.5)
                y += lab.lh() + 1
            y += 6
            c.hline(PANEL_X, y, PANEL_W, RULE, 80)
            y += 5
    return top + height


def grid_block(c, top, bottom, dry=False):
    rows = 4
    col_h = (bottom - top) / float(rows)
    kick = Font("sansb", 9)
    head = Font("sansb", 18)
    body = Font("sans", 10)
    for idx, (tag, headline, blurb) in enumerate(ITEMS):
        col, row = idx // rows, idx % rows
        x = M + col * (COL_W + COL_GAP)
        y = top + row * col_h
        hl = head.lh(1.0)
        head_lines = wrap(headline, head, COL_W)
        blurb_lines = wrap(blurb, body, COL_W)[:1]
        need = kick.ascent + 7 + hl * len(head_lines) + 4 + body.lh() * len(blurb_lines) + 8
        if need > col_h - 4:
            raise SystemExit("grid item %d needs %.0f of %.0f: %s"
                             % (idx, need, col_h, headline))
        if dry:
            continue
        c.hline(x, y + 2, COL_W, RULE, 110)
        yy = y + 7
        c.text(x, yy + kick.ascent, tag, kick, ACCENT, tracking=2.2)
        yy += kick.ascent + 7
        c.lines(x, yy, head_lines, head, hl, INK)
        yy += hl * len(head_lines) + 4
        c.lines(x, yy, blurb_lines, body, body.lh(), SOFT)
    if not dry:
        for col in range(1, 3):
            x = M + col * (COL_W + COL_GAP) - COL_GAP / 2
            c.vline(x, top + 2, bottom - top - 4, RULE, 70)


def build(path=None, debug=False):
    c = Canvas()
    y = masthead(c)
    lead_bottom = lead_block(c, y, dry=debug)
    panel_bottom = numbers_block(c, y, dry=debug)
    row2 = max(lead_bottom, panel_bottom)
    if debug:
        print("row2 bottom %.0f (lead %.0f, panel %.0f)" % (row2, lead_bottom, panel_bottom))
    grid_top = row2 + 16
    grid_bottom = H - M - 12
    grid_block(c, grid_top, grid_bottom, dry=debug)
    if debug:
        print("grid %.0f..%.0f col_h %.0f" % (grid_top, grid_bottom, (grid_bottom - grid_top) / 4.0))
        return 0
    c.hline(M, H - M + 4, W - 2 * M, RULE, 90)
    foot = Font("sans", 8)
    c.text(W / 2, H - M + 4 + foot.ascent + 3, FOOT, foot, SOFT, tracking=1.2, align="center")
    out = path or os.path.join(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"), "entry.png")
    folder = os.path.dirname(out)
    if folder and not os.path.isdir(folder):
        try:
            os.makedirs(folder, exist_ok=True)
        except OSError:
            if not os.path.isdir(folder):
                raise
    return png_write(out, c)


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--debug"]
    print(build(args[0] if args else None, debug="--debug" in sys.argv))
