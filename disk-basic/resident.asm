; Copyright (C) 2026 @saitamanistan
; SPDX-License-Identifier: GPL-2.0-or-later
;
; Clean-Room DISK-BASIC resident INT C6h handler.
; Loaded at 1200:0000 by ipl.asm; no genuine ROM checks or lockouts.
;
; Supported selectors (DI):
;   00h: Open file (name at 0060:152Ch, 9 bytes 6+3 uppercase)
;        FCB+01h = 49h ('I') input, 4Fh ('O') output (create/overwrite)
;   01h: Close file (flushes output file to disk if opened for write)
;   03h: Kill/delete file (name at 0060:152Ch)
;   04h: Mount/check drive table (returns AX=0)
;   05h: Select drive (returns AX=0, BX=0060:[0508h]+(AL-1)*14h)
;   06h: Read next byte from open file (AL=byte, or AX=371Ah at EOF)
;   07h: Write byte AL to open output file (returns AX=0)
;   08h: Rename file (old 9B at 0060:152Ch, new 9B at 0060:154Ch)
;   09h: Free entry count in directory (returns AX=free_entries)
;   0Ah: Format directory listing matching 9B wildcard pattern at 0060:152Ch
;        into 0060:3D00h (NUL-terminated ASCII, 5 entries per line)
;   0Bh: Select drive AL and read sector CX=cyl, DX=(head<<8)|sec into 0060:[0506h]
;   0Ch: Write CX bytes from 0060:3D00h into open output file buffer
;   0Dh: Read up to CX bytes (stopping at 1Ah EOF) from open input file
;        into 0060:3D00h; returns byte count in AX
;   0Eh: Read 256-byte/logical sector via INT 1Bh into 0060:[0506h]
;        CX = cylinder, DX = (head << 8) | sector
;   0Fh: Write 256-byte/logical sector from 0060:[0506h] via INT 1Bh
;        AL = drive, CX = cylinder, DX = (head << 8) | sector
;   2Dh: Resident start query (returns AL=0FFh -> normal prompt)
;   2Eh: Resident load (no-op, returns AX=0)
;
; File state scratch in 0060h segment:
;   0060:2400h..27FFh: 1024B sector scratch buffer
;   0060:2800h..37FFh: 4096B (4-sector) open-file data buffer
;   0060:3800h (word): current read/write offset in open-file buffer
;   0060:3802h (word): open-file total loaded length (bytes)
;   0060:3804h (byte): open-file mode (0=closed, 1=read, 2=write)
;   0060:3805h (byte): open-file cluster (cylinder, 1-based)
;   0060:3806h (byte): active drive (1=FDD1/90h, 2=FDD2/91h)
;   0060:3807h (byte): requested file attribute on write open
;   0060:3808h (byte): active directory sector (1 or 2)
;   0060:3900h..3CFFh: 1024B FAT scratch buffer (C=35, H=0, R=3)
.8086
.model tiny

_TEXT segment byte public 'CODE'
assume cs:_TEXT

; Segment-1200 registration table, in the genuine form measured from
; the specimen (basic-handover-protocol.md): one table at the segment
; base listing INT C6h (this resident) and INT C7h (the extension
; module, ext1200.asm).  Recognized by basic_cold_main()'s
; scan_segment(1200h):
;   dw count, reserved, then count x {dw intno, dw handler_off}
; The genuine specimen's handler offsets are C6h=006Eh, C7h=0EB0h;
; the offsets here follow the in-tree code layout instead.
;
; The extension module image (ext1200.bin) is loaded at 1200:1000h;
; its INT C7h handler sits at EXT1200_BASE + EXT1200_C7_OFF within
; the segment.  If ext1200's handler offset ever changes, update
; EXT1200_C7_OFF (test_disk_basic.py exercises INT C7h through
; this table).
EXT1200_BASE    equ 1000h   ; ext1200 load offset within segment 1200h
EXT1200_C7_OFF  equ 00C2h   ; int_c7_entry offset within ext1200.bin

header:
    dw 0002h                ; 2 vectors
    dw 0FFFFh               ; reserved
    dw 00C6h                ; INT C6h
    dw offset int_c6_entry  ; handler offset (000Ch)
    dw 00C7h                ; INT C7h
    dw EXT1200_BASE + EXT1200_C7_OFF   ; ext1200 handler offset (10C2h)

