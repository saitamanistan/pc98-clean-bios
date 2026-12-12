.8086
.model small

extrn basic_kanji_data_gate_ : near

CODE_GATE segment byte public 'CODE'
assume cs:CODE_GATE

; Entry at F800:3000 from gcc-ia16 regparmcall far call:
; ax = service, cx:dx = request -> watcall: ax = service, cx:bx = request
public kanji_gate_entry_
kanji_gate_entry_ proc far
    push bx
    push cx
    push dx
    push si
    push di
    push bp
    push ds
    push es
    mov bx, ss
    mov ds, bx
    mov bx, dx
    call basic_kanji_data_gate_
    pop es
    pop ds
    pop bp
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    retf
kanji_gate_entry_ endp

CODE_GATE ends
end
