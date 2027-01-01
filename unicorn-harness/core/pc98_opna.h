#ifndef PC98_OPNA_H
#define PC98_OPNA_H
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif

typedef struct pc98_opna pc98_opna_t;
pc98_opna_t *opna_create(void);
void *opna_debug_save(pc98_opna_t *opna);
void opna_debug_restore(pc98_opna_t *opna, void *state);
void opna_debug_free(void *state);
void opna_destroy(pc98_opna_t *opna);
void opna_reset(pc98_opna_t *opna);
uint8_t opna_read(pc98_opna_t *opna, unsigned offset);
void opna_write(pc98_opna_t *opna, unsigned offset, uint8_t value);
uint8_t opna_pcm86_read(pc98_opna_t *opna, uint32_t port);
void opna_pcm86_write(pc98_opna_t *opna, uint32_t port, uint8_t value);
void opna_advance(pc98_opna_t *opna);
int opna_irq(const pc98_opna_t *opna);
size_t opna_read_pcm(pc98_opna_t *opna, int16_t *pcm, size_t frames);
void opna_set_mix(pc98_opna_t *opna, int fm_percent, int ssg_percent);
int opna_load_rhythm_rom(pc98_opna_t *opna, const uint8_t *data, size_t len);
void opna_ssg_debug(const pc98_opna_t *opna, uint8_t out[14]);
void opna_adpcm_debug(const pc98_opna_t *opna, uint8_t out[8]);
void opna_rhythm_debug(pc98_opna_t *opna, uint8_t out[8]);
void opna_pcm86_debug(pc98_opna_t *opna, uint8_t out[8]);
void opna_debug(const pc98_opna_t *opna, uint8_t out[24]);

#ifdef __cplusplus
}
#endif
#endif