int_c6_entry:
    push ds
    push es
    push si
    push bp

    ; Ensure DS=ES=0060h for public work area
    push ax
    mov ax, 0060h
    mov ds, ax
    mov es, ax
    pop ax

    cmp di, 0000h
    je fn_open_jmp
    cmp di, 0001h
    je fn_close_jmp
    cmp di, 0003h
    je fn_kill_jmp
    cmp di, 0004h
    je fn_ok_jmp
    cmp di, 0005h
    je fn_select_drive_jmp
    cmp di, 0006h
    je fn_read_byte_jmp
    cmp di, 0007h
    je fn_write_byte_jmp
    cmp di, 0008h
    je fn_rename_jmp
    cmp di, 0009h
    je fn_free_jmp
    cmp di, 000Ah
    je fn_files_jmp
    cmp di, 000Bh
    je fn_dski_jmp
    cmp di, 000Ch
    je fn_write_block_jmp
    cmp di, 000Dh
    je fn_read_block_jmp
    cmp di, 000Eh
    je fn_read_sector_jmp
    cmp di, 000Fh
    je fn_write_sector_jmp
    cmp di, 002Dh
    je fn_start_jmp
    cmp di, 002Eh
    je fn_ok_jmp

    ; Unsupported selector: return AH=02h (syntax/unsupported)
    mov ah, 02h
    jmp c6_done

fn_open_jmp:
    jmp fn_open
fn_close_jmp:
    jmp fn_close
fn_kill_jmp:
    jmp fn_kill
fn_ok_jmp:
    jmp fn_ok
fn_read_sector_jmp:
    jmp fn_read_sector
fn_write_sector_jmp:
    jmp fn_write_sector
fn_start_jmp:
    jmp fn_start
fn_select_drive_jmp:
    jmp fn_select_drive
fn_read_byte_jmp:
    jmp fn_read_byte
fn_write_byte_jmp:
    jmp fn_write_byte
fn_rename_jmp:
    jmp fn_rename
fn_free_jmp:
    jmp fn_free
fn_files_jmp:
    jmp fn_files
fn_dski_jmp:
    jmp fn_dski
fn_write_block_jmp:
    jmp fn_write_block
fn_read_block_jmp:
    jmp fn_read_block

; Helper: return INT 1Bh device code (90h + drive-1) in AL
; Reads 0060:152Bh directly so callers like program.c (which set [152Bh] without DI=05h) work.
get_dev:
    mov al, byte ptr ds:[152Bh]
    cmp al, 2
    je short dev_fdd2
    mov al, 90h
    ret
dev_fdd2:
    mov al, 91h
    ret

; Helper: read/write directory sector DL (1..12) into/from 0060:2400h
; AH = 56h (read: tries N=3 1024B then falls back to N=1 256B) or 55h (write)
rw_dir_sec:
    mov byte ptr ds:[3808h], dl
    push ax
    push dx
    mov bp, 2400h
    mov dh, 00h
    mov cx, 0323h                   ; C=35, N=3 (1024B)
    mov bx, 1024
    call get_dev
    int 1Bh
    pop dx
    pop ax
    jnc short rw_dir_ok
    cmp ah, 56h                     ; only fallback on read
    jne short rw_dir_fail
    push dx
    mov bp, 2400h
    mov dh, 00h
    mov cx, 0123h                   ; C=35, N=1 (256B fallback for NEC-BASIC for PC98 d88)
    mov bx, 256
    call get_dev
    mov ah, 56h
    int 1Bh
    pop dx
    jc short rw_dir_fail
rw_dir_ok:
    clc
    ret
rw_dir_fail:
    stc
    ret

; Helper: scan directory sectors R=1..12 for 9-byte filename at 0060:152Ch (case-insensitive).
; Returns CF=0, SI=entry offset in 0060:2400h, ds:[3808h]=sector (1..12) if found.
; Returns CF=1 if not found or read error.
find_dir_entry:
    push bx
    push cx
    push dx
    push di
    mov dl, 1
fde_sec_loop:
    push dx
    mov ah, 56h
    call rw_dir_sec
    pop dx
    jc short fde_not_found
    mov si, 2400h
    mov cx, 16
fde_scan:
    push cx
    push si
    mov di, 152Ch
    mov cx, 9
fde_cmp:
    mov al, byte ptr ds:[si]
    mov ah, byte ptr ds:[di]
    cmp al, 'a'
    jb short fde_al_ok
    cmp al, 'z'
    ja short fde_al_ok
    sub al, 20h
