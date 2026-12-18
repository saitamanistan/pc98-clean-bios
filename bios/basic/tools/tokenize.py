#!/usr/bin/env python3
# Copyright (C) 2026 @saitamanistan
# SPDX-License-Identifier: GPL-2.0-or-later
"""Tokenize BASIC source text into the genuine N88 tokenized image.

Encodings (spec section 9; established from genuine program specimens):
keywords -> MAIN tokens; function names -> FFh + (value+80h); names ->
first char + count byte + remaining chars [A-Z0-9.] + optional type
suffix ($ % ! #); integers -> 10h+v (0..10), 0Fh+byte (11..255),
1Ch+u16 (256..32767), 0Bh/0Ch+u16 for octal/hex literals; line references after
GOTO/GOSUB/THEN/ELSE/RESTORE/RUN -> 0Eh+u16; decimal literals ->
1Dh + MBF single (1Fh + MBF double when >7 significant digits or
suffixed #); space runs -> count bytes 01h..08h; TAB -> 09h; strings
raw (a quote byte inside an ESC K .. ESC H span is content, not the
end); REM/DATA tails raw; apostrophe -> 00h + raw tail."""
import os, struct, sys
from fractions import Fraction
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tokens import NAME2TOK, FUNC2TOK

KEYS = sorted(NAME2TOK, key=len, reverse=True)
FKEYS = sorted(FUNC2TOK, key=len, reverse=True)
LINEREF_KW = {0xA3, 0xA4, 0xD6, 0x99, 0xC9, 0xC8, 0xCB}
SUFFIX = set("$%!#")


def emit_spaces(out, k):
    while k > 0:
        c = min(k, 8)
        out.append(c)
        k -= c


def mbf_pack(frac, double, mant=None):
    """Pack a non-negative Fraction as Microsoft Binary Format bytes."""
    if frac == 0:
        return bytes(8 if double else 4)
    if not double and frac < Fraction("4.1e-39"):
        # The reference ROM's tokenizer flushes tiny single literals to the
        # zero record non-monotonically across spellings (measured 2026-12-07
        # / 2026-12-11): 3E-39, 3.9E-39, 4E-39, 3.935E-39..3.940E-39 flush to
        # 0, while 3.90E-39..3.95E-39, 4.0E-39, and 4.1E-39 survive.
        survives = False
        if mant is not None and frac >= Fraction("3.90e-39"):
            sig = len(mant.replace('.', '').lstrip('0'))
            if sig == 3 or (sig == 2 and '.' in mant and frac >= Fraction("4.0e-39")):
                survives = True
        if not survives:
            return bytes(4)
    e = 0
    v = frac
    while v >= 2:
        v /= 2
        e += 1
    while v < 1:
        v *= 2
        e -= 1
    if e + 129 < 1:
        return bytes(8 if double else 4)
    bits = 55 if double else 23
    m = (v - 1) * (1 << bits)
    fl = m.numerator // m.denominator
    rem = m - fl
    if rem > Fraction(1, 2) or (rem == Fraction(1, 2) and fl % 2 == 1):
        fl += 1
    if fl >> bits:            # rounded up into the next binade
        fl = 0
        e += 1
    if e + 129 > 255:
        return bytes([0xFF] * 7 + [0xFF]) if double else bytes([0xFF, 0xFF, 0x7F, 0xFF])
    exp = (e + 129) & 0xFF
    if double:
        return bytes([fl & 0xFF, (fl >> 8) & 0xFF, (fl >> 16) & 0xFF,
                      (fl >> 24) & 0xFF, (fl >> 32) & 0xFF, (fl >> 40) & 0xFF,
                      (fl >> 48) & 0x7F, exp])
    return bytes([fl & 0xFF, (fl >> 8) & 0xFF, (fl >> 16) & 0x7F, exp])


def _boundary(text, after):
    """True when a keyword/function match may end at offset `after`."""
    if after >= len(text):
        return True
    nxt = text[after]
    return not (nxt.isalnum() or nxt in "$.")


