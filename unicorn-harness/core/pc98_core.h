/* Copyright (C) 2026 @saitamanistan
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Unified PC-98 Unicorn machine core (memory, A20, PIT/PIC/IRQ0, DMAC, FDC,
 * CMT, IDE, PP1284, CG window, calendar, keyboard/COM, and GRCG/GDC gfx).
 */
#ifndef PC98_CORE_H
#define PC98_CORE_H

#include <stdint.h>
#include <stddef.h>
#include <stdio.h>

#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <stdlib.h>

/* Windows fopen() interprets its byte path in the ANSI code page, while
 * Python callers (back_console.py, back_console MCP) pass UTF-8.  Convert
 * UTF-8 to UTF-16 and use _wfopen() so Japanese/spaced paths work on any
 * Windows locale.  Invalid UTF-8 falls back to the legacy ANSI path. */
static inline FILE *pc98_fopen_utf8(const char *path, const char *mode)
{
    int wn, mn;
    wchar_t *wpath;
    wchar_t wmode[16];
    FILE *fp;
    if (!path || !mode)
        return NULL;
    wn = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, path, -1, NULL, 0);
    mn = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, mode, -1, wmode,
                             (int)(sizeof(wmode) / sizeof(wmode[0])));
    if (wn <= 0 || mn <= 0)
        return fopen(path, mode);
    wpath = malloc((size_t)wn * sizeof(wchar_t));
    if (!wpath)
        return NULL;
    if (MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, path, -1, wpath, wn) <= 0) {
        free(wpath);
        return NULL;
    }
    fp = _wfopen(wpath, wmode);
    free(wpath);
    return fp;
}
#else
static inline FILE *pc98_fopen_utf8(const char *path, const char *mode)
{
    return fopen(path, mode);
}
#endif

