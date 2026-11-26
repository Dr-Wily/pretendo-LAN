"""Images du Splatfest de Splatoon (HapTexture.bfres, PanelTexture.bfres) fabriquées par Pretendo LAN.

Splatoon exige ces deux fichiers dans la tâche SpotPass optdat2 (voir pretendo-splatoon). Ce module les
fabrique sans aucun contenu de Nintendo :
  - generate(...)  : couleurs unies des deux équipes et textes saisis dans l'interface web ;
  - convert(...)   : images fournies par l'utilisateur (PNG ou JPEG, tailles fixes, voir SPECS).

Format (relevé sur les fichiers que la Wii U accepte, reproduits octet pour octet par write_bfres) :
  BFRES Wii U version 3.5.0.3, alignement 4096, un groupe de textures (FTEX) ;
  textures BC1 sRGB (GX2 0x431), 10 niveaux, tuilage GX2 « 2D tiled thin1 » (mode 4) puis « 1D tiled
  thin1 » (mode 2) pour les niveaux trop petits ; niveaux réduits arrondis à une puissance de 2.
  HapTexture1020 : M_body_1020_TeamA_Alb, M_body_1020_TeamB_Alb, 512x512 (t-shirts des équipes A et B,
                   patron déplié du vêtement) ;
  PanelTexture1020 : Panel_1020, 960x540 (panneau d'annonce : équipe A à gauche, équipe B à droite).
Le tuilage suit addrlib (R6xx/R7xx) : 2 pipes, 4 banques, entrelacement de 256 octets.
"""
import struct

PIPES, BANKS, PIPE_INTERLEAVE = 2, 4, 256
FMT_BC1_SRGB = 0x431
MIPS = 10
FILE_ALIGN = 4096
VERSION = 0x03050003
FESTIVAL_ID = 1020

SPECS = {
    "HapTexture.bfres": ("HapTexture%d" % FESTIVAL_ID,
                         [("M_body_%d_TeamA_Alb" % FESTIVAL_ID, 512, 512), ("M_body_%d_TeamB_Alb" % FESTIVAL_ID, 512, 512)]),
    "PanelTexture.bfres": ("PanelTexture%d" % FESTIVAL_ID, [("Panel_%d" % FESTIVAL_ID, 960, 540)]),
}


class ImageError(Exception):
    pass


# ------------------------------------------------------------------ tuilage GX2 (addrlib)
def _pixel_index_64(x, y):
    # éléments de 64 bits (blocs BC1) : bits x0 y0 x1 x2 y1 y2
    return (x & 1) | ((y & 1) << 1) | (((x >> 1) & 1) << 2) | (((x >> 2) & 1) << 3) | \
        (((y >> 1) & 1) << 4) | (((y >> 2) & 1) << 5)


def _addr_micro(x, y, pitch):
    return 512 * ((x >> 3) + (y >> 3) * (pitch >> 3)) + 8 * _pixel_index_64(x, y)


