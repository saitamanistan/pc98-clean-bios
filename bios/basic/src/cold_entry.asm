.8086
.model small

extrn basic_cold_statement_end_ : near
extrn basic_cold_error_text_    : near
extrn basic_cold_gfx_draw_      : near
extrn basic_cold_editor_edit_   : near
extrn basic_cold_tokenize_      : near
extrn basic_cold_array_ref_     : near

CODE_GATE segment byte public 'CODE'
assume cs:CODE_GATE

cold_base:
; +00h..+13h (4000h..4013h): reserved (20 bytes)
    db 20 dup (0CBh)

; +14h (4014h): basic_cold_statement_end_entry
    jmp stub_stmt_end
    db (1Ch - ($ - cold_base)) dup (90h)

; +1Ch (401Ch): basic_cold_error_text_entry
    jmp stub_err_text
    db (24h - ($ - cold_base)) dup (90h)

; +24h (4024h): basic_cold_gfx_draw_entry
    jmp stub_gfx_draw
    db (28h - ($ - cold_base)) dup (90h)

; +28h (4028h): basic_cold_editor_edit_entry
    jmp stub_editor_edit
    db (2Ch - ($ - cold_base)) dup (90h)

; +2Ch (402Ch): cold tokenizer entry (request in AX)
    jmp stub_tokenize
    db (30h - ($ - cold_base)) dup (90h)

; +30h (4030h): cold array-access entry (request in AX)
    jmp stub_array_ref
    db (34h - ($ - cold_base)) dup (90h)

stub_tokenize:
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
    call basic_cold_tokenize_
    jmp short stub_ret

stub_array_ref:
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
    call basic_cold_array_ref_
    jmp short stub_ret

stub_editor_edit:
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
    call basic_cold_editor_edit_
    jmp short stub_ret

stub_stmt_end:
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
    call basic_cold_statement_end_
    jmp short stub_ret

stub_gfx_draw:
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
    call basic_cold_gfx_draw_
    jmp short stub_ret

stub_err_text:
    push bx
    push cx
    push dx
    push si
    push di
    push bp
    push ds
    push es
    mov bx, cs
    mov ds, bx
    call basic_cold_error_text_

stub_ret:
    pop es
    pop ds
    pop bp
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    retf

CODE_GATE ends
end
