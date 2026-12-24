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
;   +28h  slot: guide-row helper (near jmp to guide_row_helper; retf)
;           AL=1 save row 24 if not saved, clear & draw hint
;           AL=0 restore row 24 if saved
;   +2Dh  slot: KI/KO flat-unit line editor (near jmp to fep_kiko_edit_; retf)
;   +32h  slot: extended FILES formatter (near jmp to fep_files_fmt_; retf)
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
;   blk_guide_save: 320 bytes ; saved TVRAM row 24 (80 chars + 80 attrs)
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
extrn fep_kiko_edit_:far
extrn fep_files_fmt_:far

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
    jmp near ptr guide_row_helper ; +28h (3 bytes + 2 nop, position-independent)
    nop
    nop
    jmp near ptr fep_kiko_edit_   ; +2Dh (3 bytes + 2 nop, position-independent)
    nop
    nop
    jmp near ptr fep_files_wrap   ; +32h (3 bytes + 2 nop, position-independent)
    nop
    nop

fep_files_wrap proc far
    push ds
    push es
    push bx
    push cx
    push dx
    push si
    push di
    push bp
    call fep_files_fmt_
    pop bp
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    pop es
    pop ds
    retf
fep_files_wrap endp

; Full 10-button function-key bar aligned to the exact BASIC fkey-bar slots
; (col = i * 7 + (i >= 5 ? 7 : 4): 4, 11, 18, 25, 32, 42, 49, 56, 63, 70;
; width 6 cols each, reverse attr 0xE5).
; Entry format: dw start_col, <6-col cells>, 0000h; FFFFh ends table.
guide_fkeys:
    dw  4, ' ', ' ', ' ', ' ', ' ', ' ', 0       ; F1  (unassigned)
    dw 11, ' ', 5111h, 741Fh, ' ', 0             ; F2:  英数  (col 11..16)
    dw 18, ' ', 512Ah, 3914h, ' ', 0             ; F3:  変換  (col 18..23)
    dw 25, ' ', ' ', ' ', ' ', ' ', ' ', 0       ; F4  (unassigned)
    dw 32, ' ', ' ', ' ', ' ', ' ', ' ', 0       ; F5  (unassigned)
    dw 42, ' ', 4E13h, 6A24h, ' ', 0             ; F6:  確定  (col 42..47)
    dw 49, ' ', ' ', ' ', ' ', ' ', ' ', 0       ; F7  (unassigned)
    dw 56, ' ', ' ', ' ', ' ', ' ', ' ', 0       ; F8  (unassigned)
    dw 63, ' ', ' ', ' ', ' ', ' ', ' ', 0       ; F9  (unassigned)
    dw 70, ' ', 2A1Dh, 3B2Eh, ' ', 0             ; F10: 終了  (col 70..75)
    dw 0FFFFh

guide_row_helper proc far
    push ax
    push bx
    push cx
    push si
    push di
    push ds
    push es
    cld
    or al, al
    jne short gr_show
    jmp gr_restore

gr_show:
    ; AL!=0: save row 24 once if not already saved
    push cs
    pop ds
    cmp byte ptr ds:[offset guide_saved], 0
    jne short gr_clear
    mov byte ptr ds:[offset guide_saved], 1
    push cs
    pop es
    mov di, offset blk_guide_save
    mov ax, 0A000h
    mov ds, ax
    mov si, 0F00h
    mov cx, 80
    rep movsw
    mov ax, 0A200h
    mov ds, ax
    mov si, 0F00h
    mov cx, 80
    rep movsw

gr_clear:
    ; clear row 24 (space, attr 0xE1)
    mov ax, 0A000h
    mov es, ax
    mov di, 0F00h
    mov ax, 0020h
    mov cx, 80
    rep stosw
    mov ax, 0A200h
    mov es, ax
    mov di, 0F00h
    mov ax, 00E1h
    mov cx, 80
    rep stosw
    ; draw reverse-attribute (0xE5) buttons at exact BASIC fkey-bar columns
    push cs
    pop ds
    mov si, offset guide_fkeys
gr_fk_btn:
    lodsw
    cmp ax, 0FFFFh
    je short gr_done
    shl ax, 1
    add ax, 0F00h
    mov di, ax
gr_fk_cell:
    lodsw
    test ax, ax
    jz short gr_fk_btn
    mov bx, ax
    mov ax, 0A000h
    mov es, ax
    mov es:[di], bx
    mov ax, 0A200h
    mov es, ax
    mov word ptr es:[di], 00E5h
    add di, 2
    cmp bx, 0100h
    jb short gr_fk_cell
    ; right half of fullwidth kanji cell
    or bx, 0080h
    mov ax, 0A000h
    mov es, ax
    mov es:[di], bx
    mov ax, 0A200h
    mov es, ax
    mov word ptr es:[di], 00E5h
    add di, 2
    jmp short gr_fk_cell

gr_restore:
    ; AL=0: restore TVRAM row 24 if saved
    push cs
    pop ds
    cmp byte ptr ds:[offset guide_saved], 0
    je short gr_done
    mov byte ptr ds:[offset guide_saved], 0
    mov si, offset blk_guide_save
    mov ax, 0A000h
    mov es, ax
    mov di, 0F00h
    mov cx, 80
    rep movsw
    mov ax, 0A200h
    mov es, ax
    mov di, 0F00h
    mov cx, 80
    rep movsw

gr_done:
    pop es
    pop ds
    pop di
    pop si
    pop cx
    pop bx
    pop ax
    retf
guide_row_helper endp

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
blk_guide_save:
    db 320 dup(?)           ; saved TVRAM row 24 (80*2 chars + 80*2 attrs)
guide_saved:
    db ?                    ; nonzero while blk_guide_save holds row 24

FEPBLKB ends
end
