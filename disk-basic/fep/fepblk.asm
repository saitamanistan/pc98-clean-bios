; Copyright (C) 2026 @saitamanistan
; SPDX-License-Identifier: GPL-2.0-or-later
;
; Reserved-block image for the DISK-BASIC FEP engine (Issue #307).
; The resident loader places this image at the base of the block
; the cold start reserves below the interpreter top (segment
; published in cell 0060:1430h).  The block layout is a fixed
; contract shared with the ROM editor hook (bios/basic/src/core.c)
; and the engine gate (fep_gate.c):
;
;   +00h  db 'M26F'          ; signature
;   +04h  slot: key entry    ; far jmp to the core key slot
;   +09h  slot: init entry   ; far jmp to the core init slot
;   +0Eh  dw offset blk_index
;   +10h  dw offset blk_cache
;   +12h  dw 704             ; dictionary block cache size
;   +14h  dw offset blk_xchg
;   +16h  dw offset blk_scratch_a
;   +18h  dw offset blk_scratch_b
;   +1Ah  dw offset romaji table        (fep_tables.obj, linker-resolved)
;   +1Ch  dw offset romaji table length word
;   +1Eh  dw offset blk_cand (candidate rows)
;   +20h  dw offset grammar auxiliaries table (fep_tables.obj)
;   +22h  dw offset grammar auxiliaries length word
;   +24h  dw offset grammar kana-words table
;   +26h  dw offset grammar kana-words length word
;
; The table data (fep_tables.obj) sits between this header and
; the BSS areas; every area's offset is published above, so no
; consumer hard-codes a BSS offset.
;   blk_xchg: the ROM/gate exchange area:
;           +00h dw commit_len   ; committed bytes pending for the editor
;           +02h db mode_on      ; nonzero while Japanese mode is on
;           +03h db pass_key     ; re-feed the offered key after the bytes
;           +04h db commit bytes (224 bytes, KI/KO-bracketed JIS)
;   blk_index:   1024 bytes  ; resident first-byte index of the .fepd
;   blk_cache:   704 bytes   ; one dictionary block cache (the build
;                          ; uses 24-entry blocks; the largest block
;                          ; of the current dictionary is 608 bytes)
;   blk_scratch_a: 600 bytes ; engine candidate scratch (union)
;   blk_scratch_b: 600 bytes ; engine okurigana scratch
;                          ; (only used in the FEP_SCRATCH_FAR build)
;   blk_cand:    384 bytes ; candidate rows (12 x 16 units), the
;                          ; engine's f->candidates in this build
;
; Everything from blk_xchg on is BSS: the loader zero-fills it.
.8086
.model small

extrn _fep_romaji_table:near
extrn _fep_romaji_table_len_v:near
extrn _fep_grammar_aux_table:near
extrn _fep_grammar_aux_table_len_v:near
extrn _fep_grammar_kana_table:near
extrn _fep_grammar_kana_table_len_v:near

FEPBLK segment byte public 'CODE'
assume cs:FEPBLK

    db 'M', '2', '6', 'F'

    db 0EAh
    dw 0006h                ; core header key slot (fep_hdr.asm)
    dw 1000h

    db 0EAh
    dw 000Ah                ; core header init slot (fep_hdr.asm)
    dw 1000h

    dw offset blk_index
    dw offset blk_cache
    dw 704
    dw offset blk_xchg
    dw offset blk_scratch_a
    dw offset blk_scratch_b
    dw offset _fep_romaji_table
    dw offset _fep_romaji_table_len_v
    dw offset blk_cand    ; +1Eh candidate rows
    dw offset _fep_grammar_aux_table
    dw offset _fep_grammar_aux_table_len_v
    dw offset _fep_grammar_kana_table
    dw offset _fep_grammar_kana_table_len_v

FEPBLK ends

FEPBLKB segment byte public 'BSS'
assume cs:FEPBLKB

blk_xchg:
    dw ?                    ; commit_len
    db ?                    ; mode_on
    db ?                    ; pass_key
    db 224 dup(?)           ; commit bytes
blk_index:
    db 1024 dup(?)
blk_cache:
    db 704 dup(?)
blk_scratch_a:
    db 600 dup(?)
blk_scratch_b:
    db 600 dup(?)
blk_cand:
    db 384 dup(?)           ; candidate rows (12 x 16 x 2)

FEPBLKB ends
end
