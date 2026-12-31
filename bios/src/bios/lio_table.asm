; Copyright (C) 2026 @saitamanistan
; SPDX-License-Identifier: GPL-2.0-or-later
;
; Graph-LIO entry table at F990:0000 (physical F9900h, bank-7
; offset 1900h).  Genuine format: count byte, three zero bytes,
; then (interrupt-vector word, F990-segment offset word) pairs.
; Each offset lands on a local far-jump trampoline that transfers
; to the existing F800 entry point.  Services A0h-AFh are listed;
; CEh (GCOPY) remains absent.
;
; build_ow_bios.py pads before LIO_F990 so lio_table_start is at
; bank-7 offset 1900h.  The offsets below are segment-relative,
; so they are the values callers write into the IVT.

.8086
.model small

extrn lio_init_entry_      : near
extrn lio_gscreen_entry_   : near
extrn lio_view_entry_      : near
extrn lio_color1_entry_    : near
extrn lio_color2_entry_    : near
extrn lio_cls_entry_       : near
extrn lio_pset_entry_      : near
extrn lio_line_entry_      : near
extrn lio_circle_entry_    : near
extrn lio_paint1_entry_    : near
extrn lio_paint2_entry_    : near
extrn lio_gget_entry_      : near
extrn lio_gput1_entry_     : near
extrn lio_gput2_entry_     : near
extrn lio_groll_entry_     : near
extrn lio_gpoint2_entry_   : near

LIO_F990 segment byte public 'LIO_F990'
assume cs:LIO_F990

lio_table_start:
    db 16, 0, 0, 0
    dw 0A0h, lio_tramp_init - lio_table_start
    dw 0A1h, lio_tramp_gscreen - lio_table_start
    dw 0A2h, lio_tramp_view - lio_table_start
    dw 0A3h, lio_tramp_color1 - lio_table_start
    dw 0A4h, lio_tramp_color2 - lio_table_start
    dw 0A5h, lio_tramp_cls - lio_table_start
    dw 0A6h, lio_tramp_pset - lio_table_start
    dw 0A7h, lio_tramp_line - lio_table_start
    dw 0A8h, lio_tramp_circle - lio_table_start
    dw 0A9h, lio_tramp_paint1 - lio_table_start
    dw 0AAh, lio_tramp_paint2 - lio_table_start
    dw 0ABh, lio_tramp_gget - lio_table_start
    dw 0ACh, lio_tramp_gput1 - lio_table_start
    dw 0ADh, lio_tramp_gput2 - lio_table_start
    dw 0AEh, lio_tramp_groll - lio_table_start
    dw 0AFh, lio_tramp_gpoint2 - lio_table_start

lio_tramp_init:
    db 0EAh
    dw offset lio_init_entry_
    dw 0F800h
lio_tramp_gscreen:
    db 0EAh
    dw offset lio_gscreen_entry_
    dw 0F800h
lio_tramp_view:
    db 0EAh
    dw offset lio_view_entry_
    dw 0F800h
lio_tramp_color1:
    db 0EAh
    dw offset lio_color1_entry_
    dw 0F800h
lio_tramp_color2:
    db 0EAh
    dw offset lio_color2_entry_
    dw 0F800h
lio_tramp_cls:
    db 0EAh
    dw offset lio_cls_entry_
    dw 0F800h
lio_tramp_pset:
    db 0EAh
    dw offset lio_pset_entry_
    dw 0F800h
lio_tramp_line:
    db 0EAh
    dw offset lio_line_entry_
    dw 0F800h
lio_tramp_circle:
    db 0EAh
    dw offset lio_circle_entry_
    dw 0F800h
lio_tramp_paint1:
    db 0EAh
    dw offset lio_paint1_entry_
    dw 0F800h
lio_tramp_paint2:
    db 0EAh
    dw offset lio_paint2_entry_
    dw 0F800h
lio_tramp_gget:
    db 0EAh
    dw offset lio_gget_entry_
    dw 0F800h
lio_tramp_gput1:
    db 0EAh
    dw offset lio_gput1_entry_
    dw 0F800h
lio_tramp_gput2:
    db 0EAh
    dw offset lio_gput2_entry_
    dw 0F800h
lio_tramp_groll:
    db 0EAh
    dw offset lio_groll_entry_
    dw 0F800h
lio_tramp_gpoint2:
    db 0EAh
    dw offset lio_gpoint2_entry_
    dw 0F800h

LIO_F990 ends
end
