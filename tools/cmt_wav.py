# cmt_wav.py - cassette WAV codec for the test bench.
#
# Copyright (C) 2026 @saitamanistan
#
# Bench-side only: this is NOT part of the ROM.  It turns
# a cassette byte stream (the framed form of
# spec/basic/cassette-load.md) into FSK audio and back,
# standing in for a tape drive while debugging.
#
# The FSK mark/space frequencies are UNVERIFIED bench
# calibration (the spec records them as such), so they
# are required command-line parameters with no defaults:
# choosing them here asserts nothing about genuine
# hardware.  Framing follows the USART line format the
# BIOS side programs: one start bit (0), 8 data bits
# LSB first, one stop bit (1); the line idles at mark.
#
#   cmt_wav.py encode --baud 600 --mark 2400 --space 1200 \
#       stream.bin tape.wav
#   cmt_wav.py decode --baud 600 --mark 2400 --space 1200 \
#       tape.wav stream.bin

import argparse
import math
import struct
import sys
import wave


def encode_bits(data):
    """Bytes to the line bit stream (start, 8 x LSB, stop)."""
    bits = []
    for byte in data:
        bits.append(0)
        for i in range(8):
            bits.append((byte >> i) & 1)
        bits.append(1)
    return bits


def encode_wav(data, baud, mark, space, rate, leader_s, tail_s):
    bits = [1] * int(leader_s * baud) + encode_bits(data) \
        + [1] * int(tail_s * baud)
    spb = rate / baud                     # samples per bit
    phase = 0.0
    frames = bytearray()
    for n, bit in enumerate(bits):
        freq = mark if bit else space
        step = 2.0 * math.pi * freq / rate
        start = int(round(n * spb))
        end = int(round((n + 1) * spb))
        for _ in range(start, end):
            phase += step
            v = int(0.6 * 32767 * math.sin(phase))
            frames += struct.pack("<h", v)
    return bytes(frames)


def _goertzel(samples, freq, rate):
    """Energy of one frequency in a short sample block."""
    k = 2.0 * math.cos(2.0 * math.pi * freq / rate)
    s1 = s2 = 0.0
    for x in samples:
        s0 = x + k * s1 - s2
        s2, s1 = s1, s0
    return s1 * s1 + s2 * s2 - k * s1 * s2


def decode_bits(samples, baud, mark, space, rate):
    spb = rate / baud
    nbits = int(len(samples) / spb)
    bits = []
    for n in range(nbits):
        cell = samples[int(n * spb):int((n + 1) * spb)]
        if not cell:
            break
        em = _goertzel(cell, mark, rate)
        es = _goertzel(cell, space, rate)
        bits.append(1 if em >= es else 0)
    return bits


def bits_to_bytes(bits):
    """Frame the bit stream: scan for a start bit, take
    8 data bits and require the stop bit."""
    out = bytearray()
    i = 0
    while i + 10 <= len(bits):
        if bits[i] != 0:
            i += 1
            continue
        if bits[i + 9] != 1:              # no stop bit: resync
            i += 1
            continue
        byte = 0
        for j in range(8):
            byte |= bits[i + 1 + j] << j
        out.append(byte)
        i += 10
    return bytes(out)


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="cassette WAV codec for the test bench")
    ap.add_argument("mode", choices=("encode", "decode"))
    ap.add_argument("--baud", type=int, required=True,
                    help="600 or 1200 (CAS2:/CAS1: line rate)")
    ap.add_argument("--mark", type=float, required=True,
                    help="FSK mark (1) frequency in Hz - bench "
                         "calibration, no default by design")
    ap.add_argument("--space", type=float, required=True,
                    help="FSK space (0) frequency in Hz - bench "
                         "calibration, no default by design")
    ap.add_argument("--rate", type=int, default=44100,
                    help="WAV sample rate (default 44100)")
    ap.add_argument("--leader", type=float, default=0.5,
                    help="encode: seconds of mark leader "
                         "(default 0.5)")
    ap.add_argument("--tail", type=float, default=0.1,
                    help="encode: seconds of mark tail "
                         "(default 0.1)")
    ap.add_argument("src")
    ap.add_argument("dst")
    a = ap.parse_args(argv)
    if a.baud not in (600, 1200):
        ap.error("--baud must be 600 or 1200")

    if a.mode == "encode":
        data = open(a.src, "rb").read()
        pcm = encode_wav(data, a.baud, a.mark, a.space,
                         a.rate, a.leader, a.tail)
        with wave.open(a.dst, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(a.rate)
            w.writeframes(pcm)
        print("encoded %d bytes -> %s (%.2f s)"
              % (len(data), a.dst, len(pcm) / 2 / a.rate))
    else:
        with wave.open(a.src, "rb") as w:
            if w.getnchannels() != 1 or w.getsampwidth() != 2:
                ap.error("need mono 16-bit WAV")
            rate = w.getframerate()
            raw = w.readframes(w.getnframes())
        samples = [v / 32768.0
                   for v in struct.unpack("<%dh" % (len(raw) // 2), raw)]
        bits = decode_bits(samples, a.baud, a.mark, a.space, rate)
        data = bits_to_bytes(bits)
        open(a.dst, "wb").write(data)
        print("decoded %s -> %d bytes" % (a.src, len(data)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
