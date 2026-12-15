; PC-98 FAT16 Partition Boot Record (PBR) for FreeDOS(98)
; Loaded by IPL1 at 0000:7C00.
; Relocates itself to 9000:7C00 so loading KERNEL.SYS at 0060:0000
; (>30 KiB) never overwrites the PBR, its variables, or its stack.
;
; Memory map during boot:
;   0060:0000 .. ~1060:0000  KERNEL.SYS load area
;   8000:0000 ..  8000:3FFF  Root directory (up to 512 entries) / 1-sector FAT cache
;   9000:7C00 ..  9000:7DFF  Relocated PBR + BPB + variables
;   9000:7C00 (downward)     Stack

        org     0x7C00
        bits    16

start:
        jmp     short boot
        nop

; --- BPB (bytes 0x03..0x23, patched by create_cli.py) ---
oem_name:       db "FDOS98  "   ; +0x03 (8)
bps:            dw 512          ; +0x0B (2)
spc:            db 4            ; +0x0D (1)
reserved:       dw 1            ; +0x0E (2)
nfats:          db 2            ; +0x10 (1)
nroot:          dw 512          ; +0x11 (2)
total16:        dw 0            ; +0x13 (2)
media:          db 0xF8         ; +0x15 (1)
spf:            dw 0            ; +0x16 (2)
spt:            dw 32           ; +0x18 (2)
heads:          dw 8            ; +0x1A (2)
hidden_lo:      dw 0            ; +0x1C (2)
hidden_hi:      dw 0            ; +0x1E (2)
total32_lo:     dw 0            ; +0x20 (2)
total32_hi:     dw 0            ; +0x22 (2)

; --- Code starts at 0x7C24 ---
boot:
        cli
        xor     ax, ax
        mov     ds, ax
        mov     si, 0x7C00
        mov     ax, 0x9000
        mov     es, ax
        mov     di, si          ; 0x7C00
        mov     cx, 256         ; 512 bytes
        cld
        rep     movsw
        mov     ss, ax          ; SS = 9000h
        mov     sp, 0x7C00      ; SP = 7C00h
        sti
        jmp     0x9000:relocated

relocated:
        mov     ds, ax          ; DS = 9000h

        ; fat_lba (DX:AX) = hidden + reserved
        mov     ax, [hidden_lo]
        mov     dx, [hidden_hi]
        add     ax, [reserved]
        adc     dx, 0
        mov     [fat_lba_lo], ax
        mov     [fat_lba_hi], dx

        ; root_lba (DX:AX) = fat_lba + nfats * spf
        push    ax
        push    dx
        xor     ah, ah
        mov     al, [nfats]
        mul     word [spf]
        pop     cx
        pop     bx
        add     ax, bx
        adc     dx, cx
        mov     [root_lba_lo], ax
        mov     [root_lba_hi], dx

        ; root_secs = nroot >> 4
        mov     cx, [nroot]
        shr     cx, 4
        mov     [root_secs], cx

        ; data_lba (DX:AX) = root_lba + root_secs
        add     ax, cx
        adc     dx, 0
        mov     [data_lba_lo], ax
        mov     [data_lba_hi], dx

        ; Read root directory to 8000:0000
        mov     ax, 0x8000
        mov     es, ax
        xor     bx, bx
        mov     ax, [root_lba_lo]
        mov     dx, [root_lba_hi]
        call    read_sectors

        ; Search root directory for "KERNEL  SYS"
        mov     cx, [nroot]
        xor     di, di
.search_loop:
        push    cx
        mov     si, kernel_name
        mov     cx, 11
        push    di
        rep     cmpsb
        pop     di
        pop     cx
        je      .found
        add     di, 32
        loop    .search_loop
.halt:
        hlt
        jmp     .halt

.found:
        mov     ax, [es:di + 0x1A]
        mov     word [cached_fat_sec], 0xFFFF

        mov     bx, 0x0060
        mov     [load_seg], bx

.load_loop:
        cmp     ax, 0xFFF8
        jae     .boot_kernel
        push    ax

        ; LBA = data_lba + (cluster - 2) * spc
        sub     ax, 2
        xor     ch, ch
        mov     cl, [spc]
        mul     cx
        add     ax, [data_lba_lo]
        adc     dx, [data_lba_hi]
        mov     es, [load_seg]
        xor     bx, bx
        xor     ch, ch
        mov     cl, [spc]
        call    read_sectors

        ; Advance load_seg by spc * 32 paragraphs
        xor     ah, ah
        mov     al, [spc]
        shl     ax, 5
        add     [load_seg], ax

        pop     ax
        call    next_cluster
        jmp     .load_loop

.boot_kernel:
        mov     bl, 0x80        ; PC-98 IDE HDD0 boot drive
        jmp     0x0060:0000

; --- next_cluster: input AX = cluster, output AX = next cluster ---
next_cluster:
        push    bx
        push    cx
        push    dx
        push    si
        push    es

        mov     bx, 0x8000
        mov     es, bx

        mov     si, ax
        mov     al, ah          ; cluster >> 8 = FAT sector index
        xor     ah, ah
        cmp     ax, [cached_fat_sec]
        je      .fat_hit
        mov     [cached_fat_sec], ax
        add     ax, [fat_lba_lo]
        mov     dx, [fat_lba_hi]
        adc     dx, 0
        xor     bx, bx
        mov     cx, 1
        call    read_sectors
.fat_hit:
        and     si, 0x00FF
        shl     si, 1
        mov     ax, [es:si]

        pop     es
        pop     si
        pop     dx
        pop     cx
        pop     bx
        ret

; --- read_sectors: DX:AX = LBA, CX = count, ES:BX = buffer ---
read_sectors:
        push    ax
        push    bx
        push    cx
        push    dx
        push    bp
.rs_loop:
        push    ax
        push    dx
        push    cx

        div     word [spt]      ; AX = track, DX = sector
        mov     cl, dl
        xor     dx, dx
        div     word [heads]    ; AX = cylinder, DX = head
        mov     dh, dl
        mov     dl, cl
        mov     cx, ax
        mov     bp, bx
        mov     ax, 0x0680      ; AH=06h READ, AL=80h IDE0
        mov     bx, 0x0200      ; 512 bytes
        int     0x1B
        jc      halt_err
        mov     bx, bp
        add     bx, 0x0200

        pop     cx
        pop     dx
        pop     ax
        add     ax, 1
        adc     dx, 0
        loop    .rs_loop

        pop     bp
        pop     dx
        pop     cx
        pop     bx
        pop     ax
        ret

halt_err:
        hlt
        jmp     halt_err

kernel_name:    db "KERNEL  SYS"

; Runtime variables (inside boot sector, in 9000:7Dxx)
fat_lba_lo:     dw 0
fat_lba_hi:     dw 0
root_lba_lo:    dw 0
root_lba_hi:    dw 0
root_secs:      dw 0
data_lba_lo:    dw 0
data_lba_hi:    dw 0
load_seg:       dw 0
cached_fat_sec: dw 0xFFFF

        times   510 - ($ - $$) db 0
        dw      0xAA55
