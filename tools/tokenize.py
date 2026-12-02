#!/usr/bin/env python3
"""Tokenize BASIC source text into the N88 tokenized image.
Working-model encodings (see spec section 1): keywords -> MAIN tokens;
+ - * / ^ = < > -> operator tokens; digits stay ASCII except line-number
references (0x0E + LE16) after GOTO/GOSUB/THEN/ELSE/RESTORE/RUN;
parens/colon/semicolon/comma stay ASCII; strings and REM/DATA tails raw."""
import os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tokens import NAME2TOK
KEYS = sorted(NAME2TOK, key=len, reverse=True)
LINEREF_KW = {0xA3, 0xA4, 0xD6, 0x99, 0xC9, 0xC8}  # GOTO GOSUB THEN ELSE RESTORE RUN

def tokenize_line(text):
    out = bytearray(); i = 0; lineref = False; n = len(text)
    while i < n:
        ch = text[i]
        if ch == ' ':
            i += 1; continue
        if ch == '"':
            j = text.find('"', i + 1); j = n if j < 0 else j + 1
            out += text[i:j].encode(); i = j; continue
        if ch in '+-*/^=<>':
            out.append(NAME2TOK[ch]); i += 1; continue
        if ch.isalpha() or ch == '?':
            hit = None
            for kw in KEYS:
                if text.upper().startswith(kw, i):
                    after = i + len(kw)
                    nxt = text[after] if after < n else ''
                    if kw[-1] == '$' or not (nxt.isalnum() or nxt == '$'):
                        hit = kw; break
            if hit:
                tok = NAME2TOK[hit]; out.append(tok); i += len(hit)
                if tok in (0xFF, 0x91):      # REM / DATA: raw tail
                    out += text[i:].encode(); return bytes(out)
                if tok in LINEREF_KW: lineref = True
                continue
            j = i
            while j < n and (text[j].isalnum()): j += 1
            out += text[i:j].encode().upper(); i = j; continue
        if ch.isdigit():
            j = i
            while j < n and text[j].isdigit(): j += 1
            num = int(text[i:j])
            if lineref:
                out.append(0x0E); out += struct.pack("<H", num)
            else:
                out += text[i:j].encode()
            i = j; continue
        if ch == ':':
            lineref = False
        out += ch.encode(); i += 1
        # single-char operators were claimed by keyword match above
    return bytes(out)

def tokenize(source):
    img = bytearray()
    for raw in source.strip().split("\n"):
        raw = raw.strip()
        if not raw: continue
        sp = raw.index(' ')
        no = int(raw[:sp]); body = tokenize_line(raw[sp + 1:])
        img += struct.pack("<HH", len(body) + 5, no) + body + b"\x00"
    img += struct.pack("<H", 0)
    return bytes(img)

if __name__ == "__main__":
    src = open(sys.argv[1]).read()
    open(sys.argv[2], "wb").write(tokenize(src))
