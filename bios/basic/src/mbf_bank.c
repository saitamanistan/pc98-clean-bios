/* Copyright (C) 2026 @saitamanistan
   SPDX-License-Identifier: GPL-2.0-or-later */
/* Resident entry points for the MBF library in bank 2. */
#include "basic_internal.h"
#include "cold_using.h"
#include "mdl.h"

uint8_t mbf_overflow_flag;

static void mbf_call(int service, struct BasicMbfRequest *request)
{
    mdl_bank_call(service, (void __far *)basic_near_far(request));
    mbf_overflow_flag |= request->overflow;
}

#define MBF_BINARY(name, service, operand_type, member, return_type, result) \
    return_type name(operand_type left, operand_type right) \
    { \
        struct BasicMbfRequest request; \
        request.left.member = left; \
        request.right.member = right; \
        mbf_call(service, &request); \
        return request.left.result; \
    }

#define MBF_UNARY(name, service, operand_type, member, return_type, result) \
    return_type name(operand_type value) \
    { \
        struct BasicMbfRequest request; \
        request.left.member = value; \
        mbf_call(service, &request); \
        return request.left.result; \
    }

static mbf32_t mbf32_bin_call(mbf32_t left, mbf32_t right, int service)
{
    struct BasicMbfRequest request;
    request.left.narrow = left;
    request.right.narrow = right;
    mbf_call(service, &request);
    return request.left.narrow;
}

static mbf64_t mbf64_bin_call(mbf64_t left, mbf64_t right, int service)
{
    struct BasicMbfRequest request;
    request.left.wide = left;
    request.right.wide = right;
    mbf_call(service, &request);
    return request.left.wide;
}

/* mbf32_cmp, mbf32_from_i32, and mbf32_to_i32 are in resident 8086 ASM (mbf32_fast.asm). */
mbf32_t mbf32_add(mbf32_t a, mbf32_t b) { return mbf32_bin_call(a, b, BASIC_NUM_SVC_MBF32_ADD); }
mbf32_t mbf32_sub(mbf32_t a, mbf32_t b) { return mbf32_bin_call(a, b, BASIC_NUM_SVC_MBF32_SUB); }
mbf32_t mbf32_mul(mbf32_t a, mbf32_t b) { return mbf32_bin_call(a, b, BASIC_NUM_SVC_MBF32_MUL); }
mbf32_t mbf32_div(mbf32_t a, mbf32_t b) { return mbf32_bin_call(a, b, BASIC_NUM_SVC_MBF32_DIV); }
MBF_UNARY(mbf32_from_u32, BASIC_NUM_SVC_MBF32_FROM_U32, uint32_t, narrow, mbf32_t, narrow)
MBF_UNARY(mbf32_to_u32, BASIC_NUM_SVC_MBF32_TO_U32, mbf32_t, narrow, uint32_t, narrow)

mbf64_t mbf64_add(mbf64_t a, mbf64_t b) { return mbf64_bin_call(a, b, BASIC_NUM_SVC_MBF64_ADD); }
mbf64_t mbf64_sub(mbf64_t a, mbf64_t b) { return mbf64_bin_call(a, b, BASIC_NUM_SVC_MBF64_SUB); }
mbf64_t mbf64_mul(mbf64_t a, mbf64_t b) { return mbf64_bin_call(a, b, BASIC_NUM_SVC_MBF64_MUL); }
mbf64_t mbf64_div(mbf64_t a, mbf64_t b) { return mbf64_bin_call(a, b, BASIC_NUM_SVC_MBF64_DIV); }
MBF_BINARY(mbf64_cmp, BASIC_NUM_SVC_MBF64_CMP, mbf64_t, wide, int, comparison)
MBF_UNARY(mbf64_from_mbf32, BASIC_NUM_SVC_MBF64_FROM_MBF32, mbf32_t, narrow, mbf64_t, wide)
MBF_UNARY(mbf64_to_mbf32, BASIC_NUM_SVC_MBF64_TO_MBF32, mbf64_t, wide, mbf32_t, narrow)
MBF_UNARY(mbf64_from_i32, BASIC_NUM_SVC_MBF64_FROM_I32, int32_t, signed32, mbf64_t, wide)
MBF_UNARY(mbf64_from_u32, BASIC_NUM_SVC_MBF64_FROM_U32, uint32_t, narrow, mbf64_t, wide)
MBF_UNARY(mbf64_to_i32, BASIC_NUM_SVC_MBF64_TO_I32, mbf64_t, wide, int32_t, signed32)
MBF_UNARY(mbf64_to_u32, BASIC_NUM_SVC_MBF64_TO_U32, mbf64_t, wide, uint32_t, narrow)