fde_al_ok:
    cmp ah, 'a'
    jb short fde_ah_ok
    cmp ah, 'z'
    ja short fde_ah_ok
    sub ah, 20h
fde_ah_ok:
    cmp al, ah
    jne short fde_next
    inc si
    inc di
    loop fde_cmp
    pop si
    pop cx
    jmp short fde_found
fde_next:
    pop si
    pop cx
    add si, 16
    loop fde_scan
    inc dl
    cmp dl, 12
    jbe short fde_sec_loop
fde_not_found:
    stc
    pop di
    pop dx
    pop cx
    pop bx
    ret
fde_found:
    clc
    pop di
    pop dx
    pop cx
    pop bx
    ret

; Helper: update 8-bit FAT entry at cluster AL to value AH (C=35, H=0, R=3)
update_fat_entry:
    push ax
    push bx
    push cx
    push dx
    push si
    push bp
    push ax                         ; save AL=cluster, AH=value
    mov bp, 3900h
    mov cx, 0323h                   ; C=35, N=3
    mov dx, 0003h                   ; H=0, R=3 (FAT sector)
    mov bx, 1024
    call get_dev
    mov ah, 56h
    int 1Bh
    pop ax
    jc short ufe_done
    xor bh, bh
    mov bl, al
    mov byte ptr ds:[bx+3900h], ah
    mov bp, 3900h
    mov cx, 0323h
    mov dx, 0003h
    mov bx, 1024
    call get_dev
    mov ah, 55h
    int 1Bh
ufe_done:
    pop bp
    pop si
    pop dx
    pop cx
    pop bx
    pop ax
    ret

fn_close:
    ; If opened for write (mode=2), flush 0060:2800h (4096B) to file cluster
    cmp byte ptr ds:[3804h], 2
    jne short close_ok
    push bx
    push cx
    push dx
    ; Append EOF marker (1Ah) if space remains
    mov bx, word ptr ds:[3800h]
    cmp bx, 1000h
    jae short close_no_eof
    mov byte ptr ds:[bx+2800h], 1Ah
close_no_eof:
    mov cl, byte ptr ds:[3805h]
    mov ch, 03h                     ; N=3 (1024B)
    mov dx, 0001h                   ; DH=0, DL=1..4
    mov bp, 2800h                   ; ES:BP = 0060:2800h
    call get_dev
    mov ah, 55h                     ; INT 1Bh AH=55h WRITE DATA (MFM + SEEK)
    mov bx, 4096
    int 1Bh
    pop dx
    pop cx
    pop bx
    jc short close_err
close_ok:
    mov byte ptr ds:[3804h], 0
    xor ax, ax
    jmp c6_done
close_err:
    mov byte ptr ds:[3804h], 0
    mov ah, 36h
    jmp c6_done

fn_kill:
    push bx
    push cx
    push dx
    push di
    call find_dir_entry
    jc short kill_not_found
    jmp short kill_found
kill_not_found:
    pop di
    pop dx
    pop cx
    pop bx
    mov ax, 3500h                   ; File not found
    jmp c6_done
kill_found:
    mov bl, byte ptr ds:[si+10]     ; cluster to free in FAT
    mov byte ptr ds:[si], 00h       ; Mark entry deleted
    mov dl, byte ptr ds:[3808h]
    mov ah, 55h                     ; Write updated directory back
    call rw_dir_sec
    jc short kill_wr_err_pop
    mov al, bl
    mov ah, 0FFh                    ; Mark cluster free in 8-bit FAT
    call update_fat_entry
    pop di
    pop dx
    pop cx
    pop bx
    xor ax, ax
    jmp c6_done
kill_wr_err_pop:
    pop di
    pop dx
    pop cx
    pop bx
kill_wr_err:
    mov ah, 36h
    jmp c6_done

fn_open:
    ; Check mode: FCB+01h == 'O' (4Fh) -> output/create, else input
    cmp byte ptr ds:[bx+01h], 4Fh
    je fn_open_write
    ; Scan directory sectors R=1..2 for 9-byte match at 0060:152Ch
    push bx
    push cx
    push dx
    push di
    call find_dir_entry
    jc short open_not_found
    jmp short open_found

open_not_found:
    pop di
    pop dx
    pop cx
    pop bx
    mov ax, 3500h                   ; File not found
    jmp c6_done

