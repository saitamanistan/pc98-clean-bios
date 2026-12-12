.8086
.model small

extrn mdl_paint_fill_ext_ : near
extrn mdl_fill_rect_ext_  : near
extrn mdl_fill_area_ext_  : near
extrn mdl_clear_rect_ext_ : near

_TEXT segment byte public 'CODE'
assume cs:_TEXT

public resident_library_table_
resident_library_table_:
    db "PBIO"
    dw 2
    dw 28
    db 0EAh
    dw offset mdl_paint_fill_ext_
    dw 0F000h
    db 0EAh
    dw offset mdl_fill_rect_ext_
    dw 0F000h
    db 0EAh
    dw offset mdl_fill_area_ext_
    dw 0F000h
    db 0EAh
    dw offset mdl_clear_rect_ext_
    dw 0F000h

_TEXT ends
end
