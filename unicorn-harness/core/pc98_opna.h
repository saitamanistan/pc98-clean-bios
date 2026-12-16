#ifndef PC98_OPNA_H
#define PC98_OPNA_H
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif

typedef struct pc98_opna pc98_opna_t;
pc98_opna_t *opna_create(void);
void opna_destroy(pc98_opna_t *opna);
void opna_reset(pc98_opna_t *opna);
uint8_t opna_read(pc98_opna_t *opna, unsigned offset);
void opna_write(pc98_opna_t *opna, unsigned offset, uint8_t value);
void opna_advance(pc98_opna_t *opna);
int opna_irq(const pc98_opna_t *opna);
size_t opna_read_pcm(pc98_opna_t *opna, int16_t *pcm, size_t frames);
void opna_set_mix(pc98_opna_t *opna, int fm_percent, int ssg_percent);
void opna_ssg_debug(const pc98_opna_t *opna, uint8_t out[14]);
void opna_debug(const pc98_opna_t *opna, uint8_t out[24]);

#ifdef __cplusplus
}
#endif
#endif