open_found:
    ; Save entry attribute (entry[9]) into FCB+0Fh
    pop di
    pop dx
    pop cx
    pop bx
    push bx
    push cx
    push dx
    push di
    mov al, byte ptr ds:[si+9]
    mov byte ptr ds:[bx+0Fh], al
    ; Map cluster (entry[10], 1-based) to cylinder = entry[10], H=0, R=1
    mov byte ptr ds:[3807h], 0      ; N=3 (Clean-Room): 1Ah stops stream
    mov dl, byte ptr ds:[si+10]     ; cluster (1-based)
    mov byte ptr ds:[3805h], dl
    mov cl, dl
    mov ch, 03h                     ; N=3 (1024B)
    mov dx, 0001h                   ; DH=0, DL=1..4
    mov bp, 2800h                   ; read file data into 0060:2800h (4096B)
    call get_dev
    mov ah, 56h
    mov bx, 4096
    int 1Bh
    jnc short open_read_ok
    ; Fallback: genuine NEC-BASIC for PC98 2HD disk (N=1, 256B sectors, C=cluster/2, H=cluster%2)
    ; Read logical sectors R=1..16 one by one into 0060:2800h..37FFh.
    mov bp, 2800h
    mov dl, 1                       ; R = 1..16
open_n1_loop:
    push dx
    push bp
    mov al, byte ptr ds:[3805h]
    mov cl, al
    shr cl, 1                       ; C = cluster / 2
    and al, 1
    mov dh, al                      ; H = cluster % 2
    mov ch, 01h                     ; N = 1 (256B)
    mov bx, 256
    call get_dev
    mov ah, 56h
    int 1Bh
    pop bp
    pop dx
    jc short open_n1_done
    add bp, 256
    inc dl
    cmp dl, 16
    jbe short open_n1_loop
open_n1_done:
    cmp dl, 1
    je open_not_found
    mov byte ptr ds:[3807h], 1      ; N=1 (genuine d88): 1Ah can appear in line numbers/tokens
    mov al, byte ptr ds:[3805h]
    mov ah, al
    shr ah, 1
    mov byte ptr ds:[380Ah], ah     ; stream C = cluster / 2
    and al, 1
    mov byte ptr ds:[380Bh], al     ; stream H = cluster % 2
    mov byte ptr ds:[3809h], 17     ; next stream R = 17
open_read_ok:
    mov word ptr ds:[3800h], 0000h  ; read offset = 0
    mov word ptr ds:[3802h], 1000h  ; buffer size = 4096
    mov byte ptr ds:[3804h], 1      ; mode = read
    pop di
    pop dx
    pop cx
    pop bx
    xor ax, ax
    jmp c6_done

fn_open_write:
    push bx
    push cx
    push dx
    push di
    mov al, byte ptr ds:[bx+0Fh]    ; save requested file attribute (00h=ASCII, 80h=tokenized)
    mov byte ptr ds:[3807h], al
    ; First try to reuse existing entry across R=1..2
    call find_dir_entry
    jnc short ow_use_existing
    ; Find first deleted (00h) or free (FFh) entry across R=1..2
    mov dl, 1
    mov bl, 1                       ; fallback cluster = 1..32
ow_sec_free:
    push bx
    push dx
    mov ah, 56h
    call rw_dir_sec
    pop dx
    pop bx
    jc open_not_found
    mov si, 2400h
    mov cx, 16
ow_free:
    mov al, byte ptr ds:[si]
    cmp al, 00h
    je short ow_use_new
    cmp al, 0FFh
    je short ow_use_new
    add si, 16
    inc bl
    loop ow_free
    inc dl
    cmp dl, 2
    jbe short ow_sec_free
    jmp open_not_found
ow_use_existing:
    mov bl, byte ptr ds:[si+10]
ow_use_new:
    ; Copy 9-byte filename into directory entry and preserve attr from FCB+0Fh
    push si
    push di
    mov di, si
    mov si, 152Ch
    mov cx, 9
    cld
    rep movsb
    pop di
    pop si
    mov al, byte ptr ds:[3807h]
    mov byte ptr ds:[si+9], al
    mov byte ptr ds:[si+10], bl
    mov byte ptr ds:[3805h], bl
    ; Clear 4096B output buffer at 0060:2800h
    push di
    mov di, 2800h
    mov cx, 2048
    xor ax, ax
    cld
    rep stosw
    pop di
    ; Write updated directory back to active sector ds:[3808h]
    mov dl, byte ptr ds:[3808h]
    mov ah, 55h
    call rw_dir_sec
    jc open_not_found
    mov al, byte ptr ds:[3805h]     ; cluster
    mov ah, 0C4h                    ; single-cluster EOF (4 sectors)
    call update_fat_entry
    mov word ptr ds:[3800h], 0000h
    mov word ptr ds:[3802h], 1000h
    mov byte ptr ds:[3804h], 2      ; mode = write
    pop di
    pop dx
    pop cx
    pop bx
    xor ax, ax
    jmp c6_done