#ifdef __cplusplus
extern "C" {
#endif

typedef struct pc98_machine pc98_machine_t;

typedef int (*pc98_port_in_cb)(void *user_data, uint32_t port, int size,
                               uint32_t *out_val);
typedef int (*pc98_port_out_cb)(void *user_data, uint32_t port, int size,
                                uint32_t val);

typedef struct {
    uint32_t ext_mib;          /* 0 = no extended RAM; >0 = N MiB above 1 MiB */
    int a20_enabled;           /* 1 = model A20 gate/wrap at 100000h-10FFFFh */
    int gdc_vsync;             /* 1 = toggle GDC status bit 5 every N reads */
    int gdc_vsync_period;      /* reads per VSYNC half-period (default 200) */
    int timer_irq;             /* 1 = instruction-counted PIT/PIC IRQ0, 2 = realtime */
    uint32_t timer_cpu_hz;     /* virtual CPU clock for PIT (default 8000000) */
    int ide_present;           /* 1 = primary-master ATA PIO stub present */
    int pp1284_present;        /* 1 = IEEE 1284 parallel block present */
    int prt_ready;             /* 1 = Centronics printer ready (default 1) */
    int gfx_enabled;           /* 1 = attach GRCG/GDC/palette hooks */
    int log_ports;             /* 1 = record IN/OUT into port_log */
    uint32_t fd_drives_mask;   /* bitmask of attached FD units (default 0x1) */
    int machine_model;         /* 0=PC-9801 (8-color/200-line), 1=PC-9821 (16-color), 2=PC-9821 (256-color PEGC); default 2 */
} pc98_config_t;

typedef struct {
    uint16_t port;
    uint16_t value;
    uint8_t is_out;
    uint8_t pad;
} pc98_port_log_entry_t;

typedef struct {
    uint8_t stage;
    uint8_t base;
    uint8_t icw3;
    uint8_t icw4;
    uint8_t mask;
    uint8_t has_base;
    uint8_t has_icw3;
    uint8_t has_icw4;
    uint8_t has_mask;
} pc98_pic_state_t;

/* Default config helper */
void pc98_config_default(pc98_config_t *cfg);

/* Lifecycle: attach to existing uc_engine* or create standalone uc_engine* */
pc98_machine_t *pc98_attach(void *uc_engine_handle, const pc98_config_t *cfg);
pc98_machine_t *pc98_create_standalone(const pc98_config_t *cfg);
void pc98_destroy(pc98_machine_t *m);
void *pc98_uc(pc98_machine_t *m);
void *pc98_gfx(pc98_machine_t *m);

/* Optional external port override callbacks (used for custom Python mocks) */
void pc98_set_port_callbacks(pc98_machine_t *m, pc98_port_in_cb in_cb,
                             pc98_port_out_cb out_cb, void *user_data);

/* ROM / font / media loading */
int pc98_load_bank(pc98_machine_t *m, int bank_idx, const uint8_t *data,
                   uint32_t len);
void pc98_set_window(pc98_machine_t *m, int bank_idx);
int pc98_get_window(const pc98_machine_t *m);
int pc98_load_ide_rom(pc98_machine_t *m, const uint8_t *data, uint32_t len);
int pc98_load_sasi_rom(pc98_machine_t *m, const uint8_t *data, uint32_t len);
int pc98_load_font(pc98_machine_t *m, const uint8_t *data, uint32_t len);

/* FD media: raw image via BPB, or individual sectors */
void pc98_fdc_clear_media(pc98_machine_t *m);
void pc98_fdc_clear_media_drive(pc98_machine_t *m, int drive_id);
int pc98_fdc_load_raw(pc98_machine_t *m, const uint8_t *data, uint32_t len,
                      uint16_t *out_bps, uint8_t *out_spt, uint8_t *out_heads,
                      uint16_t *out_cyls);
int pc98_fdc_load_fdi(pc98_machine_t *m, const uint8_t *data, uint32_t len);
int pc98_fdc_load_d88(pc98_machine_t *m, const uint8_t *data, uint32_t len);
int pc98_fdc_load_nfd(pc98_machine_t *m, const uint8_t *data, uint32_t len);
int pc98_fdc_load_file(pc98_machine_t *m, const char *path);
int pc98_fdc_load_file_drive(pc98_machine_t *m, int drive_id,
                             const char *path);
int pc98_ide_load_file(pc98_machine_t *m, const char *path);
int pc98_sasi_load_file(pc98_machine_t *m, const char *path);
int pc98_fdc_set_sector(pc98_machine_t *m, uint8_t c, uint8_t h, uint8_t r,
                        const uint8_t *data, uint32_t len);
int pc98_fdc_get_sector(const pc98_machine_t *m, uint8_t c, uint8_t h,
                        uint8_t r, uint8_t *out, uint32_t cap);
void pc98_fdc_set_default_n(pc98_machine_t *m, uint8_t n);
void pc98_fdc_set_drives_mask(pc98_machine_t *m, uint32_t mask);
uint32_t pc98_fdc_get_drives_mask(const pc98_machine_t *m);
void pc98_fdc_set_write_protect(pc98_machine_t *m, int wp);
int pc98_fdc_get_write_protect(const pc98_machine_t *m);
int pc98_fdc_is_dirty(const pc98_machine_t *m);
int pc98_fdc_save_file(pc98_machine_t *m, const char *path_or_null);
int pc98_fdc_save_file_drive(pc98_machine_t *m, int drive_id,
                             const char *path_or_null);
void pc98_fdc_set_write_protect_drive(pc98_machine_t *m, int drive_id, int wp);
int pc98_fdc_get_write_protect_drive(const pc98_machine_t *m, int drive_id);
int pc98_fdc_is_dirty_drive(const pc98_machine_t *m, int drive_id);
void pc98_set_fdd_latency(pc98_machine_t *m, int enabled);
int pc98_get_fdd_latency(const pc98_machine_t *m);

/* CMT / Keyboard / COM1 / Printer / Calendar */
void pc98_cmt_set_stream(pc98_machine_t *m, const uint8_t *data, uint32_t len);
uint32_t pc98_cmt_get_tx(const pc98_machine_t *m, uint8_t *out, uint32_t cap);
uint32_t pc98_cmt_get_latches(const pc98_machine_t *m, uint8_t *out,
                              uint32_t cap);
void pc98_kbd_push(pc98_machine_t *m, const uint8_t *data, uint32_t len);
void pc98_kbd_clear(pc98_machine_t *m);
uint32_t pc98_kbd_len(const pc98_machine_t *m);
uint32_t pc98_kbd_peek(const pc98_machine_t *m, uint8_t *out, uint32_t cap);
void pc98_kbd_get_state(const pc98_machine_t *m, uint8_t *out_repeat_cfg,
                        uint8_t *out_leds);
void pc98_com_push(pc98_machine_t *m, const uint8_t *data, uint32_t len);
void pc98_com_clear(pc98_machine_t *m);
uint32_t pc98_prt_get_data(const pc98_machine_t *m, uint8_t *out, uint32_t cap);
void pc98_prt_set_ready(pc98_machine_t *m, int ready);
void pc98_set_cal_time(pc98_machine_t *m, const uint8_t time7[7]);
void pc98_set_cal_mode(pc98_machine_t *m, uint8_t mode);
uint8_t pc98_get_cal_mode(const pc98_machine_t *m);

/* A20 & Memory helpers */
void pc98_set_a20(pc98_machine_t *m, int enable);
int pc98_get_a20(const pc98_machine_t *m);
int pc98_mem_read(pc98_machine_t *m, uint32_t phys, uint8_t *out, uint32_t len);
int pc98_mem_write(pc98_machine_t *m, uint32_t phys, const uint8_t *data,
                   uint32_t len);
int pc98_reg_read(pc98_machine_t *m, int reg_id, uint32_t *out);
int pc98_reg_write(pc98_machine_t *m, int reg_id, uint32_t val);

/* Stop addresses & magic stop */
void pc98_set_stop_addrs(pc98_machine_t *m, const uint32_t *addrs, uint32_t count);
void pc98_set_magic_stop(pc98_machine_t *m, int enable, uint32_t phys_addr);
int pc98_was_stopped(const pc98_machine_t *m);
uint32_t pc98_stopped_addr(const pc98_machine_t *m);
int pc98_stopped_magic(const pc98_machine_t *m);

/* Execution */
void pc98_run(pc98_machine_t *m, uint16_t cs, uint16_t ip, uint64_t budget);
void pc98_invoke(pc98_machine_t *m, uint16_t seg, uint16_t off, uint64_t budget);
void pc98_raise_int(pc98_machine_t *m, uint8_t intno);

/* Port I/O & Inspection */
uint32_t pc98_port_in(pc98_machine_t *m, uint32_t port, int size);
void pc98_port_out(pc98_machine_t *m, uint32_t port, uint32_t val, int size);
uint32_t pc98_port_log_len(const pc98_machine_t *m);
uint32_t pc98_port_log_copy(const pc98_machine_t *m,
                            pc98_port_log_entry_t *out, uint32_t cap);
void pc98_port_log_clear(pc98_machine_t *m);
void pc98_get_pic(const pc98_machine_t *m, int which, pc98_pic_state_t *out);
uint64_t pc98_get_timer_ticks(const pc98_machine_t *m);
int pc98_get_irq0_pending(const pc98_machine_t *m);
int pc98_get_irq0_in_service(const pc98_machine_t *m);
uint32_t pc98_get_pit_divisor(const pc98_machine_t *m);
uint8_t pc98_get_mode1(const pc98_machine_t *m, int idx);
void pc98_dmac_reset(pc98_machine_t *m);
uint8_t pc98_dmac_get_mask(const pc98_machine_t *m);
void pc98_dmac_get_chan(const pc98_machine_t *m, int idx, uint16_t *base_addr,
                        uint16_t *base_count, uint32_t *now_count,
                        uint8_t *mode, uint8_t *page, uint8_t *bank_wrap);
void pc98_mouseif_move(pc98_machine_t *m, int dx, int dy, int buttons);
uint8_t pc98_cmt_latch_lo(const pc98_machine_t *m);

/* Text VRAM helper: writes 2000 ASCII chars (80x25) + NUL into out (cap >= 2001) */
uint32_t pc98_render_tvram_ascii(pc98_machine_t *m, char *out, uint32_t cap);

/* BASIC CPU harness helpers (UC_HOOK_INTR with INT A8h GCIRCLE, OUT_LEN stop) */
int pc98_basic_attach_intr(void *uc_engine_handle);
int pc98_basic_set_out_stop(void *uc_engine_handle, uint32_t out_len_phys,
                            uint16_t target_len);

/* Reusable BASIC CPU harness context (maps 1.5 MiB + ROM/font once) */
typedef struct pc98_basic_ctx pc98_basic_ctx_t;

typedef struct {
    const uint8_t *image;
    uint32_t image_len;
    uint32_t entry_off;
    uint32_t halt_off;
    uint32_t break_at;
    uint64_t count;
    const uint8_t *keys;
    uint32_t keys_len;
    int has_keys;
    const uint8_t *serial_in;
    uint32_t serial_in_len;
    int has_serial_in;
    const uint32_t *patch_addrs;
    const uint8_t *patch_vals;
    uint32_t n_patches;
    int capture_vram;
} pc98_basic_run_req_t;

typedef struct {
    uint8_t *out_buf;
    uint32_t out_cap;
    uint32_t out_len;
    uint8_t *ser_buf;
    uint32_t ser_cap;
    uint32_t ser_len;
    uint8_t *vram_buf;   /* optional 0x20000 bytes */
    uint8_t c0002;
    uint16_t regs[8];    /* AX, BX, CX, DX, SI, DI, BP, IP */
    int has_break;
    int halted;
} pc98_basic_run_res_t;

pc98_basic_ctx_t *pc98_basic_ctx_create(void);
void pc98_basic_ctx_destroy(pc98_basic_ctx_t *ctx);
int pc98_basic_ctx_write_rom(pc98_basic_ctx_t *ctx, uint32_t phys,
                             const uint8_t *data, uint32_t len);
int pc98_basic_ctx_run(pc98_basic_ctx_t *ctx, const pc98_basic_run_req_t *req,
                       pc98_basic_run_res_t *res);

/* Fork-safe machine snapshot (no uc_engine* inside) for skipping repeated POST */
typedef struct pc98_snapshot pc98_snapshot_t;
pc98_snapshot_t *pc98_snapshot_capture(pc98_machine_t *m);
int pc98_snapshot_restore(pc98_machine_t *m, const pc98_snapshot_t *snap);
void pc98_snapshot_free(pc98_snapshot_t *snap);

/* ---- GUI Back Console & Debugger ABI (#43) ---- */
typedef struct {
    uint16_t ax, bx, cx, dx;
    uint16_t si, di, bp, sp;
    uint16_t cs, ds, es, ss;
    uint16_t ip, flags;
} pc98_regs_t;

typedef enum {
    PC98_STOP_NONE = 0,
    PC98_STOP_STEP = 1,
    PC98_STOP_EXEC_BP = 2,
    PC98_STOP_IO_BP = 3,
    PC98_STOP_MAGIC = 4,
    PC98_STOP_USER = 5,
    PC98_STOP_MEM_WP = 6,
    PC98_STOP_CPU_ERROR = 7,
    PC98_STOP_DISK_ERROR = 8
} pc98_stop_reason_t;

typedef struct {
    uint32_t phys_addr;
    uint32_t value;
    uint16_t cs;
    uint16_t ip;
    uint8_t size;
    uint8_t pad[3];
} pc98_wp_hit_t;

typedef struct {
    uint16_t cs, ip;
    uint16_t ax, bx, cx, dx;
    uint16_t ss, sp;
} pc98_trace_entry_t;

typedef struct {
    uint32_t cr0;
    uint32_t cr3;
    uint32_t eflags;
    uint32_t cr2;
    uint16_t cs;
    uint16_t ip;
    uint8_t is_v86;
    uint8_t is_pm;
    uint8_t paging;
    uint8_t pad;
} pc98_mode_t;

typedef struct {
    uint64_t ticks;
    uint16_t cs, ip;
    uint16_t ax, bx, cx, dx;
    uint8_t intno;
    uint8_t pad[3];
    uint32_t cr2;
} pc98_int_log_entry_t;

typedef struct {
    uint32_t reason;
    uint32_t phys_addr;
    uint16_t port;
    uint16_t value;
    uint8_t is_out;
    uint8_t pad[3];
} pc98_stop_info_t;

typedef struct {
    uint64_t fdd1;
    uint64_t fdd2;
    uint64_t hdd;
    uint64_t cmt;
    uint64_t com_tx;
    uint64_t com_rx;
    uint64_t fm_opna;
    uint64_t kbd;
    uint64_t fixups;
    uint64_t irq0;
    uint64_t irq1;
    uint64_t clear_excp;
} pc98_access_counters_t;

typedef struct {
    uint64_t ticks;
    uint8_t byte;
    uint8_t is_tx;
    uint8_t pad[6];
} pc98_serial_event_t;

typedef struct {
    uint8_t mode_68;
    uint8_t mode_6a;
    uint8_t grcg_mode;
    uint8_t disp_bank;
    uint8_t draw_bank;
    uint8_t wa_crt_mode;   /* 0x053C */
    uint8_t wa_prxcrt;     /* 0x054C */
    uint8_t wa_prxdupd;    /* 0x054D */
    uint8_t is_200;        /* 1 = 200-line mode, 0 = 400-line */
} pc98_crt_info_t;

/* Execution, stepping, and reset */
void pc98_stop_emu(pc98_machine_t *m);
void pc98_run_continue(pc98_machine_t *m, uint64_t budget);
int pc98_step_into(pc98_machine_t *m);
int pc98_step_over(pc98_machine_t *m, uint32_t next_phys, uint64_t budget);
void pc98_reset_cpu(pc98_machine_t *m);
int pc98_get_regs(pc98_machine_t *m, pc98_regs_t *out);

/* CPU mode and paging-aware memory access */
void pc98_get_mode(pc98_machine_t *m, pc98_mode_t *out);
int pc98_mem_read_linear(pc98_machine_t *m, uint32_t linear, uint8_t *buf,
                         uint32_t len);

/* Rolling debugger history. Call under the emulation lock. */
enum { DBG_INT = 1, DBG_IN, DBG_OUT, DBG_CODE, DBG_WRITE, DBG_ERROR, DBG_FDC, DBG_IDE, DBG_READ, DBG_GAP };
typedef struct {
    uint64_t seq, ticks;
    uint32_t kind, address, value, size, aux;
    pc98_regs_t regs;
} pc98_debug_event_t;
/* detail: -1 suspend, 0 lightweight, 1 instruction/write hooks. */
int pc98_debug_config(pc98_machine_t *m, int detail, int clear);
int pc98_debug_blocks(pc98_machine_t *m, uint32_t *out, unsigned cap);
int pc98_debug_read(pc98_machine_t *m, pc98_debug_event_t *out, unsigned cap);
int pc98_debug_slot(pc98_machine_t *m, unsigned slot, int save);
/* disk: -1 disarm, 0 start without disk trap, 1 start with disk trap. */
void pc98_debug_trap(pc98_machine_t *m, int disk);

/* Execution & I/O breakpoints */
int pc98_bp_add(pc98_machine_t *m, uint32_t phys_addr);
int pc98_bp_remove(pc98_machine_t *m, uint32_t phys_addr);
void pc98_bp_clear(pc98_machine_t *m);
int pc98_io_bp_add(pc98_machine_t *m, uint16_t port_start, uint16_t port_end,
                   uint8_t dir_mask, uint16_t value, uint16_t value_mask);
int pc98_io_bp_remove(pc98_machine_t *m, int bp_id);
void pc98_io_bp_clear(pc98_machine_t *m);
void pc98_last_stop_reason(const pc98_machine_t *m, pc98_stop_info_t *out);

/* Memory write watchpoints & on-demand trace/INT ring buffers (#59) */
int pc98_wp_add(pc98_machine_t *m, uint32_t phys_start, uint32_t phys_end);
int pc98_wp_remove(pc98_machine_t *m, int wp_id);
void pc98_wp_clear(pc98_machine_t *m);
void pc98_wp_last_hit(const pc98_machine_t *m, pc98_wp_hit_t *out);
void pc98_trace_enable(pc98_machine_t *m, int enable);
void pc98_trace_stop_cs(pc98_machine_t *m, int cs);
void pc98_trace_stop_ip(pc98_machine_t *m, int ip);
void pc98_trace_stop_sp(pc98_machine_t *m, int sp);
void pc98_trace_clear(pc98_machine_t *m);
uint32_t pc98_trace_read(const pc98_machine_t *m, pc98_trace_entry_t *out,
                         uint32_t cap);
uint32_t pc98_int_log_read(const pc98_machine_t *m, pc98_int_log_entry_t *out,
                           uint32_t cap);

/* Access counters, COM1 dump, zero-hook heatmap, media swap, key inject */
void pc98_get_access_counters(const pc98_machine_t *m,
                              pc98_access_counters_t *out);
/* 4 GDC fields, 16 PRAM bytes, 4 digital registers, 16 RGB triples. */
int pc98_enable_opna(pc98_machine_t *m);
/* Interleaved signed 16-bit stereo frames at 48 kHz. */
size_t pc98_read_opna_pcm(pc98_machine_t *m, int16_t *pcm, size_t frames);
void pc98_set_opna_mix(pc98_machine_t *m, int fm_percent, int ssg_percent);
/* GDC clock override: -1 = auto (guest 6Ah writes), 0..3 = forced.
   The override survives gfx_reset; it is a harness-side display
   setting, not guest state. pc98_get_gdc_clock returns the
   effective clock (the override when set, else the guest value). */
void pc98_set_gdc_clock_override(pc98_machine_t *m, int v);
int pc98_get_gdc_clock_override(const pc98_machine_t *m);
void pc98_set_machine_model(pc98_machine_t *m, int model);
int pc98_get_machine_model(const pc98_machine_t *m);
void pc98_set_dipsw(pc98_machine_t *m, const uint8_t dipsw[3]);
void pc98_get_dipsw(const pc98_machine_t *m, uint8_t out[3]);

/* MPU-401 (PC-98 E0D0h/E0D2h) MIDI output ring buffer */
void pc98_set_midi_enabled(pc98_machine_t *m, int enabled);
int pc98_get_midi_enabled(const pc98_machine_t *m);
uint32_t pc98_read_midi_tx(pc98_machine_t *m, uint8_t *out, uint32_t cap);

/* Sound Blaster 16 (PC-98 CT2720: 20D2h..2FD2h + SB16 MPU-401 80D2h/81D2h) */
void pc98_set_sb16_enabled(pc98_machine_t *m, int enabled);
int pc98_get_sb16_enabled(const pc98_machine_t *m);
void pc98_get_sb16_debug(const pc98_machine_t *m, uint8_t out[72]);
/* Bus mouse IRQ rate cap (120, 60, 30, or 15 Hz; 0 = 120 Hz default) */
void pc98_set_mouse_irq_rate(pc98_machine_t *m, int hz);
int pc98_get_mouse_irq_rate(const pc98_machine_t *m);
void pc98_set_memsw(pc98_machine_t *m, const uint8_t memsw[8]);
void pc98_get_memsw(const pc98_machine_t *m, uint8_t out[8]);
int pc98_get_gdc_clock(const pc98_machine_t *m);
int pc98_load_opna_rhythm_rom(pc98_machine_t *m, const uint8_t *data, uint32_t len);
void pc98_get_opna_ssg_debug(const pc98_machine_t *m, uint8_t out[14]);
void pc98_get_opna_adpcm_debug(const pc98_machine_t *m, uint8_t out[8]);
void pc98_get_opna_rhythm_debug(pc98_machine_t *m, uint8_t out[8]);
void pc98_get_opna_pcm86_debug(pc98_machine_t *m, uint8_t out[8]);
void pc98_get_opna_debug(const pc98_machine_t *m, uint8_t out[24]);
unsigned pc98_debug_flags(const pc98_machine_t *m);
void pc98_get_gdc_debug(const pc98_machine_t *m, uint8_t out[72]);
int pc98_get_pegc_state(const pc98_machine_t *m, uint8_t out[768]);
void pc98_get_crt_info(const pc98_machine_t *m, pc98_crt_info_t *out);
void pc98_serial_dump_enable(pc98_machine_t *m, int enable);
uint32_t pc98_serial_dump_read(pc98_machine_t *m, pc98_serial_event_t *out,
                               uint32_t cap);
uint32_t pc98_heatmap_diff(pc98_machine_t *m, uint8_t *shadow_1mib,
                           uint8_t *out_dirty_256);
typedef struct {
    uint32_t phys_addr;
    uint8_t old_val;
    uint8_t new_val;
    uint8_t pad[2];
} pc98_mem_change_t;
uint32_t pc98_heatmap_diff_events(pc98_machine_t *m, uint8_t *shadow_1mib,
                                  uint8_t *out_dirty_256,
                                  pc98_mem_change_t *out_changes,
                                  uint32_t max_changes);
uint32_t pc98_io_map_drain(pc98_machine_t *m, uint8_t *out_rw_256,
                           uint8_t *out_val_256);
uint32_t pc98_render_frame_rgb24(pc98_machine_t *m, uint8_t *out_rgb24,
                                 uint32_t cap, int layer_mode);
int pc98_swap_media(pc98_machine_t *m, int drive_id, const char *path_or_null);
void pc98_inject_key(pc98_machine_t *m, uint8_t scancode, int is_break);
void pc98_emu_lock(pc98_machine_t *m);
void pc98_emu_unlock(pc98_machine_t *m);
void pc98_worker_set_running(pc98_machine_t *m, int running, uint64_t ips_limit);
int pc98_worker_take_stop(pc98_machine_t *m, pc98_stop_info_t *out);

#ifdef __cplusplus
}
#endif

#endif /* PC98_CORE_H */
