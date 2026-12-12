.8086
.model small

extrn _txt               : dword
extrn _g_prog_seg        : word
extrn _var_cache         : byte
extrn _vars              : byte
extrn try_int_atom_slow_ : near

_TEXT segment word public 'CODE'
assume cs:_TEXT

; int try_int_atom(long *out, unsigned char *next)
; ax = out, dx = next
public try_int_atom_
try_int_atom_:
    push bx
    push cx
    push si
    push di
    push es
    push bp
    mov si, ax
    mov bp, dx
    les di, dword ptr _txt
tia_1:
    mov al, es:[di]
    dec al
    cmp al, 9
    ja tia_2
    inc di
    jmp short tia_1
tia_2:
    inc al
    cmp al, 'A'
    jb tia_3
    cmp al, 'Z'
    ja tia_3
    mov ax, es
    cmp ax, _g_prog_seg
    jne tia_9
    mov ax, di
    mov cl, 5
    shr ax, cl
    mov bx, di
    shl bx, 1
    shl bx, 1
    xor bx, ax
    and bx, 0FCh
    cmp word ptr _var_cache[bx], di
    jne tia_9
    mov al, byte ptr _var_cache[bx+3]
    test al, al
    js tia_9
    mov dl, byte ptr _var_cache[bx+2]
    xor ah, ah
    mov cl, 4
    shl ax, cl
    mov bx, ax
    cmp byte ptr _vars[bx+2], '%'
    jne tia_9
    xor dh, dh
    add di, dx
    mov ax, word ptr _vars[bx+8]
    jmp short tia_8
tia_3:
    sub al, 10h
    cmp al, 0Ah
    ja tia_4
    xor ah, ah
    inc di
    jmp short tia_8
tia_4:
    cmp al, 0Bh
    jb tia_9
    cmp al, 0Ch
    ja tia_9
    mov ax, word ptr es:[di+1]
    add di, 3
tia_8:
    cwd
    mov [si], ax
    mov [si+2], dx
tia_5:
    mov al, es:[di]
    mov ah, al
    dec ah
    cmp ah, 9
    ja tia_6
    inc di
    jmp short tia_5
tia_6:
    mov word ptr _txt, di
    mov [bp], al
    cmp al, 0F7h
    mov ax, 1
    jne tia_7
    dec ax
tia_7:
    pop bp
    pop es
    pop di
    pop si
    pop cx
    pop bx
    ret
tia_9:
    mov word ptr _txt, di
    mov ax, si
    mov dx, bp
    pop bp
    pop es
    pop di
    pop si
    pop cx
    pop bx
    jmp try_int_atom_slow_

public fast_scalar_cache_
fast_scalar_cache_:
    push bx
    push cx
    push es
    les bx, dword ptr _txt
    mov ax, es
    cmp ax, _g_prog_seg
    jne fsc_1
    mov dx, bx
    mov ax, bx
    mov cl, 5
    shr ax, cl
    shl bx, 1
    shl bx, 1
    xor bx, ax
    and bx, 0FCh
    cmp word ptr _var_cache[bx], dx
    jne fsc_1
    mov al, byte ptr _var_cache[bx+3]
    test al, al
    js fsc_1
    mov cl, byte ptr _var_cache[bx+2]
    xor ch, ch
    add dx, cx
    mov word ptr _txt, dx
    xor ah, ah
    mov cl, 4
    shl ax, cl
    add ax, offset _vars
    pop es
    pop cx
    pop bx
    ret
fsc_1:
    xor ax, ax
    pop es
    pop cx
    pop bx
    ret

public adv_
adv_:
    push bx
    push es
    les bx, dword ptr _txt
    mov al, es:[bx]
    inc bx
    mov word ptr _txt, bx
    pop es
    pop bx
    ret

public skip_ws_
skip_ws_:
    push bx
    push es
    les bx, dword ptr _txt
sw_1:
    mov al, es:[bx]
    dec al
    cmp al, 9
    ja sw_2
    inc bx
    jmp short sw_1
sw_2:
    mov word ptr _txt, bx
    pop es
    pop bx
    ret

_TEXT ends
end