fn_write_byte:
    push si
    mov si, word ptr ds:[3800h]
    cmp si, 1000h
    jae short wr_full
    mov byte ptr ds:[si+2800h], al
    inc si
    mov word ptr ds:[3800h], si
    pop si
    xor ax, ax
    jmp c6_done
wr_full:
    pop si
    mov ah, 3Dh                     ; Disk full
    jmp c6_done

fn_read_byte:
    push si
    mov si, word ptr ds:[3800h]
    cmp si, word ptr ds:[3802h]
    jae short read_eof
    mov al, byte ptr ds:[si+2800h]
    inc si
    mov word ptr ds:[3800h], si
    cmp byte ptr ds:[3807h], 1
    je short read_not_eof
    cmp al, 1Ah
    je short read_eof_byte
read_not_eof:
    xor ah, ah
    pop si
    jmp c6_done
read_eof_byte:
read_eof:
    ; If streaming genuine N=1 file, fetch next 256B sector into 0060:2800h
    cmp byte ptr ds:[3807h], 1
    jne short read_eof_real
    push bx
    push cx
    push dx
    push bp
    mov cl, byte ptr ds:[380Ah]     ; C
    mov dh, byte ptr ds:[380Bh]     ; H
    mov dl, byte ptr ds:[3809h]     ; R
    cmp dl, 26
    jbe short rn1_read
    mov dl, 1
    xor dh, 1
    jnz short rn1_save_ch
    inc cl
rn1_save_ch:
    mov byte ptr ds:[380Ah], cl
    mov byte ptr ds:[380Bh], dh
rn1_read:
    cmp cl, 77
    jae short rn1_fail
    mov al, dl
    inc al
    mov byte ptr ds:[3809h], al
    mov ch, 01h                     ; N=1 (256B)
    mov bx, 256
    mov bp, 2800h
    call get_dev
    mov ah, 56h
    int 1Bh
    jc short rn1_fail
    mov word ptr ds:[3800h], 0001h  ; return byte 0 right now
    mov word ptr ds:[3802h], 0100h  ; 256B loaded
    xor ah, ah
    mov al, byte ptr ds:[2800h]
    pop bp
    pop dx
    pop cx
    pop bx
    pop si
    jmp c6_done
rn1_fail:
    pop bp
    pop dx
    pop cx
    pop bx
read_eof_real:
    mov ax, 371Ah                   ; EOF sentinel expected by program.c
    pop si
    jmp c6_done

fn_start:
    ; Issue #307: when the interpreter reserved the FEP block
    ; (0060:1430h), stream the engine image (FEPENG.BIN) over
    ; the segment-1000 window and the block image (FEPBLK.BIN)
    ; into the reserved block, then call the block's init slot.
    ; The images overlay the resident modules with their own
    ; bytes, so a plain linear stream is enough.  Any failure
    ; leaves the FEP absent; the answer is FFh either way.
    cmp word ptr ds:[1430h], 0
    je short fs_plain
    push bx
    push cx
    push dx
    push si
    push di
    push bp
    mov bp, 3900h               ; FAT sector into 0060:3900h
    mov cx, 0323h               ; C=35, N=3 (1024B)
    mov dx, 0003h               ; H=0, R=3
    mov bx, 1024
    call get_dev
    mov ah, 56h
    int 1Bh
    jc short fs_done
    mov si, offset fs_name_eng
    mov cx, 1000h
    call fs_load
    jc short fs_done
    mov si, offset fs_name_blk
    mov cx, word ptr ds:[1430h]
    call fs_load
    jc short fs_done
    mov dx, word ptr ds:[1430h]
    push cs
    mov ax, offset fs_inited
    push ax
    push dx
    mov ax, 9
    push ax
    retf
fs_inited:
    cmp ax, 1
    jne short fs_done
    push ds
    xor ax, ax
    mov ds, ax
    mov byte ptr ds:[0529h], 1  ; BIOS: queue plain XFER for us
    pop ds
