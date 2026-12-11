# Reference BASIC startup probe

Status: BASIC prompt not reached; this is a harness finding, not a
BASIC output mismatch.

- Instruction budget: 3000000
- Last CPU location: F800:58C0
- Most-read ports: 0060h (993551), 00A9h (12), 0439h (4), 09A8h (4), 8E1Eh (3), 0CA0h (2), 18F2h (2), 0035h (1)
- Repeated port values: 0060h=04h (993551), 00A9h=FFh (12), 0439h=FFh (4), 09A8h=00h (4), 8E1Eh=FFh (3), 0CA0h=FFh (2), 18F2h=FFh (2), 0035h=FFh (1)
- Visible text: '                                                                                                                                                                                                                                                                                                                                '

The probe's current display stubs return fixed FIFO-empty status.
See `spec/bios/boot-sequence.md`, section II-C, for observed wait
locations and the next device-model questions.
