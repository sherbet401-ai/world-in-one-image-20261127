
"""Rasterise DejaVu TrueType faces into a compact bitmap pack for main.py.

Runs at build time only (needs the DejaVu fonts installed). main.py never
parses a font: it blits the bitmaps this writes.
"""
import json, os, struct, sys, zlib

FONTS = {
    "serifb": "/usr/share/fonts/truetype/dejavu/DejaVuSerifCondensed-Bold.ttf",
    "serif":  "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
    "serifi": "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Italic.ttf",
    "sansb":  "/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed-Bold.ttf",
    "sans":   "/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed.ttf",
}
SIZES = [8, 9, 10, 11, 12, 14, 16, 18, 21, 26, 30, 36, 44, 48, 50]
CHARS = [chr(c) for c in range(32, 127)]


class TTF:
    def __init__(self, path):
        self.data = open(path, "rb").read()
        d = self.data
        ntables = struct.unpack(">H", d[4:6])[0]
        self.tables = {}
        for i in range(ntables):
            off = 12 + i * 16
            tag = d[off:off+4].decode("latin-1")
            o, l = struct.unpack(">II", d[off+8:off+16])
            self.tables[tag] = (o, l)
        head = self.tables["head"][0]
        self.units_per_em = struct.unpack(">H", d[head+18:head+20])[0]
        self.index_to_loc = struct.unpack(">h", d[head+50:head+52])[0]
        self.num_glyphs = struct.unpack(">H", d[self.tables["maxp"][0]+4:self.tables["maxp"][0]+6])[0]
        hhea = self.tables["hhea"][0]
        self.num_hmetrics = struct.unpack(">H", d[hhea+34:hhea+36])[0]
        self.ascent = struct.unpack(">h", d[hhea+4:hhea+6])[0]
        self.descent = struct.unpack(">h", d[hhea+6:hhea+8])[0]
        self.cmap = self._cmap()
        self.loca = self._loca()

    def _cmap(self):
        d = self.data
        base = self.tables["cmap"][0]
        n = struct.unpack(">H", d[base+2:base+4])[0]
        best = None
        for i in range(n):
            pid, eid, off = struct.unpack(">HHI", d[base+4+i*8:base+12+i*8])
            fmt = struct.unpack(">H", d[base+off:base+off+2])[0]
            if fmt in (4, 12):
                score = 2 if (pid, eid) in ((3, 10), (0, 4)) else 1
                if fmt == 12:
                    score += 2
                if best is None or score > best[0]:
                    best = (score, fmt, base + off)
        _, fmt, o = best
        m = {}
        if fmt == 4:
            segx2 = struct.unpack(">H", d[o+6:o+8])[0]
            seg = segx2 // 2
            ends = struct.unpack(">%dH" % seg, d[o+14:o+14+segx2])
            starts = struct.unpack(">%dH" % seg, d[o+16+segx2:o+16+segx2*2])
            deltas = struct.unpack(">%dh" % seg, d[o+16+segx2*2:o+16+segx2*3])
            ro_pos = o + 16 + segx2*3
            ranges = struct.unpack(">%dH" % seg, d[ro_pos:ro_pos+segx2])
            for i in range(seg):
                for c in range(starts[i], min(ends[i], 0xFFFF) + 1):
                    if c == 0xFFFF:
                        continue
                    if ranges[i] == 0:
                        g = (c + deltas[i]) & 0xFFFF
                    else:
                        gi = ro_pos + i*2 + ranges[i] + (c - starts[i]) * 2
                        g = struct.unpack(">H", d[gi:gi+2])[0]
                        if g:
                            g = (g + deltas[i]) & 0xFFFF
                    if g:
                        m[c] = g
        else:
            ngroups = struct.unpack(">I", d[o+12:o+16])[0]
            for i in range(ngroups):
                s, e, gs = struct.unpack(">III", d[o+16+i*12:o+28+i*12])
                for c in range(s, min(e, 0xFFFF) + 1):
                    m[c] = gs + (c - s)
        return m

    def _loca(self):
        d = self.data
        o, l = self.tables["loca"]
        n = self.num_glyphs + 1
        if self.index_to_loc == 0:
            return [v * 2 for v in struct.unpack(">%dH" % n, d[o:o+n*2])]
        return list(struct.unpack(">%dI" % n, d[o:o+n*4]))

    def advance(self, gid):
        d = self.data
        o = self.tables["hmtx"][0]
        if gid < self.num_hmetrics:
            return struct.unpack(">H", d[o+gid*4:o+gid*4+2])[0]
        return struct.unpack(">H", d[o+(self.num_hmetrics-1)*4:o+(self.num_hmetrics-1)*4+2])[0]

    def contours(self, gid):
        d = self.data
        start, end = self.loca[gid], self.loca[gid+1]
        if start == end:
            return [], 0, 0
        o = self.tables["glyf"][0] + start
        nc = struct.unpack(">h", d[o:o+2])[0]
        if nc < 0:
            return [], 0, 0
        ends = struct.unpack(">%dH" % nc, d[o+10:o+10+nc*2])
        p = o + 10 + nc*2
        ilen = struct.unpack(">H", d[p:p+2])[0]
        p += 2 + ilen
        npts = (ends[-1] + 1) if nc else 0
        flags = []
        while len(flags) < npts:
            f = d[p]; p += 1
            flags.append(f)
            if f & 8:
                r = d[p]; p += 1
                flags.extend([f] * r)
        flags = flags[:npts]
        xs = []
        v = 0
        for f in flags:
            if f & 2:
                dx = d[p]; p += 1
                v += dx if (f & 16) else -dx
            elif not (f & 16):
                v += struct.unpack(">h", d[p:p+2])[0]; p += 2
            xs.append(v)
        ys = []
        v = 0
        for f in flags:
            if f & 4:
                dy = d[p]; p += 1
                v += dy if (f & 32) else -dy
            elif not (f & 32):
                v += struct.unpack(">h", d[p:p+2])[0]; p += 2
            ys.append(v)
        out = []
        s = 0
        for e in ends:
            out.append([(xs[i], ys[i], bool(flags[i] & 1)) for i in range(s, e+1)])
            s = e + 1
        return out, 1, 1