fs_done:
    pop bp
    pop di
    pop si
    pop dx
    pop cx
    pop bx
fs_plain:
    mov al, 0FFh            ; No auto-start program -> enter BASIC prompt
    mov ah, 00h
    jmp c6_done

fs_name_eng:
    db 'FEPENGBIN'
fs_name_blk:
    db 'FEPBLKBIN'

; fs_load: SI = offset (this segment) of the 9-byte file name,
; CX = destination segment.  Streams the file's cluster chain
; (FAT already read into 0060:3900h) to CX:0000.  CF on failure.
fs_load:
    push cx                     ; dest segment (see below)
    push di
    mov di, 152Ch
    mov cx, 9
fs_name_cp:
    mov al, byte ptr cs:[si]
    mov byte ptr ds:[di], al
    inc si
    inc di
    loop fs_name_cp
    pop di
    call find_dir_entry         ; clobbers BP (buffer pointer)
    pop cx                      ; dest segment back
    jc short fs_load_ret
    mov bl, byte ptr ds:[si+0Ah]
    xor bh, bh
    xor di, di
    jmp short fs_stream
fs_load_ret:
    ret

; fs_stream: BX = cluster, CX = destination segment, DI =
; destination offset.  Reads the whole FAT chain, one 4 KiB
; cluster at a time.  The INT 1Bh buffer is ES:BP, so each
; cluster is staged at 0060:2800h (fn_open's buffer, with
; ES = 0060h restored for the call) and copied to the
; destination.  CF on failure.
fs_stream:
    push es
    push si
    mov es, cx                  ; ES = destination segment
fs_stream_loop:
    call fs_read1
    jc short fs_stream_done
    mov si, 2800h
    mov al, byte ptr ds:[bx+3900h]  ; FAT entry: next cluster or
                                    ; 0C0h|sectors-used (EOF)
    push ax
    push cx                     ; dest segment
    mov cx, 4096
    cmp al, 0C1h
    jb short fs_copy
    and al, 0Fh                 ; last cluster: copy only the
    mov ah, al                  ; sectors the file occupies, so
    mov al, 0                   ; the stream never writes past
    shl ax, 1                   ; the file's final sector (the
    shl ax, 1                   ; reserved block ends exactly
    mov cx, ax                  ; where the interpreter begins)
fs_copy:
    cld
    rep movsb                   ; 0060:2800h -> ES:DI
    pop cx
    pop ax
    cmp al, 0C1h
    jae short fs_stream_ok
    mov bl, al
    xor bh, bh
    jmp short fs_stream_loop
fs_stream_ok:
    clc
fs_stream_done:
    pop si
    pop es
    ret

; fs_read1: read cluster BX (C=cluster, H=0, R=1..4, N=3)
; into 0060:2800h as four single-sector reads (the FAT and
; directory reads prove the single-sector form).  ES is
; forced to 0060h for the INT 1Bh calls (ES:BP addressing).
; Preserves BX, DI, ES.
fs_read1:
    push es
    push bx
    push cx
    push dx
    push bp
    push ax
    mov ax, 0060h
    mov es, ax
    mov bp, 2800h
    mov dl, 1                   ; R = 1..4
fs_read1_loop:
    push bx
    push dx
    push bp
    mov cl, bl                  ; C = cluster
    mov ch, 03h                 ; N=3 (1024B)
    mov dh, 00h                 ; H=0 (DL = R)
    mov bx, 1024
    call get_dev
    mov ah, 56h
    int 1Bh
    pop bp
    pop dx
    pop bx
    jc short fs_read1_done
    add bp, 1024
    inc dl
    cmp dl, 4
    jbe short fs_read1_loop
    clc
fs_read1_done:
    pop ax
    pop bp
    pop dx
    pop cx
    pop bx
    pop es
    ret

fn_free:
    push bx
    push cx
    push dx
    push di
    xor ax, ax                      ; total free entries across R=1..2
    mov dl, 1
free_sec_loop:
    push ax
    push dx
    mov ah, 56h
    call rw_dir_sec
    pop dx
    pop ax
    jc free_err
    mov si, 2400h
    mov cx, 16
free_scan:
    mov dh, byte ptr ds:[si]
    cmp dh, 00h
    je short free_inc
    cmp dh, 0FFh
    jne short free_next
free_inc:
    inc ax