def _addr_macro(x, y, pitch, pipe_swz=0, bank_swz=0):
    elem = 8 * _pixel_index_64(x, y)
    pipe = ((y >> 3) ^ (x >> 3)) & 1
    bank = (((y // (16 * PIPES)) ^ (x >> 3)) & 1) | (2 * (((y // (8 * PIPES)) ^ (x >> 4)) & 1))
    bank_pipe = ((pipe + PIPES * bank) ^ (pipe_swz + PIPES * bank_swz)) % (PIPES * BANKS)
    pipe, bank = bank_pipe % PIPES, bank_pipe // PIPES
    mt_pitch, mt_height = 8 * BANKS, 8 * PIPES
    mt_bytes = 64 * mt_height * mt_pitch // 8
    mt_off = ((x // mt_pitch) + (pitch // mt_pitch) * (y // mt_height)) * mt_bytes
    total = elem + (mt_off >> 3)
    mask = PIPE_INTERLEAVE - 1
    return (bank << 9) | (pipe << 8) | (total & mask) | ((total & ~mask) << 3)


def _align(v, a):
    return (v + a - 1) // a * a


def _npow2(v):
    p = 1
    while p < v:
        p <<= 1
    return p


def layout(width, height, mips=MIPS):
    """Niveaux : [(mode, largeur réelle, hauteur réelle, pitch en blocs, hauteur alignée en blocs, taille, décalage)]
    décalage : depuis le début des données (niveau 0) ou des mips (niveaux suivants)."""
    out, mode, cur = [], 4, 0
    for lv in range(mips):
        w, h = max(1, width >> lv), max(1, height >> lv)
        pw, ph = (w, h) if lv == 0 else (_npow2(w), _npow2(h))
        bw, bh = (pw + 3) // 4, (ph + 3) // 4
        if mode == 4 and (bw < 8 * BANKS or bh < 8 * PIPES):
            mode = 2
        if mode == 4:
            pitch, ha = _align(bw, 8 * BANKS), _align(bh, 8 * PIPES)
        else:
            pitch, ha = _align(bw, 8), _align(bh, 8)
        size = pitch * ha * 8
        if lv == 0:
            off = 0
        else:
            cur = _align(cur, FILE_ALIGN if mode == 4 else 256)
            off = cur
            cur += size
        out.append((mode, w, h, pitch, ha, size, off))
    return out


def surface_info(width, height):
    lv = layout(width, height)
    image_size = lv[0][5]
    mip_size = lv[-1][6] + lv[-1][5]
    first_1d = next((i for i, v in enumerate(lv) if v[0] == 2), MIPS)
    mip_offsets = [image_size] + [v[6] for v in lv[2:]]
    return {"levels": lv, "image_size": image_size, "mip_size": mip_size, "pitch": lv[0][3],
            "swizzle": first_1d << 16, "mip_offsets": (mip_offsets + [0] * 13)[:13]}


def tile_levels(levels_blocks, width, height):
    """levels_blocks[i] : {(bx, by): bloc de 8 octets} -> (données niveau 0, données des mips)."""
    info = surface_info(width, height)
    image = bytearray(info["image_size"])
    mips = bytearray(info["mip_size"])
    for i, (mode, w, h, pitch, ha, size, off) in enumerate(info["levels"]):
        buf, base = (image, 0) if i == 0 else (mips, off)
        bw, bh = (w + 3) // 4, (h + 3) // 4
        blocks = levels_blocks[i]
        for by in range(bh):
            for bx in range(bw):
                a = base + (_addr_macro(bx, by, pitch) if mode == 4 else _addr_micro(bx, by, pitch))
                buf[a:a + 8] = blocks[by * bw + bx]
    return bytes(image), bytes(mips)


def untile_level(data, mips_data, width, height, level):
    info = surface_info(width, height)
    mode, w, h, pitch, ha, size, off = info["levels"][level]
    buf, base = (data, 0) if level == 0 else (mips_data, off)
    bw, bh = (w + 3) // 4, (h + 3) // 4
    out = []
    for by in range(bh):
        for bx in range(bw):
            a = base + (_addr_macro(bx, by, pitch) if mode == 4 else _addr_micro(bx, by, pitch))
            out.append(buf[a:a + 8])
    return out


# ------------------------------------------------------------------ BC1
def _to565(r, g, b):
    return ((r * 31 + 127) // 255) << 11 | ((g * 63 + 127) // 255) << 5 | ((b * 31 + 127) // 255)


def _from565(c):
    return ((c >> 11) * 255 + 15) // 31, (((c >> 5) & 63) * 255 + 31) // 63, ((c & 31) * 255 + 15) // 31


def bc1_encode_block(px):
    """px : 16 triplets (r, g, b), ligne par ligne."""
    first = px[0]
    if all(p == first for p in px):
        c = _to565(*first)
        return struct.pack("<HHI", c, c, 0)
    rs, gs, bs = zip(*px)
    axis = (max(rs) - min(rs), max(gs) - min(gs), max(bs) - min(bs))
    proj = [p[0] * axis[0] + p[1] * axis[1] + p[2] * axis[2] for p in px]
    lo, hi = px[proj.index(min(proj))], px[proj.index(max(proj))]
    c0, c1 = _to565(*hi), _to565(*lo)
    if c0 == c1:
        return struct.pack("<HHI", c0, c1, 0)
    if c0 < c1:
        c0, c1 = c1, c0
    a, b = _from565(c0), _from565(c1)
    pal = [a, b, tuple((2 * p + q) // 3 for p, q in zip(a, b)), tuple((p + 2 * q) // 3 for p, q in zip(a, b))]
    idx = 0
    for i, p in enumerate(px):
        best = min(range(4), key=lambda k: (p[0] - pal[k][0]) ** 2 + (p[1] - pal[k][1]) ** 2 + (p[2] - pal[k][2]) ** 2)
        idx |= best << (2 * i)
    return struct.pack("<HHI", c0, c1, idx)


def bc1_decode_block(blk):
    c0, c1, idx = struct.unpack("<HHI", blk)
    a, b = _from565(c0), _from565(c1)
    if c0 > c1:
        pal = [a, b, tuple((2 * p + q) // 3 for p, q in zip(a, b)), tuple((p + 2 * q) // 3 for p, q in zip(a, b))]
    else:
        pal = [a, b, tuple((p + q) // 2 for p, q in zip(a, b)), (0, 0, 0)]
    return [pal[(idx >> (2 * i)) & 3] for i in range(16)]


def encode_image(img):
    """Image Pillow RGB -> blocs BC1 (ligne de blocs par ligne de blocs), bords répétés."""
    w, h = img.size
    bw, bh = (w + 3) // 4, (h + 3) // 4
    pix = img.load()
    cache, out = {}, []
    for by in range(bh):
        for bx in range(bw):
            px = tuple(pix[min(bx * 4 + i, w - 1), min(by * 4 + j, h - 1)] for j in range(4) for i in range(4))
            blk = cache.get(px)
            if blk is None:
                blk = cache[px] = bc1_encode_block(px)
            out.append(blk)
    return out


# ------------------------------------------------------------------ conteneur BFRES (Wii U, v3)
def _bit(key, n):
    i = n >> 3
    return (key[i] >> (n & 7)) & 1 if i < len(key) else 0


def _diff_bit(a, b):
    for n in range(max(len(a), len(b)) * 8 - 1, -1, -1):
        if _bit(a, n) != _bit(b, n):
            return n
    raise ImageError("noms identiques dans le groupe")


def patricia(names):
    """Arbre de recherche d'un groupe : [(valeur, gauche, droite)] ; entrée 0 = racine."""
    keys = [b""] + [n.encode() for n in names]
    ref, left, right = [0xFFFFFFFF], [0], [0]

    def descend(key):
        prev, node = 0, left[0]
        while node != 0 and (prev == 0 or ref[node] < ref[prev]):
            prev, node = node, (right[node] if _bit(key, ref[node]) else left[node])
        return prev, node

    for i in range(1, len(keys)):
        key = keys[i]
        _, closest = descend(key)
        bit = _diff_bit(key, keys[closest])
        prev, node = 0, left[0]
        while node != 0 and (prev == 0 or ref[node] < ref[prev]) and ref[node] > bit:
            prev, node = node, (right[node] if _bit(key, ref[node]) else left[node])
        ref.append(bit)
        if _bit(key, bit):
            left.append(node), right.append(i)
        else:
            left.append(i), right.append(node)
        if prev == 0:
            left[0] = i
        elif _bit(key, ref[prev]):
            right[prev] = i
        else:
            left[prev] = i
    return list(zip(ref, left, right))


def write_bfres(file_name, textures):
    """textures : [(nom, largeur, hauteur, données niveau 0, données mips)] -> octets du BFRES."""
    n = len(textures)
    group_off = 0x6C
    group_len = 8 + 16 * (n + 1)
    ftex_off = [group_off + group_len + 0xC0 * i for i in range(n)]
    strings = [file_name] + [t[0] for t in textures] + [t[0] + ".ftxb" for t in textures]
    st_off = ftex_off[-1] + 0xC0 if n else group_off + group_len
    str_pos, cur = {}, st_off
    table = bytearray()
    for s in strings:
        table += struct.pack(">I", len(s))
        str_pos[s] = cur + 4
        raw = s.encode() + b"\0"
        raw += b"\0" * (-len(raw) % 4)
        table += raw
        cur += 4 + len(raw)
    data_pos, cur = [], _align(cur, FILE_ALIGN)
    for (_, w, h, img, mip) in textures:
        data_pos.append((cur, cur + len(img)))
        cur = _align(cur + len(img) + len(mip), FILE_ALIGN)
    total = cur
    out = bytearray(total)

    def rel(at, target):
        struct.pack_into(">i", out, at, target - at)

    out[0:4] = b"FRES"
    struct.pack_into(">IHHII", out, 4, VERSION, 0xFEFF, 0x10, total, FILE_ALIGN)
    rel(0x14, str_pos[file_name])
    struct.pack_into(">i", out, 0x18, len(table))
    rel(0x1C, st_off)
    rel(0x24, group_off)                     # groupe 1 : textures (FTEX)
    struct.pack_into(">H", out, 0x52, n)
    struct.pack_into(">Ii", out, group_off, group_len, n)
    for i, (r, lft, rgt) in enumerate(patricia([t[0] for t in textures])):
        e = group_off + 8 + 16 * i
        struct.pack_into(">IHH", out, e, r, lft, rgt)
        if i:
            rel(e + 8, str_pos[textures[i - 1][0]])
            rel(e + 12, ftex_off[i - 1])
    for i, (name, w, h, img, mip) in enumerate(textures):
        info = surface_info(w, h)
        if len(img) != info["image_size"] or len(mip) != info["mip_size"]:
            raise ImageError("%s : taille des données inattendue" % name)
        t = ftex_off[i]
        out[t:t + 4] = b"FTEX"
        struct.pack_into(">16I", out, t + 4, 1, w, h, 1, MIPS, FMT_BC1_SRGB, 0, 1, info["image_size"], 0,
                         info["mip_size"], 0, 4, info["swizzle"], FILE_ALIGN, info["pitch"])
        struct.pack_into(">13I", out, t + 0x44, *info["mip_offsets"])
        struct.pack_into(">4I", out, t + 0x78, 0, MIPS, 0, 1)
        out[t + 0x88:t + 0x8C] = bytes((0, 1, 2, 3))
        out[t + 0xA4] = 1
        rel(t + 0xA8, str_pos[name])
        rel(t + 0xAC, str_pos[name + ".ftxb"])
        rel(t + 0xB0, data_pos[i][0])
        rel(t + 0xB4, data_pos[i][1])
    out[st_off:st_off + len(table)] = table
    for i, (_, w, h, img, mip) in enumerate(textures):
        out[data_pos[i][0]:data_pos[i][0] + len(img)] = img
        out[data_pos[i][1]:data_pos[i][1] + len(mip)] = mip
    return bytes(out)


def read_bfres(data):
    """BFRES de textures -> (nom du fichier, [(nom, largeur, hauteur, données niveau 0, données mips)])."""
    def s32(o):
        return struct.unpack_from(">i", data, o)[0]

    def cstr(o):
        return data[o:data.index(b"\0", o)].decode("ascii", "replace")
    if data[:4] != b"FRES":
        raise ImageError("pas un BFRES")
    g = 0x24 + s32(0x24)
    n = s32(g + 4)
    out = []
    for k in range(1, n + 1):
        e = g + 8 + 16 * k
        t = e + 12 + s32(e + 12)
        w, h = struct.unpack_from(">II", data, t + 8)
        isz, msz = struct.unpack_from(">I", data, t + 0x24)[0], struct.unpack_from(">I", data, t + 0x2C)[0]
        d, m = t + 0xB0 + s32(t + 0xB0), t + 0xB4 + s32(t + 0xB4)
        out.append((cstr(e + 8 + s32(e + 8)), w, h, data[d:d + isz], data[m:m + msz]))
    return cstr(0x14 + s32(0x14)), out


# ------------------------------------------------------------------ fabrication à partir d'images Pillow
def texture_from_image(img, width, height):
    """Image Pillow (déjà à la bonne taille) -> (données niveau 0, données mips)."""
    from PIL import Image
    img = img.convert("RGB")
    if img.size != (width, height):
        raise ImageError("taille %dx%d attendue" % (width, height))
    levels = []
    for lv in range(MIPS):
        w, h = max(1, width >> lv), max(1, height >> lv)
        levels.append(encode_image(img if lv == 0 else img.resize((w, h), Image.LANCZOS)))
    return tile_levels(levels, width, height)


def build(file_key, images):
    """images : {nom de texture: image Pillow} -> octets du BFRES."""
    file_name, texs = SPECS[file_key]
    return write_bfres(file_name, [(n, w, h) + texture_from_image(images[n], w, h) for n, w, h in texs])


# ------------------------------------------------------------------ dessin (couleurs unies et textes)
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
PANEL = ("Panel_%d" % FESTIVAL_ID, 960, 540)
SHIRTS = ("M_body_%d_TeamA_Alb" % FESTIVAL_ID, "M_body_%d_TeamB_Alb" % FESTIVAL_ID)
SHIRT_SIZE = 512
# Zones du t-shirt (patron déplié, relevé approximatif) : devant et dos, en haut à gauche de la texture
SHIRT_TEXT_ZONES = ((20, 60, 230, 240), (235, 60, 410, 240))
USER_FORMATS = ("PNG", "JPEG")
MAX_PIXELS = 4096 * 4096


def missing_requirements():
    """Ce qui manque sur le serveur pour dessiner (les clés BOSS sont contrôlées par pretendo-splatoon)."""
    missing = []
    try:
        import PIL  # noqa: F401
    except ImportError:
        missing.append("paquet python3-pil")
    import os
    if not os.path.exists(FONT):
        missing.append("paquet fonts-dejavu-core")
    return missing


def _font(size):
    from PIL import ImageFont
    return ImageFont.truetype(FONT, size)


def _fit(draw, text, box_w, box_h, start, lines_max=2):
    """Plus grande taille de police (et découpage en 1 ou 2 lignes) qui tient dans la boîte."""
    words = text.split()
    candidates = [[text]]
    if lines_max > 1 and len(words) > 1:
        best = min(range(1, len(words)), key=lambda k: abs(len(" ".join(words[:k])) - len(" ".join(words[k:]))))
        candidates.append([" ".join(words[:best]), " ".join(words[best:])])
    for size in range(start, 9, -2):
        f = _font(size)
        for lines in candidates:
            ws = [draw.textbbox((0, 0), ln, font=f, stroke_width=max(1, size // 16)) for ln in lines]
            w = max(b[2] - b[0] for b in ws)
            h = sum(b[3] - b[1] for b in ws) + (len(lines) - 1) * size // 4
            if w <= box_w and h <= box_h:
                return f, lines, size
    return _font(10), [text], 10


def _text_centered(draw, text, box, start, fill=(255, 255, 255), outline=(0, 0, 0), fitted=None):
    if not text:
        return
    x0, y0, x1, y1 = box
    f, lines, size = fitted or _fit(draw, text, x1 - x0, y1 - y0, start)
    sw = max(1, size // 16)
    boxes = [draw.textbbox((0, 0), ln, font=f, stroke_width=sw) for ln in lines]
    total = sum(b[3] - b[1] for b in boxes) + (len(lines) - 1) * size // 4
    y = y0 + ((y1 - y0) - total) // 2
    for ln, b in zip(lines, boxes):
        w = b[2] - b[0]
        draw.text((x0 + ((x1 - x0) - w) // 2 - b[0], y - b[1]), ln, font=f, fill=fill,
                  stroke_width=sw, stroke_fill=outline)
        y += (b[3] - b[1]) + size // 4


def _text_color(rgb):
    # texte blanc sur fond foncé, noir sur fond clair (luminance relative approchée)
    r, g, b = rgb
    return (0, 0, 0) if 0.299 * r + 0.587 * g + 0.114 * b > 170 else (255, 255, 255)


def render_panel(title, team_a, color_a, team_b, color_b):
    from PIL import Image, ImageDraw
    _, w, h = PANEL
    im = Image.new("RGB", (w, h), color_a)
    d = ImageDraw.Draw(im)
    d.rectangle((w // 2, 0, w, h), fill=color_b)
    top = 0
    if title:
        top = 110
        d.rectangle((0, 0, w, top), fill=(20, 20, 20))
        _text_centered(d, title, (30, 10, w - 30, top - 10), 64, (255, 255, 255), (20, 20, 20))
    for (x0, x1), name, col in (((0, w // 2), team_a, color_a), ((w // 2, w), team_b, color_b)):
        fg = _text_color(col)
        _text_centered(d, name, (x0 + 30, top + 30, x1 - 30, h - 30), 96, fg, (255 - fg[0],) * 3)
    return im


def render_shirt(name, color):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (SHIRT_SIZE, SHIRT_SIZE), color)
    d = ImageDraw.Draw(im)
    fg = _text_color(color)
    if name:
        # même taille devant et dos : celle qui tient dans la zone la plus étroite
        x0, y0, x1, y1 = min(SHIRT_TEXT_ZONES, key=lambda b: b[2] - b[0])
        fitted = _fit(d, name, x1 - x0, y1 - y0, 56)
        for box in SHIRT_TEXT_ZONES:
            _text_centered(d, name, box, 56, fg, (255 - fg[0],) * 3, fitted)
    return im


def load_user_image(path, size, what):
    """Image fournie : PNG ou JPEG, exactement à la taille demandée."""
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    try:
        im = Image.open(path)
        fmt = im.format
        im.load()
    except Exception as e:  # Pillow lève des erreurs variées sur un fichier invalide
        raise ImageError("%s : image illisible (%s)" % (what, e))
    if fmt not in USER_FORMATS:
        raise ImageError("%s : PNG ou JPEG attendu (reçu : %s)" % (what, fmt or "format inconnu"))
    if im.size != size:
        raise ImageError("%s : %dx%d pixels attendus exactement (reçu : %dx%d)" % (what, size[0], size[1], im.size[0], im.size[1]))
    if im.mode in ("RGBA", "LA", "P"):
        bg = Image.new("RGB", im.size, (0, 0, 0))
        im = im.convert("RGBA")
        bg.paste(im, mask=im.split()[3])
        im = bg
    return im.convert("RGB")


def make(title, team_a, color_a, team_b, color_b, panel=None, shirt_a=None, shirt_b=None):
    """-> {"HapTexture.bfres": octets, "PanelTexture.bfres": octets} ; panel/shirt_* : chemins d'images fournies."""
    miss = missing_requirements()
    if miss:
        raise ImageError("fabrication impossible, manque : " + ", ".join(miss))
    pan = load_user_image(panel, (PANEL[1], PANEL[2]), "panneau") if panel else \
        render_panel(title, team_a, color_a, team_b, color_b)
    sa = load_user_image(shirt_a, (SHIRT_SIZE, SHIRT_SIZE), "t-shirt de l'équipe A") if shirt_a else render_shirt(team_a, color_a)
    sb = load_user_image(shirt_b, (SHIRT_SIZE, SHIRT_SIZE), "t-shirt de l'équipe B") if shirt_b else render_shirt(team_b, color_b)
    return {"HapTexture.bfres": build("HapTexture.bfres", {SHIRTS[0]: sa, SHIRTS[1]: sb}),
            "PanelTexture.bfres": build("PanelTexture.bfres", {PANEL[0]: pan})}


def preview(data, level=0):
    """BFRES -> [(nom, image Pillow du niveau demandé)] (aperçu dans l'interface web)."""
    from PIL import Image
    _, texs = read_bfres(data)
    out = []
    for name, w, h, img, mip in texs:
        blocks = untile_level(img, mip, w, h, level)
        lw, lh = max(1, w >> level), max(1, h >> level)
        bw = (lw + 3) // 4
        im = Image.new("RGB", (bw * 4, ((lh + 3) // 4) * 4))
        px = im.load()
        for k, blk in enumerate(blocks):
            bx, by = k % bw, k // bw
            for i, c in enumerate(bc1_decode_block(blk)):
                px[bx * 4 + (i & 3), by * 4 + (i >> 2)] = c
        out.append((name, im.crop((0, 0, lw, lh))))
    return out