def flatten(contours, ss):
    """Quadratic contour -> list of polygons in font units (y up), already scaled."""
    polys = []
    for pts in contours:
        if len(pts) < 2:
            continue
        n = len(pts)
        # insert implied on-curve points between consecutive off-curve points
        seq = []
        for i in range(n):
            x, y, on = pts[i]
            nx, ny, non = pts[(i+1) % n]
            seq.append((x, y, on))
            if (not on) and (not non):
                seq.append(((x+nx)/2.0, (y+ny)/2.0, True))
        # rotate so seq starts on-curve
        start = next((i for i, p in enumerate(seq) if p[2]), None)
        if start is None:
            continue
        seq = seq[start:] + seq[:start]
        poly = []
        cur = seq[0]
        poly.append((cur[0], cur[1]))
        i = 1
        m = len(seq)
        while i < m + 1:
            p = seq[i % m]
            if p[2]:
                poly.append((p[0], p[1]))
                i += 1
            else:
                nxt = seq[(i+1) % m]
                x0, y0 = cur[0], cur[1]
                cx, cy = p[0], p[1]
                x1, y1 = nxt[0], nxt[1]
                for k in range(1, 9):
                    t = k / 8.0
                    mt = 1 - t
                    poly.append((mt*mt*x0 + 2*mt*t*cx + t*t*x1,
                                 mt*mt*y0 + 2*mt*t*cy + t*t*y1))
                cur = (x1, y1)
                i += 2
        polys.append(poly)
    return polys