free_next:
    add si, 16
    loop free_scan
    inc dl
    cmp dl, 2
    jbe short free_sec_loop
    pop di
    pop dx
    pop cx
    pop bx
    jmp c6_done

fn_files:
    cmp word ptr ds:[1432h], 0
    je short files_basic
    push cs
    mov ax, offset c6_done
    push ax
    push word ptr ds:[1430h]
    mov ax, 32h
    push ax
    retf
files_basic:
    ; Scan directory sectors R=1..2, match 9B pattern at 0060:152Ch ('?' = any),
    ; write NUL-terminated formatted listing to 0060:3D00h (5 entries/line).
    push bx
    push cx
    push dx
    push di
    mov di, 3D00h                   ; output buffer pointer
    xor bx, bx                      ; BL = printed count
    mov dl, 1                       ; DL = sector (1..2)
files_sec_loop:
    push bx
    push dx
    push di
    mov ah, 56h
    call rw_dir_sec
    pop di
    pop dx
    pop bx
    jc files_sec_err
    mov si, 2400h
    mov cx, 16
files_entry_loop:
    mov al, byte ptr ds:[si]
    cmp al, 0FFh
    je short files_finish
    cmp al, 00h
    je short files_next_entry
    ; Wildcard match 9 bytes: ds:[si+0..8] vs ds:[152Ch+0..8]
    push si
    push di
    push cx
    push bx
    mov bx, 152Ch
    mov cx, 9
files_cmp_loop:
    mov al, byte ptr ds:[bx]
    cmp al, '?'
    je short files_cmp_ok
    cmp al, byte ptr ds:[si]
    jne short files_cmp_fail
files_cmp_ok:
    inc si
    inc bx
    loop files_cmp_loop
    pop bx
    pop cx
    pop di
    pop si
    ; Matched: copy 6 name bytes, '.', 3 ext bytes, '  '
    push si
    push cx
    mov cx, 6
    cld
    rep movsb
    mov al, '.'
    stosb
    mov cx, 3
    rep movsb
    mov al, ' '
    stosb
    stosb
    pop cx
    pop si
    inc bl
    mov al, bl
    xor ah, ah
    push dx
    mov dl, 5
    div dl
    pop dx
    or ah, ah
    jnz short files_next_entry
    mov al, 0Ah
    stosb
    jmp short files_next_entry
files_cmp_fail:
    pop bx
    pop cx
    pop di
    pop si
files_next_entry:
    add si, 16
    dec cx
    jnz files_entry_loop
    inc dl
    cmp dl, 12
    ja short files_finish
    jmp files_sec_loop
files_finish:
    ; Append trailing newline if last line was partial
    or bl, bl
    jz short files_nul
    mov al, bl
    xor ah, ah
    mov dl, 5
    div dl
    or ah, ah
    jz short files_nul
    mov al, 0Ah
    stosb
files_nul:
    mov byte ptr ds:[di], 0
    pop di
    pop dx
    pop cx
    pop bx
    xor ax, ax
    jmp c6_done
files_sec_err:
    cmp dl, 1
    jne short files_finish
    pop di
    pop dx
    pop cx
    pop bx
    mov ah, 36h
    jmp c6_done
free_err:
    pop di
    pop dx
    pop cx
    pop bx
    mov ah, 36h
    jmp c6_done

fn_select_drive:
    mov byte ptr ds:[152Bh], al
    mov byte ptr ds:[3806h], al
    cmp al, 1
    jb short bad_drive
    dec al
    mov ah, 14h
    mul ah
    mov bx, ax
    add bx, word ptr ds:[0508h]
    xor ax, ax
    jmp c6_done

bad_drive:
    mov ax, 3500h           ; Bad drive / file error
    jmp c6_done

fn_rename:
    push bx
    push cx
    push dx
    push di
    call find_dir_entry
    jnc short ren_found
ren_nf:
    pop di
    pop dx
    pop cx
    pop bx
    mov ax, 3500h
    jmp c6_done
ren_found:
    push si
    push di
    mov di, si
    mov si, 154Ch                   ; new 9-byte filename
    mov cx, 9
    cld
    rep movsb
    pop di
    pop si
    mov dl, byte ptr ds:[3808h]
    mov ah, 55h
    call rw_dir_sec
    pop di
    pop dx
    pop cx
    pop bx
    jc short ren_wr_err
    xor ax, ax
    jmp c6_done
ren_wr_err:
    mov ah, 36h
    jmp c6_done