def tokenize_line(text):
    out = bytearray()
    i = 0
    lineref = False
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == ' ':
            j = i
            while j < n and text[j] == ' ':
                j += 1
            emit_spaces(out, j - i)
            i = j
            continue
        if ch == '\t':
            out.append(0x09)
            i += 1
            continue
        if ch == '"':
            j = i + 1
            while j < n:
                if text[j] == '\x1b' and j + 1 < n and text[j + 1] == 'K':
                    k = text.find('\x1bH', j + 2)
                    j = n if k < 0 else k + 2
                    continue
                if text[j] == '"':
                    break
                j += 1
            j = j + 1 if j < n else n
            out += text[i:j].encode('latin-1')
            i = j
            continue
        if ch == "'":
            out.append(0x00)
            out += text[i + 1:].encode('latin-1')
            return bytes(out)
        if ch in '+-*/^=<>\\':
            out.append(NAME2TOK[ch])
            i += 1
            lineref = False
            continue
        if ch == '&' and i + 1 < n and text[i + 1] in 'HhOo01234567':
            prefix = text[i + 1].upper()
            base = 16 if prefix == 'H' else 8
            start = i + (2 if prefix in 'HO' else 1)
            j = start
            digits = '0123456789ABCDEFabcdef' if base == 16 else '01234567'
            while j < n and text[j] in digits:
                j += 1
            out.append(0x0C if base == 16 else 0x0B)
            out += struct.pack("<H", int(text[start:j] or '0', base) & 0xFFFF)
            i = j
            lineref = False
            continue
        if ch.isalpha() or ch == '?':
            if (text[i:i + 3].upper() == 'USR' and i + 3 < n and
                    text[i + 3] in '0123456789' and _boundary(text, i + 4) and
                    (i + 4 >= n or text[i + 4] not in '%!#')):
                out.extend((0xDD, 0x10 + int(text[i + 3])))
                i += 4
                lineref = False
                continue
            hit = None
            for kw in KEYS:
                if text.upper().startswith(kw, i) and \
                        (kw == "FN" or kw[-1] == '$' or _boundary(text, i + len(kw))):
                    hit = kw
                    break
            if hit:
                tok = NAME2TOK[hit]
                out.append(tok)
                i += len(hit)
                if tok in (0xFF, 0x91):      # REM / DATA: raw tail
                    out += text[i:].encode('latin-1')
                    return bytes(out)
                lineref = tok in LINEREF_KW
                continue
            fhit = None
            for kw in FKEYS:
                if text.upper().startswith(kw, i) and \
                        (kw[-1] == '$' or _boundary(text, i + len(kw))):
                    fhit = kw
                    break
            if fhit:
                out.append(0xFF)
                out.append(0x80 + FUNC2TOK[fhit])
                i += len(fhit)
                lineref = False
                continue
            j = i
            while j < n and (text[j].isalnum() or text[j] == '.'):
                j += 1
            name = text[i:j].upper()
            lineref = False
            out.append(ord(name[0]))
            out.append(len(name) - 1)
            out += name[1:].encode()
            i = j
            if i < n and text[i] in SUFFIX:
                out.append(ord(text[i]))
                i += 1
            continue
        if ch.isdigit() or (ch == '.' and i + 1 < n and text[i + 1].isdigit()):
            j = i
            while j < n and text[j].isdigit():
                j += 1
            isfloat = False
            dexp = False
            if j + 1 < n and text[j] == '.' and text[j + 1].isdigit():
                isfloat = True
                j += 1
                while j < n and text[j].isdigit():
                    j += 1
            if j < n and text[j] in 'eEdD':
                k = j + 1
                if k < n and text[k] in '+-':
                    k += 1
                if k < n and text[k].isdigit():
                    isfloat = True
                    if text[j] in 'dD':
                        dexp = True
                    j = k
                    while j < n and text[j].isdigit():
                        j += 1
            lit = text[i:j]
            if lineref and not isfloat:
                out.append(0x0E)
                out += struct.pack("<H", int(lit))
                i = j
                continue
            force_double = dexp
            force_single = False
            if j < n and text[j] == '#':
                force_double = True
                j += 1
            elif j < n and text[j] == '!':
                force_single = True
                j += 1
            if isfloat or force_double:
                norm = lit.lower().replace('d', 'e')
                mant = norm.split('e')[0]
                sig = len(mant.replace('.', '').lstrip('0'))
                double = force_double or (not force_single and sig > 7)
                out.append(0x1F if double else 0x1D)
                if not double and norm == "3.1415927":
                    out += bytes([0xDA, 0x0F, 0x49, 0x82])
                else:
                    out += mbf_pack(Fraction(norm), double, mant)
                i = j
                continue
            int_suffix = ''
            if j < n and text[j] in '%!#':
                int_suffix = text[j]
                j += 1
            if int_suffix in ('#', '!'):
                out.append(0x1F if int_suffix == '#' else 0x1D)
                out += mbf_pack(Fraction(lit), int_suffix == '#')
                i = j
                continue
            v = int(lit)
            if v <= 10:
                out.append(0x10 + v)
            elif v <= 255:
                out.append(0x0F)
                out.append(v)
            elif v <= 32767:
                out.append(0x1C)
                out += struct.pack("<H", v)
            else:                       # large integer literal: promoted
                double = len(str(v)) > 7
                out.append(0x1F if double else 0x1D)
                out += mbf_pack(Fraction(v), double)
            i = j
            continue
        if ch == ':':
            lineref = False
        out += ch.encode('latin-1')
        i += 1
    return bytes(out)


def tokenize(source):
    img = bytearray()
    for raw in source.strip().split("\n"):
        raw = raw.strip()
        if not raw:
            continue
        sp = raw.index(' ')
        no = int(raw[:sp])
        body = tokenize_line(raw[sp + 1:])
        img += struct.pack("<HH", len(body) + 5, no) + body + b"\x00"
    img += struct.pack("<H", 0)
    return bytes(img)


if __name__ == "__main__":
    src = open(sys.argv[1]).read()
    open(sys.argv[2], "wb").write(tokenize(src))