def raster(face, gid, px, ss=5):
    contours, _, _ = face.contours(gid)
    if not contours:
        return None
    scale = px / float(face.units_per_em)
    polys = []
    for poly in contours and flatten(contours, ss) or []:
        polys.append([(x*scale*ss, -y*scale*ss) for x, y in poly])
    if not polys:
        return None
    xs = [p[0] for poly in polys for p in poly]
    ys = [p[1] for poly in polys for p in poly]
    x0, x1 = min(xs), max(xs)
    y0, y1 = min(ys), max(ys)
    W = int(x1 - x0) + 3
    H = int(y1 - y0) + 3
    ox, oy = -x0 + 1, -y0 + 1
    buf = bytearray(W * H)
    edges = []
    for poly in polys:
        pts = [(x + ox, y + oy) for x, y in poly]
        for i in range(len(pts)):
            a = pts[i]; b = pts[(i+1) % len(pts)]
            if a[1] != b[1]:
                edges.append((a, b))
    if not edges:
        return None
    for row in range(H):
        yc = row + 0.5
        cross = []
        for (ax, ay), (bx, by) in edges:
            if (ay <= yc < by) or (by <= yc < ay):
                t = (yc - ay) / (by - ay)
                x = ax + t * (bx - ax)
                cross.append((x, 1 if by > ay else -1))
        if not cross:
            continue
        cross.sort()
        wind = 0
        spans = []
        for i in range(len(cross) - 1):
            wind += cross[i][1]
            if wind != 0:
                spans.append((cross[i][0], cross[i+1][0]))
        base = row * W
        for xa, xb in spans:
            ia = max(0, int(xa - 0.5) + 1)
            ib = min(W - 1, int(xb - 0.5))
            for x in range(ia, ib + 1):
                buf[base + x] = 1
    # downsample ss x ss -> coverage
    W2, H2 = (W + ss - 1) // ss, (H + ss - 1) // ss
    out = bytearray(W2 * H2)
    inv = 255.0 / (ss * ss)
    for j in range(H2):
        for i in range(W2):
            s = 0
            for dy in range(ss):
                r = (j*ss + dy) * W
                if j*ss + dy >= H:
                    continue
                for dx in range(ss):
                    c = i*ss + dx
                    if c < W and buf[r + c]:
                        s += 1
            if s:
                out[j*W2 + i] = int(s * inv + 0.5)
    return out, W2, H2, int(round(x0/ss)), int(round(y0/ss))


def build(outdir):
    pack = {"faces": {}, "meta": {}}
    blob = bytearray()
    index = {}
    for name, path in FONTS.items():
        face = TTF(path)
        scale_ref = face.units_per_em
        for size in SIZES:
            glyphs = {}
            for ch in CHARS:
                gid = face.cmap.get(ord(ch), 0)
                adv = face.advance(gid) / float(scale_ref) * size
                r = raster(face, gid, size, ss=5)
                if not r:
                    glyphs[ch] = [0, 0, 0, 0, round(adv, 2), 0]
                    continue
                bmp, w, h, ox, oy = r
                off = len(blob)
                blob.extend(bmp)
                glyphs[ch] = [off, w, h, round(ox, 2), round(adv, 2), round(oy, 2)]
            key = "%s-%d" % (name, size)
            index[key] = {"ascent": round(face.ascent / float(scale_ref) * size, 2),
                          "descent": round(face.descent / float(scale_ref) * size, 2),
                          "size": size, "glyphs": glyphs}
    payload = zlib.compress(bytes(blob), 9)
    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, "fontpack.bin"), "wb") as f:
        f.write(payload)
    with open(os.path.join(outdir, "fontpack.json"), "w") as f:
        json.dump(index, f, separators=(",", ":"))
    print("blob", len(blob), "zlib", len(payload), "entries", len(index))


if __name__ == "__main__":
    build(sys.argv[1] if len(sys.argv) > 1 else "assets")