fn_dski:
    ; Select drive AL (1..9) and read sector CX=cyl, DX=(head<<8)|sec into 0060:[0506h]
    mov byte ptr ds:[152Bh], al
    mov byte ptr ds:[3806h], al
    cmp al, 1
    jb short dski_bad_drv
    jmp fn_read_sector
dski_bad_drv:
    mov ax, 3500h
    jmp c6_done

fn_write_block:
    ; Append CX bytes from 0060:3D00h into open output file buffer 0060:2800h
    push si
    push di
    push cx
    mov di, word ptr ds:[3800h]
    mov ax, di
    add ax, cx
    jc short wb_full
    cmp ax, 1000h
    ja short wb_full
    add di, 2800h
    mov si, 3D00h
    cld
    rep movsb
    mov word ptr ds:[3800h], ax
    pop cx
    pop di
    pop si
    xor ax, ax
    jmp c6_done
wb_full:
    pop cx
    pop di
    pop si
    mov ah, 3Dh
    jmp c6_done

fn_read_block:
    ; Read up to CX bytes from open input file buffer 0060:2800h into 0060:3D00h,
    ; stopping at EOF (1Ah) or end of loaded buffer. Returns count in AX.
    push dx
    push si
    push di
    push cx
    mov si, word ptr ds:[3800h]
    mov di, 3D00h
    xor ax, ax                      ; bytes copied
rb_loop:
    jcxz rb_done
    cmp si, word ptr ds:[3802h]
    jae short rb_done
    mov dl, byte ptr ds:[si+2800h]
    inc si
    cmp dl, 1Ah
    je short rb_done
    mov byte ptr ds:[di], dl
    inc di
    inc ax
    dec cx
    jmp short rb_loop
rb_done:
    mov word ptr ds:[3800h], si
    pop cx
    pop di
    pop si
    pop dx
    jmp c6_done

fn_read_sector:
    ; Try 2HD 1024B sector (N=3) first, then fall back to 256B (N=1) for
    ; genuine NEC-BASIC for PC98 disks mounted in FDD2.
    push cx
    push dx
    push si
    push di
    cmp dl, 1
    jb short read_err_pop
    cmp dl, 16
    ja short read_err_pop
    mov bp, 2400h                   ; ES:BP = 0060:2400h (scratch)
    call get_dev
    mov ah, 56h
    mov bx, 1024
    mov ch, 03h                     ; N=3 (1024B)
    int 1Bh
    jnc short read_copy
    ; Fallback: try N=1 (256B logical sector)
    mov bp, 2400h
    call get_dev
    mov ah, 56h
    mov bx, 256
    mov ch, 01h                     ; N=1 (256B)
    int 1Bh
    jc short read_err_pop
read_copy:
    mov si, 2400h
    mov di, word ptr ds:[0506h]
    mov cx, 128                     ; copy 256 bytes
    cld
    rep movsw
    pop di
    pop si
    pop dx
    pop cx
    xor ax, ax
    jmp c6_done

read_err_pop:
    pop di
    pop si
    pop dx
    pop cx
read_err:
    mov ah, 36h                     ; Bad track/sector
    jmp c6_done

fn_write_sector:
    ; Select drive AL and write 256B from 0060:[0506h] to CX=cyl, DX=(head<<8)|sec
    push cx
    push dx
    push si
    push di
    mov byte ptr ds:[152Bh], al
    mov byte ptr ds:[3806h], al
    cmp al, 1
    jb short ws_err_pop
    cmp dl, 1
    jb short ws_err_pop
    cmp dl, 16
    ja short ws_err_pop
    mov si, word ptr ds:[0506h]
    mov di, 2400h
    mov cx, 128                     ; copy 256 bytes
    cld
    rep movsw
    pop di
    pop si
    pop dx
    pop cx
    push cx
    push dx
    push si
    push di
    mov bp, 2400h
    call get_dev
    mov ah, 55h                     ; WRITE DATA (MFM + SEEK)
    mov bx, 1024
    mov ch, 03h                     ; N=3 (1024B)
    int 1Bh
    pop di
    pop si
    pop dx
    pop cx
    jc short read_err
    xor ax, ax
    jmp c6_done
ws_err_pop:
    pop di
    pop si
    pop dx
    pop cx
    jmp short read_err

fn_ok:
    xor ax, ax

c6_done:
    pop bp
    pop si
    pop es
    pop ds
    iret

_TEXT ends
end int_c6_entry
