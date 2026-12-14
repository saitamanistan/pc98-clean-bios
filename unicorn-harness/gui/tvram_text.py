"""Best-effort PC-98 text-VRAM to UTF-8 conversion.

The text plane at ``A0000h`` stores one 16-bit word per cell:

* ANK: low byte is the JIS X 0201 code (ASCII or half-width kana),
  high byte is zero.
* Two-byte character: high byte is the JIS cell (ten) and low byte is
  the JIS row minus 20h; the right half of the pair sets bit 7 of the
  high byte and repeats the same bytes.
* Rows 29h-2Bh are the PC-9800 machine-dependent two-byte half-width
  rows.  Their ten-to-Unicode identities follow ``bios/font/build_font.py``
  (9ku alphanumerics, 10ku kana, 11ku keisen/punctuation).

Rows that have no Unicode mapping (gaiji rows 76h/77h, unmapped NEC
extension cells, control codes) become a space.  This is deliberately
lossless where possible and best-effort elsewhere.
"""

KU9_JIS = {2: 0x2149, 3: 0x2274, 7: 0x2147}

KU10_EXTRA_JIS = [
    0x2570, 0x2571, 0x256E, 0x2575, 0x2576, 0x2574, 0x252C,
    0x252E, 0x2530, 0x2532, 0x2534, 0x2536, 0x2538, 0x253A,
    0x253C, 0x253E, 0x2540, 0x2542, 0x2545, 0x2547, 0x2549,
    0x2550, 0x2551, 0x2553, 0x2554, 0x2556, 0x2557, 0x2559,
    0x255A, 0x255C, 0x255D,
]

KU11_PUNCT_JIS = {
    80: 0x212D, 81: 0x212F, 82: 0x2146, 83: 0x2148, 84: 0x214C,
    85: 0x214D, 86: 0x2152, 87: 0x2153, 88: 0x2154, 89: 0x2155,
    90: 0x2158, 91: 0x2159, 92: 0x215A, 93: 0x215B, 94: 0x213E,
}

KU13_JIS = {
    81: 0x2262, 82: 0x2261, 83: 0x2269, 86: 0x2265, 87: 0x225D,
    88: 0x225C, 91: 0x2268, 92: 0x2241, 93: 0x2240,
}

KU13_CIRCLED_KANJI_UNICODE = {
    70: 0x32A4, 71: 0x32A5, 72: 0x32A6, 73: 0x32A7, 74: 0x32A8,
}

KU13_UNIFONT = {
    32: 0x3349, 33: 0x3314, 34: 0x3322, 35: 0x334D,
    36: 0x3318, 37: 0x3327, 38: 0x3303, 39: 0x3336,
    40: 0x3351, 41: 0x3357, 42: 0x330D, 43: 0x3326,
    44: 0x3323, 45: 0x332B, 46: 0x334A, 47: 0x333B,
    48: 0x339C, 49: 0x339D, 50: 0x339E, 51: 0x338E,
    52: 0x338F, 53: 0x33C4, 54: 0x33A1, 63: 0x337B,
    64: 0x301D, 68: 0x2121, 75: 0x3232, 76: 0x3239,
    77: 0x337E, 78: 0x337D, 79: 0x337C, 80: 0x2252,
    84: 0x2211, 85: 0x221A, 89: 0x22BF, 90: 0x2235,
}


def _decode_jis(row, cell):
    if not (0x21 <= row <= 0x7E and 0x21 <= cell <= 0x7E):
        return None
    try:
        return bytes((row + 0x80, cell + 0x80)).decode("euc_jp")
    except UnicodeDecodeError:
        return None


def _decode_ank(code):
    if 0x20 <= code <= 0x7E:
        return chr(code)
    if 0xA1 <= code <= 0xDF:
        try:
            return bytes((code,)).decode("cp932")
        except UnicodeDecodeError:
            return " "
    return " "


def _keisen_cp(ten):
    if ten == 21:
        return 0x2511
    if 4 <= ten <= 20:
        return 0x2500 + (ten - 4)
    if 22 <= ten <= 79:
        return 0x2512 + (ten - 22)
    return None


def _decode_halfwidth_row(row, ten):
    ten -= 0x20
    if not (1 <= ten <= 94):
        return " "
    if row == 0x29:
        jis = KU9_JIS.get(ten)
        if jis is not None:
            return _decode_jis(jis >> 8, jis & 0xFF) or " "
        return _decode_ank(0x20 + ten)
    if row == 0x2A:
        if ten <= 63:
            return _decode_ank(0xA0 + ten)
        jis = KU10_EXTRA_JIS[ten - 64]
        return _decode_jis(jis >> 8, jis & 0xFF) or " "
    if row == 0x2B:
        if ten == 2:
            return "\u301d"
        if ten == 3:
            return "\u301f"
        cp = _keisen_cp(ten)
        if cp is not None:
            return chr(cp)
        jis = KU11_PUNCT_JIS.get(ten)
        if jis is not None:
            return _decode_jis(jis >> 8, jis & 0xFF) or " "
    return " "


def _decode_nec_special(ten):
    if not (1 <= ten <= 94):
        return " "
    if 1 <= ten <= 20:
        return chr(0x2460 + ten - 1)  # circled digits
    if 21 <= ten <= 30:
        return chr(0x2160 + ten - 21)  # roman numerals I-X
    jis = KU13_JIS.get(ten)
    if jis is not None:
        return _decode_jis(jis >> 8, jis & 0xFF) or " "
    cp = KU13_CIRCLED_KANJI_UNICODE.get(ten)
    if cp is not None:
        return chr(cp)
    cp = KU13_UNIFONT.get(ten)
    if cp is not None:
        return chr(cp)
    if ten == 65:
        return "\u201c"
    if ten == 66:
        return "\u201d"
    if ten == 67:
        return "\u2116"  # No.
    if ten == 69:
        return "\u2121"  # TEL
    return " "


def _decode_two_byte(lo, hi):
    row = (lo & 0x7F) + 0x20
    ten = hi & 0x7F
    if 0x29 <= row <= 0x2B:
        return _decode_halfwidth_row(row, ten)
    if row == 0x2C:
        cp = _keisen_cp(ten - 0x20)
        return chr(cp) if cp is not None else " "
    if row == 0x2D:
        return _decode_nec_special(ten - 0x20)
    return _decode_jis(row, ten) or " "


def tvram_to_text(raw, rows=25, cols=80):
    """Decode a text-VRAM dump (``A0000h``, 4000h bytes) to UTF-8 text."""
    lines = []
    for row in range(rows):
        out = []
        col = 0
        while col < cols:
            off = (row * cols + col) * 2
            lo = raw[off]
            hi = raw[off + 1]
            if hi == 0:
                out.append(_decode_ank(lo))
                col += 1
                continue
            right = bool((hi | lo) & 0x80)
            if right:
                out.append(" ")
                col += 1
            else:
                out.append(_decode_two_byte(lo, hi))
                col += 2
        lines.append("".join(out).rstrip())
    while lines and not lines[-1]:
        lines.pop()
    return "\n".join(lines)
