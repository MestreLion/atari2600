#!/usr/bin/env python3
# This file is part of Atari2600, see <https://github.com/MestreLion/atari2600>
# Copyright (C) 2027 Rodrigo Silva (MestreLion) <linux@rodrigosilva.com>
# License: GPLv3 or later, at your choice. See <http://www.gnu.org/licenses/gpl>
# /// script
# # https://packaging.python.org/en/latest/specifications/inline-script-metadata/
# requires-python = ">=3.12"
# dependencies = [
#   "pygame-ce",
# ]
# ///
"""
Simple Atari 2600 Emulator
"""
import argparse
import array
import logging
import sys
import time
from typing import Callable, Protocol, Sequence

logger = logging.getLogger(__name__)

##########################################################################################
# Constants

# NTSC specs, in scanlines
TOTAL_SCANLINES = 262  # Per frame, simplified
VERTICAL_SYNC   =   3  # Standard required by NTSC/PAL. Time to signal frame end, in scanlines
VERTICAL_BLANK  =  37  # Convention. Time from VSYNC to top of screen, in scanlines
GAME_HEIGHT     = 192  # Recommendation. Safe number of scanlines all TVs can handle
# PAL
# TOTAL_SCANLINES = 312
# VERTICAL_SYNC   =   3
# VERTICAL_BLANK  =  45
# GAME_HEIGHT     = 228

# TIA / CRT
BLANK_LINES = VERTICAL_SYNC + VERTICAL_BLANK  # 40, Time from frame end to visible frame start
SCANLINES = BLANK_LINES + GAME_HEIGHT  # 232. Scanlines before overscan
SCANLINE_TICKS = 228  # Hardwired in TIA, "color" clock cycles per line, both NTSC and PAL
HORIZONTAL_BLANK = 68  # Color cycles between each scanline. Actual draw can be delayed
GAME_WIDTH = SCANLINE_TICKS - HORIZONTAL_BLANK  # 160, visible pixels
GAME_AREA = (GAME_WIDTH, GAME_HEIGHT)  # (160, 192)
GAME_PIXELS = GAME_AREA[0] * GAME_AREA[1]  # 30720 visible pixels
OVERSCAN = max(0, TOTAL_SCANLINES - SCANLINES)  # 30 NTSC, 36 PAL. Safe for logic, not display
MAX_SCANLINES = TOTAL_SCANLINES + 100  # 362. CRT forced VSYNC, arbitrary. 342 in Stella
BEAM_RESET_IDX = -BLANK_LINES * GAME_WIDTH  # -6400. Pixel offset at vertical beam retrace
PIXEL_SIZE = 4  # Byte length of each pixel and palette entry
FRAMEBUFFER_SIZE = GAME_PIXELS * PIXEL_SIZE  # 92160 bytes when packed

# General bitwise
BYTE_BITS = 8
BYTE_SIZE = 1 << BYTE_BITS  # 256 (0x100)
BYTE_MASK = BYTE_SIZE - 1  # 0xFF (0b1111_1111, 255)
SIGN_BIT  = 1 << (BYTE_BITS - 1)  # 0x80 (Bit 7: 0b1000_0000, 128)

# 6507 CPU
OPCODES_COUNT = 256  # 151 official + 105 undocumented "illegal", some used in games
ADDRESS_BITS  = 16  # Both 6502 and 6507 have 16-bit addressing
ADDRESS_PINS  = 13  # 6507 has only 13 address bus pins (8K addresses), from 16 on 6502
ADDRESS_MASK  = (1 << ADDRESS_BITS) - 1  # 0xFFFF, 64K-1 for 16-bit PC and address bus on 6502
PAGE_SIZE     = BYTE_SIZE  # 0x100, 256-byte pages: Zero Page, Stack, etc.
ZEROPAGE_MASK = PAGE_SIZE - 1  # 0xFF, wraps addresses within page 0, $0000-$00FF.
PAGE_MASK     = ADDRESS_MASK ^ (PAGE_SIZE - 1)  # 0xFF00
STACK_BASE    = PAGE_SIZE  # 0x0100, Stack is page 1: $0100-$01FF, grows down from top $01FF
# NMI_VECTOR  = 0xFFFA  # Non-Maskable Interrupt, /NMI pin removed on 6507
RESET_VECTOR  = 0xFFFC  # Its value defines the PC on CPU boot/reset
IRQ_VECTOR    = 0xFFFE  # No /IRQ pin on 6507, but accessible via BRK opcode
INITIAL_SP    = -3 & BYTE_MASK  # 0xFD. Arbitrary state on reset, mimics 3 pushes on real 6502

# Atari 2600 / Bus
COLOR_CLOCK_RATIO = 3  # Hardwired CPU clock divisor, 3.58 MHz master to TIA, 1.19 MHz to CPU
HORIZONTAL_BOUNDARY = HORIZONTAL_BLANK - (COLOR_CLOCK_RATIO - 1)  # 66, need special handling
SYSTEM_SPACE = 0x1000  # First 4096-byte address space reserved for TIA/RIOT
MAX_ROM_SIZE = (1 << ADDRESS_PINS) - SYSTEM_SPACE  # 4096, 8K total addressable - 4K reserved
ROM_ORIGIN = SYSTEM_SPACE  # 0x1000. Atari bus maps ROM right after SYSTEM_SPACE
ROM_MASK = MAX_ROM_SIZE - 1  # 0x0FFF, mirrors ROM every 4K blocks
BUS_MASK = (1 << ADDRESS_PINS) - 1  # 0x1FFF
RAM_SIZE = 128

# Output / Pygame
FPS = 60
CRT_ASPECT = (4, 3)  # 4:3 DAR, Display Aspect Ratio. Actually imposed by NTSC / PAL
PIXEL_ASPECT_RATIO = CRT_ASPECT[0] * GAME_AREA[1] / (CRT_ASPECT[1] * GAME_AREA[0])  # 1.6
CRT_AREA = int(GAME_AREA[0] * PIXEL_ASPECT_RATIO), GAME_AREA[1]  # (256, 192) for 4:3 CRT
BENCHMARK_SECS = 60
BENCHMARK_FRAMES = BENCHMARK_SECS * FPS

# Stella's default NTSC palette (PaletteHandler::ourNTSCPalette)
# https://github.com/stella-emu/stella/blob/master/src/common/PaletteHandler.cxx
# (technically belongs to the TIA constants)
# BGRA = b\xBB\xGG\xRR\xFF = 0xFFRRGGBB
type Palette = Sequence[int]
NTSC_PALETTE: Palette = tuple(
    0xFF000000 | c for c in (
        0x000000, 0, 0x4a4a4a, 0, 0x6f6f6f, 0, 0x8e8e8e, 0,
        0xaaaaaa, 0, 0xc0c0c0, 0, 0xd6d6d6, 0, 0xececec, 0,
        0x484800, 0, 0x69690f, 0, 0x86861d, 0, 0xa2a22a, 0,
        0xbbbb35, 0, 0xd2d240, 0, 0xe8e84a, 0, 0xfcfc54, 0,
        0x7c2c00, 0, 0x904811, 0, 0xa26221, 0, 0xb47a30, 0,
        0xc3903d, 0, 0xd2a44a, 0, 0xdfb755, 0, 0xecc860, 0,
        0x901c00, 0, 0xa33915, 0, 0xb55328, 0, 0xc66c3a, 0,
        0xd5824a, 0, 0xe39759, 0, 0xf0aa67, 0, 0xfcbc74, 0,
        0x940000, 0, 0xa71a1a, 0, 0xb83232, 0, 0xc84848, 0,
        0xd65c5c, 0, 0xe46f6f, 0, 0xf08080, 0, 0xfc9090, 0,
        0x840064, 0, 0x97197a, 0, 0xa8308f, 0, 0xb846a2, 0,
        0xc659b3, 0, 0xd46cc3, 0, 0xe07cd2, 0, 0xec8ce0, 0,
        0x500084, 0, 0x68199a, 0, 0x7d30ad, 0, 0x9246c0, 0,
        0xa459d0, 0, 0xb56ce0, 0, 0xc57cee, 0, 0xd48cfc, 0,
        0x140090, 0, 0x331aa3, 0, 0x4e32b5, 0, 0x6848c6, 0,
        0x7f5cd5, 0, 0x956fe3, 0, 0xa980f0, 0, 0xbc90fc, 0,
        0x000094, 0, 0x181aa7, 0, 0x2d32b8, 0, 0x4248c8, 0,
        0x545cd6, 0, 0x656fe4, 0, 0x7580f0, 0, 0x8490fc, 0,
        0x001c88, 0, 0x183b9d, 0, 0x2d57b0, 0, 0x4272c2, 0,
        0x548ad2, 0, 0x65a0e1, 0, 0x75b5ef, 0, 0x84c8fc, 0,
        0x003064, 0, 0x185080, 0, 0x2d6d98, 0, 0x4288b0, 0,
        0x54a0c5, 0, 0x65b7d9, 0, 0x75cceb, 0, 0x84e0fc, 0,
        0x004030, 0, 0x18624e, 0, 0x2d8169, 0, 0x429e82, 0,
        0x54b899, 0, 0x65d1ae, 0, 0x75e7c2, 0, 0x84fcd4, 0,
        0x004400, 0, 0x1a661a, 0, 0x328432, 0, 0x48a048, 0,
        0x5cba5c, 0, 0x6fd26f, 0, 0x80e880, 0, 0x90fc90, 0,
        0x143c00, 0, 0x355f18, 0, 0x527e2d, 0, 0x6e9c42, 0,
        0x87b754, 0, 0x9ed065, 0, 0xb4e775, 0, 0xc8fc84, 0,
        0x303800, 0, 0x505916, 0, 0x6d762b, 0, 0x88923e, 0,
        0xa0ab4f, 0, 0xb7c25f, 0, 0xccd86e, 0, 0xe0ec7c, 0,
        0x482c00, 0, 0x694d14, 0, 0x866a26, 0, 0xa28638, 0,
        0xbb9f47, 0, 0xd2b656, 0, 0xe8cc63, 0, 0xfce070, 0
    )[::2] for _ in range(2)
)
assert len(NTSC_PALETTE) >= BYTE_SIZE, f"Palette requires at least {BYTE_SIZE} entries"
assert max(c.bit_length() for c in NTSC_PALETTE) == PIXEL_SIZE * BYTE_BITS, \
        f"Palette entries must be at most {PIXEL_SIZE * BYTE_BITS} bits"
COLOR_BLACK = NTSC_PALETTE[0]

##########################################################################################
# Test ROMs

TEST_ROMS = {
    "scrolling_rainbow":
        "A9 02 85 02 85 00 85 02 85 02 85 02 A9 00 85 00 "
        "E6 80 A4 80 A2 E5 84 09 85 02 C8 CA D0 F8 4C 00 10",
}
DEFAULT_ROM = "scrolling_rainbow"  # Default and so far the only one


def rom_from_hex(hexstring: str, entry_point: int = ROM_ORIGIN) -> bytes:
    """Simple single-bank 4K ROM builder from hex string"""
    if (size := len((program := bytes.fromhex(hexstring)))) > MAX_ROM_SIZE:  # Walrus abuse :)
        raise ValueError(f"ROM too large: expected at most {MAX_ROM_SIZE} bytes, got {size}")
    rom = bytearray(program.ljust(MAX_ROM_SIZE, b"\0"))
    # Set the 16-bit reset vector address to ROM start if the code didn't already
    reset_offset = RESET_VECTOR & ROM_MASK  # 0xFFC
    if size < reset_offset + 2:  # silently overwriting if incomplete (1 byte)
        rom[reset_offset:reset_offset + 2] = entry_point.to_bytes(2, "little")
    return bytes(rom)  # make it immutable


##########################################################################################
# Supporting classes and helpers

type Byte = int
type Addr = int
type AddrResult = tuple[Addr, bool]
type OpcodeEntry = tuple[Callable[[Addr], None], Callable[[], AddrResult], int, bool]


class SupportsBusReadWrite(Protocol):
    def read(self, addr: Addr, /) -> Byte: ...
    def write(self, addr: Addr, val: Byte, /) -> None: ...


def make_word(lo: Byte, hi: Byte) -> Addr:
    """Return a 16-bit word from 2 bytes, to build an address from 2 bytes"""
    return ((hi & BYTE_MASK) << BYTE_BITS) | (lo & BYTE_MASK)


def page_crossed(addr1: Addr, addr2: Addr) -> bool:
    """Return True if addr1 and addr2 are on different 256-byte pages."""
    return bool((addr1 ^ addr2) & PAGE_MASK)  # or (addr1 & PAGE_MASK) != (addr2 & PAGE_MASK)


def indexed_addr(addr: Addr, offset: int) -> AddrResult:
    """Return base addr with offset applied, reporting page crossing"""
    effective = (addr + offset) & ADDRESS_MASK
    return effective, page_crossed(addr, effective)


##########################################################################################
# Main emulation classes

class Cpu6507:
    """Simple 6507 CPU emulator, strives to be a fully functional 6502 too"""
    # Just to satisfy PyCharm:
    read: Callable[[Addr], Byte]
    write: Callable[[Addr, Byte], None]

    def __init__(self, bus: SupportsBusReadWrite):
        self.read = bus.read
        self.write = bus.write

        # Registers. PC is 16-bit, all others are 8-bit
        self.pc: Addr = self._read_word(RESET_VECTOR)  # Program counter, next address to fetch
        self.sp: Byte = INITIAL_SP  # Stack pointer (S), offset from stack bottom
        self.a: Byte = 0  # A register, accumulator (AC)
        self.x: Byte = 0  # X register
        self.y: Byte = 0  # Y register
        # Status flags, collectively known as SR (Status Register) or simply P. NV-BDIZC
        self.flag_z = False  # Zero, updated on A, X, Y writes and logical ALU operations
        self.flag_n = False  # Negative, updated like Zero
        self.flag_c = False  # Carry, updated on comparisons, shift and rotate arithmetic
        self.flag_v = False  # Overflow, for signed arithmetics
        self.flag_i = True   # Interrupt, blocks all (maskable) IRQs. On by default
        self.flag_d = False  # Decimal, sets ALU to binary coded decimal (BCD) mode

        # How many cycles for current operation to finish
        self._cycles_left = 0

        # Opcode table: (op_fn, addr_fn, base_cycles, page_penalty)
        self.opcodes: tuple[OpcodeEntry, ...] = tuple(map({
            # Loads & Stores: STA, STY, STX, LDY, LDA, LDX
            0x81: (self._op_sta, self._am_izx, 6, False),
            0x84: (self._op_sty, self._am_zp,  3, False),
            0x85: (self._op_sta, self._am_zp,  3, False),
            0x86: (self._op_stx, self._am_zp,  3, False),
            0x8C: (self._op_sty, self._am_abs, 4, False),
            0x8D: (self._op_sta, self._am_abs, 4, False),
            0x8E: (self._op_stx, self._am_abs, 4, False),
            0x91: (self._op_sta, self._am_izy, 6, False),
            0x94: (self._op_sty, self._am_zpx, 4, False),
            0x95: (self._op_sta, self._am_zpx, 4, False),
            0x96: (self._op_stx, self._am_zpy, 4, False),
            0x99: (self._op_sta, self._am_aby, 5, False),
            0x9D: (self._op_sta, self._am_abx, 5, False),
            0xA0: (self._op_ldy, self._am_imm, 2, False),
            0xA1: (self._op_lda, self._am_izx, 6, False),
            0xA2: (self._op_ldx, self._am_imm, 2, False),
            0xA4: (self._op_ldy, self._am_zp,  3, False),
            0xA5: (self._op_lda, self._am_zp,  3, False),
            0xA6: (self._op_ldx, self._am_zp,  3, False),
            0xA9: (self._op_lda, self._am_imm, 2, False),
            0xAC: (self._op_ldy, self._am_abs, 4, False),
            0xAD: (self._op_lda, self._am_abs, 4, False),
            0xAE: (self._op_ldx, self._am_abs, 4, False),
            0xB1: (self._op_lda, self._am_izy, 5, True),
            0xB4: (self._op_ldy, self._am_zpx, 4, False),
            0xB5: (self._op_lda, self._am_zpx, 4, False),
            0xB6: (self._op_ldx, self._am_zpy, 4, False),
            0xB9: (self._op_lda, self._am_aby, 4, True),
            0xBC: (self._op_ldy, self._am_abx, 4, True),
            0xBD: (self._op_lda, self._am_abx, 4, True),
            0xBE: (self._op_ldx, self._am_aby, 4, True),

            # Register Transfers: TXA, TYA, TXS, TAY, TAX, TSX
            0x8A: (self._op_txa, self._am_imp, 2, False),
            0x98: (self._op_tya, self._am_imp, 2, False),
            0x9A: (self._op_txs, self._am_imp, 2, False),
            0xA8: (self._op_tay, self._am_imp, 2, False),
            0xAA: (self._op_tax, self._am_imp, 2, False),
            0xBA: (self._op_tsx, self._am_imp, 2, False),

            # Stack: PHP, PLP, PHA, PLA
            0x08: (self._op_php, self._am_imp, 3, False),
            0x28: (self._op_plp, self._am_imp, 4, False),
            0x48: (self._op_pha, self._am_imp, 3, False),
            0x68: (self._op_pla, self._am_imp, 4, False),

            # Logical: ORA, AND, BIT, EOR
            0x01: (self._op_ora, self._am_izx, 6, False),
            0x05: (self._op_ora, self._am_zp,  3, False),
            0x09: (self._op_ora, self._am_imm, 2, False),
            0x0D: (self._op_ora, self._am_abs, 4, False),
            0x11: (self._op_ora, self._am_izy, 5, True),
            0x15: (self._op_ora, self._am_zpx, 4, False),
            0x19: (self._op_ora, self._am_aby, 4, True),
            0x1D: (self._op_ora, self._am_abx, 4, True),
            0x21: (self._op_and, self._am_izx, 6, False),
            0x24: (self._op_bit, self._am_zp,  3, False),
            0x25: (self._op_and, self._am_zp,  3, False),
            0x29: (self._op_and, self._am_imm, 2, False),
            0x2C: (self._op_bit, self._am_abs, 4, False),
            0x2D: (self._op_and, self._am_abs, 4, False),
            0x31: (self._op_and, self._am_izy, 5, True),
            0x35: (self._op_and, self._am_zpx, 4, False),
            0x39: (self._op_and, self._am_aby, 4, True),
            0x3D: (self._op_and, self._am_abx, 4, True),
            0x41: (self._op_eor, self._am_izx, 6, False),
            0x45: (self._op_eor, self._am_zp,  3, False),
            0x49: (self._op_eor, self._am_imm, 2, False),
            0x4D: (self._op_eor, self._am_abs, 4, False),
            0x51: (self._op_eor, self._am_izy, 5, True),
            0x55: (self._op_eor, self._am_zpx, 4, False),
            0x59: (self._op_eor, self._am_aby, 4, True),
            0x5D: (self._op_eor, self._am_abx, 4, True),

            # Arithmetic: ADC, SBC
            0x61: (self._op_adc, self._am_izx, 6, False),
            0x65: (self._op_adc, self._am_zp,  3, False),
            0x69: (self._op_adc, self._am_imm, 2, False),
            0x6D: (self._op_adc, self._am_abs, 4, False),
            0x71: (self._op_adc, self._am_izy, 5, True),
            0x75: (self._op_adc, self._am_zpx, 4, False),
            0x79: (self._op_adc, self._am_aby, 4, True),
            0x7D: (self._op_adc, self._am_abx, 4, True),
            0xE1: (self._op_sbc, self._am_izx, 6, False),
            0xE5: (self._op_sbc, self._am_zp,  3, False),
            0xE9: (self._op_sbc, self._am_imm, 2, False),
            0xED: (self._op_sbc, self._am_abs, 4, False),
            0xF1: (self._op_sbc, self._am_izy, 5, True),
            0xF5: (self._op_sbc, self._am_zpx, 4, False),
            0xF9: (self._op_sbc, self._am_aby, 4, True),
            0xFD: (self._op_sbc, self._am_abx, 4, True),

            # Comparisons: CPY, CMP, CPX
            0xC0: (self._op_cpy, self._am_imm, 2, False),
            0xC1: (self._op_cmp, self._am_izx, 6, False),
            0xC4: (self._op_cpy, self._am_zp,  3, False),
            0xC5: (self._op_cmp, self._am_zp,  3, False),
            0xC9: (self._op_cmp, self._am_imm, 2, False),
            0xCC: (self._op_cpy, self._am_abs, 4, False),
            0xCD: (self._op_cmp, self._am_abs, 4, False),
            0xD1: (self._op_cmp, self._am_izy, 5, True),
            0xD5: (self._op_cmp, self._am_zpx, 4, False),
            0xD9: (self._op_cmp, self._am_aby, 4, True),
            0xDD: (self._op_cmp, self._am_abx, 4, True),
            0xE0: (self._op_cpx, self._am_imm, 2, False),
            0xE4: (self._op_cpx, self._am_zp,  3, False),
            0xEC: (self._op_cpx, self._am_abs, 4, False),

            # Decrements & Increments: DEY, DEC, INY, DEX, INC, INX
            0x88: (self._op_dey, self._am_imp, 2, False),
            0xC6: (self._op_dec, self._am_zp,  5, False),
            0xC8: (self._op_iny, self._am_imp, 2, False),
            0xCA: (self._op_dex, self._am_imp, 2, False),
            0xCE: (self._op_dec, self._am_abs, 6, False),
            0xD6: (self._op_dec, self._am_zpx, 6, False),
            0xDE: (self._op_dec, self._am_abx, 7, False),
            0xE6: (self._op_inc, self._am_zp,  5, False),
            0xE8: (self._op_inx, self._am_imp, 2, False),
            0xEE: (self._op_inc, self._am_abs, 6, False),
            0xF6: (self._op_inc, self._am_zpx, 6, False),
            0xFE: (self._op_inc, self._am_abx, 7, False),

            # Shifts & Rotation: ASL, ROL, LSR, ROR
            0x06: (self._op_asl,   self._am_zp,  5, False),
            0x0A: (self._op_asl_a, self._am_imp, 2, False),
            0x0E: (self._op_asl,   self._am_abs, 6, False),
            0x16: (self._op_asl,   self._am_zpx, 6, False),
            0x1E: (self._op_asl,   self._am_abx, 7, False),
            0x26: (self._op_rol,   self._am_zp,  5, False),
            0x2A: (self._op_rol_a, self._am_imp, 2, False),
            0x2E: (self._op_rol,   self._am_abs, 6, False),
            0x36: (self._op_rol,   self._am_zpx, 6, False),
            0x3E: (self._op_rol,   self._am_abx, 7, False),
            0x46: (self._op_lsr,   self._am_zp,  5, False),
            0x4A: (self._op_lsr_a, self._am_imp, 2, False),
            0x4E: (self._op_lsr,   self._am_abs, 6, False),
            0x56: (self._op_lsr,   self._am_zpx, 6, False),
            0x5E: (self._op_lsr,   self._am_abx, 7, False),
            0x66: (self._op_ror,   self._am_zp,  5, False),
            0x6A: (self._op_ror_a, self._am_imp, 2, False),
            0x6E: (self._op_ror,   self._am_abs, 6, False),
            0x76: (self._op_ror,   self._am_zpx, 6, False),
            0x7E: (self._op_ror,   self._am_abx, 7, False),

            # Jumps: JSR, JMP, RTS
            0x20: (self._op_jsr, self._am_abs, 6, False),
            0x4C: (self._op_jmp, self._am_abs, 3, False),
            0x60: (self._op_rts, self._am_imp, 6, False),
            0x6C: (self._op_jmp, self._am_ind, 5, False),

            # Branches: BPL, BMI, BVC, BVS, BCC, BCS, BNE, BEQ
            # page_penalty False, handled by _branch() as it only incurs if branch taken
            0x10: (self._op_bpl, self._am_rel, 2, False),  # Branch on N == 0 Plus
            0x30: (self._op_bmi, self._am_rel, 2, False),  # Branch on N == 1 Minus
            0x50: (self._op_bvc, self._am_rel, 2, False),  # Branch on V == 0 Overflow Clear
            0x70: (self._op_bvs, self._am_rel, 2, False),  # Branch on V == 1 Overflow Set
            0x90: (self._op_bcc, self._am_rel, 2, False),  # Branch on C == 0 Carry Clear
            0xB0: (self._op_bcs, self._am_rel, 2, False),  # Branch on C == 1 Carry Set
            0xD0: (self._op_bne, self._am_rel, 2, False),  # Branch on Z == 0 Not Equal
            0xF0: (self._op_beq, self._am_rel, 2, False),  # Branch on Z == 1 Equal

            # Flags: CLC, SEC, CLI, SEI, CLV, CLD, SED
            # Status Register (P) bit order: NV-BDIZC
            0x18: (self._op_clc, self._am_imp, 2, False),  # P0 clear Carry
            0x38: (self._op_sec, self._am_imp, 2, False),  # P0 set Carry
            0x58: (self._op_cli, self._am_imp, 2, False),  # P2 clear Interrupt Disable
            0x78: (self._op_sei, self._am_imp, 2, False),  # P2 set Interrupt Disable
            0xB8: (self._op_clv, self._am_imp, 2, False),  # P6 clear Overflow (no SEV!)
            0xD8: (self._op_cld, self._am_imp, 2, False),  # P3 clear Decimal Mode
            0xF8: (self._op_sed, self._am_imp, 2, False),  # P3 set Decimal Mode

            # System: BRK, RTI, NOP
            0x00: (self._op_brk, self._am_imp, 7, False),
            0x40: (self._op_rti, self._am_imp, 6, False),
            0xEA: (self._op_nop, self._am_imp, 2, False),
        }.get, range(OPCODES_COUNT), [
            (self._op_unimplemented, self._am_imp, 2, False)
        ] * OPCODES_COUNT))

    # --- Convenience functions ---------------------------------------------------------
    def _fetch_byte(self) -> Byte:
        """Read from the bus at the address in PC and increment PC"""
        val = self.read(self.pc)
        self.pc = (self.pc + 1) & ADDRESS_MASK
        return val

    def _update_zn(self, val: Byte) -> Byte:
        """Update Zero and Negative flags and return the input truncated to a byte"""
        val &= BYTE_MASK  # Many operations rely on this!
        self.flag_z = val == 0
        self.flag_n = bool(val & SIGN_BIT)
        return val

    def _read_word(self, addr: Addr) -> Addr:
        """Return a 16-bit little-endian word from 2 consecutive bytes starting at addr"""
        return make_word(self.read(addr), self.read((addr + 1) & ADDRESS_MASK))

    def _read_word_in_page(self, addr: Addr) -> Addr:
        """read_word() variant emulating page-wrap bug in 6502, for am_izx/am_izy/am_ind
        Read both bytes from the same page, so instead of $03FF/$0400 it uses $03FF/$0300
        """
        hi_addr = (addr & PAGE_MASK) | ((addr + 1) & ZEROPAGE_MASK)
        return make_word(self.read(addr), self.read(hi_addr))

    def _read_update_zn(self, addr: Addr, delta: int = 0) -> Byte:
        """LDx/INC/DEC helper: Read addr, apply delta, update ZN and return it"""
        return self._update_zn(self.read(addr) + delta)

    def _pack_flags(self, break_flag: bool = True) -> Byte:
        """Pack status flags as a virtual 8-bit Status Register (P): NV-BDIZC"""
        return (
            self.flag_n << 7 |
            self.flag_v << 6 |
            1           << 5 |  # Bit 5 (unused) is always 1 when pushed
            break_flag  << 4 |  # Bit 4 (Break): 1 for PHP/BRK, 0 for hardware IRQ/NMI
            self.flag_d << 3 |
            self.flag_i << 2 |
            self.flag_z << 1 |
            self.flag_c << 0
        )

    def _unpack_flags(self, val: Byte):
        """Unpack 8-bit byte from stack into status flags (ignores bits 5 and 4)"""
        self.flag_n = bool(val & (1 << 7))
        self.flag_v = bool(val & (1 << 6))
        self.flag_d = bool(val & (1 << 3))
        self.flag_i = bool(val & (1 << 2))
        self.flag_z = bool(val & (1 << 1))
        self.flag_c = bool(val & (1 << 0))

    def _push_pc(self, offset: int):
        """Push PC to the stack, high byte first"""
        addr = (self.pc + offset) & ADDRESS_MASK
        self._push(addr >> BYTE_BITS)
        self._push(addr & BYTE_MASK)

    def _pull_pc(self, offset: int = 0):
        self.pc = (make_word(lo=self._pull(), hi=self._pull()) + offset) & ADDRESS_MASK

    # --- Addressing Modes (Return: (effective_addr, page_crossed)) ---------------------
    # noinspection PyMethodMayBeStatic
    def _am_imp(self) -> AddrResult:
        """Implicit address, no operand: CLC, NOP, INX, etc"""
        return 0, False

    def _am_imm(self) -> AddrResult:
        """Immediate: operand is a constant, not an address. Return the address in PC"""
        addr = self.pc
        self.pc = (self.pc + 1) & ADDRESS_MASK
        return addr, False

    def _am_zp(self) -> AddrResult:
        """Zero-page: operand is the address in page 0 ($0000–$00FF)"""
        return self._fetch_byte(), False

    def _fetch_zp(self, offset: int) -> Addr:
        """Fetch byte, offset it and return as address wrapped in page 0"""
        return (self._fetch_byte() + offset) & ZEROPAGE_MASK

    def _am_zpx(self) -> AddrResult:
        """Zero-page,X: base address operand with an offset in X, wrapped in page 0"""
        return self._fetch_zp(self.x), False

    def _am_zpy(self) -> AddrResult:
        """Zero-page,Y: base address operand with an offset in Y, wrapped in page 0"""
        return self._fetch_zp(self.y), False

    def _am_izx(self) -> AddrResult:
        """Pre-Indexed Indirect (Zero-Page,X): use zpx as pointer to the (also zp) address"""
        return self._read_word_in_page(self._fetch_zp(self.x)), False

    def _am_izy(self) -> AddrResult:
        """Post-Indexed Indirect (Zero-Page),Y: use operand as a zp pointer, then offset y"""
        return indexed_addr(self._read_word_in_page(self._fetch_byte()), self.y)

    def _am_rel(self) -> AddrResult:
        """Relative: operand is a signed offset for the address in the updated PC after fetch
        Only used by the branching instructions, which handles page-crossing penalty themselves
        """
        offset = self._fetch_byte()
        signed = offset - BYTE_SIZE if offset & SIGN_BIT else offset
        addr = (self.pc + signed) & ADDRESS_MASK
        return addr, False

    def _fetch_word(self) -> Addr:
        """Fetch 2 successive bytes from PC to form a full 16-bit address"""
        return make_word(self._fetch_byte(), self._fetch_byte())

    # Absolute and Indirect 2-operand modes
    def _am_abs(self) -> AddrResult: return self._fetch_word(), False
    def _am_abx(self) -> AddrResult: return indexed_addr(self._fetch_word(), self.x)
    def _am_aby(self) -> AddrResult: return indexed_addr(self._fetch_word(), self.y)
    def _am_ind(self) -> AddrResult: return self._read_word_in_page(self._fetch_word()), False

    # --- Operation Handlers ------------------------------------------------------------
    def _op_unimplemented(self, _: Addr):
        """Unimplemented operation, raise NotImplementedError"""
        bad_op = self.read((self.pc - 1) & ADDRESS_MASK)
        raise NotImplementedError(f"Opcode ${bad_op:02X} at PC=${self.pc - 1:04X}")

    # Loads & Stores: LDA, LDX, LDY, STA, STX, STY
    # Update Z/N flags when loading to A/X/Y registers
    def _op_lda(self, addr: Addr): self.a = self._read_update_zn(addr)
    def _op_ldx(self, addr: Addr): self.x = self._read_update_zn(addr)
    def _op_ldy(self, addr: Addr): self.y = self._read_update_zn(addr)
    def _op_sta(self, addr: Addr): self.write(addr, self.a)
    def _op_stx(self, addr: Addr): self.write(addr, self.x)
    def _op_sty(self, addr: Addr): self.write(addr, self.y)

    # Register Transfers: TAX, TAY, TXA, TYA, TSX, TXS
    # Update Z/N flags when transferring to A/X/Y registers, so TXS to Stack doesn't
    def _op_tax(self, _: Addr): self.x = self._update_zn(self.a)
    def _op_tay(self, _: Addr): self.y = self._update_zn(self.a)
    def _op_txa(self, _: Addr): self.a = self._update_zn(self.x)
    def _op_tya(self, _: Addr): self.a = self._update_zn(self.y)
    def _op_tsx(self, _: Addr): self.x = self._update_zn(self.sp)
    def _op_txs(self, _: Addr): self.sp = self.x  # Does NOT update ZN

    # Stack: PHA, PHP, PLA, PLP
    def _push(self, val: Byte):
        """Push operand to Stack, post-decrementing its SP counter"""
        self.write(STACK_BASE | self.sp, val & BYTE_MASK)
        self.sp = (self.sp - 1) & BYTE_MASK  # the root of all Stack Overflows!

    def _pull(self) -> Byte:
        """Pull value from Stack, pre-incrementing its SP counter"""
        self.sp = (self.sp + 1) & BYTE_MASK
        return self.read(STACK_BASE | self.sp)

    def _op_pha(self, _: Addr): self._push(self.a)
    def _op_php(self, _: Addr): self._push(self._pack_flags())
    def _op_pla(self, _: Addr): self.a = self._update_zn(self._pull())
    def _op_plp(self, _: Addr): self._unpack_flags(self._pull())

    # Logical: AND, EOR, ORA, BIT
    # All update Z/N flags, but BIT does so in its own special way
    def _op_and(self, addr: Addr): self.a = self._update_zn(self.a & self.read(addr))
    def _op_ora(self, addr: Addr): self.a = self._update_zn(self.a | self.read(addr))
    def _op_eor(self, addr: Addr): self.a = self._update_zn(self.a ^ self.read(addr))

    def _op_bit(self, addr: Addr):
        """BIT: Read value, copy bits 7, 6 to N, V and set Z based on value & accumulator"""
        val = self.read(addr)
        self.flag_n = bool(val & SIGN_BIT)
        self.flag_v = bool(val & (SIGN_BIT >> 1))
        self.flag_z = (val & self.a) == 0

    # Arithmetic: ADC, SBC
    def _addition(self, val: Byte):
        """Arithmetic AC = AC + VAL, updating Z/N/V/C.
        Carry set if result wouldn't fit a byte.
        Overflow set if same-sign operands produces a different sign result (P+P=N, N+N=P)
        Note: as A - B = A + (-B), subtraction can use addition with subtrahend's 1-complement,
         as the carry bit will make it a 2-complement, as done by real 6502
        """
        # FIXME: BCD mode not implemented!
        total = self.a + val + self.flag_c
        self.flag_v = bool(~(self.a ^ val) & (self.a ^ total) & SIGN_BIT)
        self.flag_c = total > BYTE_MASK
        self.a = self._update_zn(total)

    def _op_adc(self, addr: Addr): self._addition(self.read(addr))
    def _op_sbc(self, addr: Addr): self._addition(self.read(addr) ^ BYTE_MASK)

    # Comparisons: CMP, CPX, CPY
    def _compare(self, addr: Addr, ref: Byte):
        val = self.read(addr)
        self.flag_c = ref >= val
        self._update_zn(ref - val)

    def _op_cmp(self, addr: Addr): self._compare(addr, self.a)
    def _op_cpx(self, addr: Addr): self._compare(addr, self.x)
    def _op_cpy(self, addr: Addr): self._compare(addr, self.y)

    # Decrements & Increments: INC, INX, INY, DEC, DEX, DEY
    def _op_inc(self, addr: Addr): self.write(addr, self._read_update_zn(addr, +1))
    def _op_dec(self, addr: Addr): self.write(addr, self._read_update_zn(addr, -1))
    def _op_inx(self, _: Addr): self.x = self._update_zn(self.x + 1)
    def _op_iny(self, _: Addr): self.y = self._update_zn(self.y + 1)
    def _op_dex(self, _: Addr): self.x = self._update_zn(self.x - 1)
    def _op_dey(self, _: Addr): self.y = self._update_zn(self.y - 1)

    # Shifts & Rotation: ASL, LSR, ROL, ROR (and their variants on the Accumulator)
    def _shift_l(self, val: Byte) -> Byte:
        self.flag_c = bool(val & SIGN_BIT)
        return self._update_zn(val << 1)

    def _shift_r(self, val: Byte) -> Byte:
        self.flag_c = bool(val & 1)
        return self._update_zn((val & BYTE_MASK) >> 1)

    def _rotate_l(self, val: Byte) -> Byte:
        flag_c = self.flag_c
        self.flag_c = bool(val & SIGN_BIT)
        return self._update_zn(val << 1 | flag_c)

    def _rotate_r(self, val: Byte) -> Byte:
        """Move bits right, set bit 7 to carry and carry to original bit 0"""
        flag_c = self.flag_c
        self.flag_c = bool(val & 1)
        return self._update_zn((val & BYTE_MASK) >> 1 | flag_c << (BYTE_BITS - 1))

    def _op_asl_a(self, _: Addr): self.a = self._shift_l(self.a)
    def _op_lsr_a(self, _: Addr): self.a = self._shift_r(self.a)
    def _op_rol_a(self, _: Addr): self.a = self._rotate_l(self.a)
    def _op_ror_a(self, _: Addr): self.a = self._rotate_r(self.a)
    def _op_asl(self, addr: Addr): self.write(addr, self._shift_l(self.read(addr)))
    def _op_lsr(self, addr: Addr): self.write(addr, self._shift_r(self.read(addr)))
    def _op_rol(self, addr: Addr): self.write(addr, self._rotate_l(self.read(addr)))
    def _op_ror(self, addr: Addr): self.write(addr, self._rotate_r(self.read(addr)))

    # Jump: JMP, JSR, RTS
    def _op_jmp(self, addr: Addr): self.pc = addr
    def _op_rts(self, _: Addr): self._pull_pc(+1)

    def _op_jsr(self, addr: Addr):
        self._push_pc(-1)  # - 1 for... 6502 reasons
        self.pc = addr

    # Branches: BCC, BCS, BEQ, BMI, BNE, BPL, BVC, BVS
    def _branch(self, addr: Addr, condition: bool):
        """On condition success set PC and adjust cycles left, handling page-crossing"""
        if condition:
            self._cycles_left += 1 + page_crossed(self.pc, addr)
            self.pc = addr

    def _op_bcs(self, addr: Addr): self._branch(addr, self.flag_c)
    def _op_bmi(self, addr: Addr): self._branch(addr, self.flag_n)
    def _op_bvs(self, addr: Addr): self._branch(addr, self.flag_v)
    def _op_beq(self, addr: Addr): self._branch(addr, self.flag_z)
    def _op_bcc(self, addr: Addr): self._branch(addr, not self.flag_c)
    def _op_bpl(self, addr: Addr): self._branch(addr, not self.flag_n)
    def _op_bvc(self, addr: Addr): self._branch(addr, not self.flag_v)
    def _op_bne(self, addr: Addr): self._branch(addr, not self.flag_z)

    # Flags: CLC, CLD, CLI, CLV, SEC, SED, SEI
    def _op_clc(self, _: Addr): self.flag_c = False
    def _op_cld(self, _: Addr): self.flag_d = False
    def _op_cli(self, _: Addr): self.flag_i = False
    def _op_clv(self, _: Addr): self.flag_v = False
    def _op_sec(self, _: Addr): self.flag_c = True
    def _op_sed(self, _: Addr): self.flag_d = True
    def _op_sei(self, _: Addr): self.flag_i = True

    # System: NOP, BRK, RTI
    def _op_nop(self, _: Addr): pass

    def _op_brk(self, _: Addr):
        self._push_pc(+1)  # + 1 to skip a "signature / error code" byte
        self._push(self._pack_flags(break_flag=True))
        self.flag_i = True
        self.pc = self._read_word(IRQ_VECTOR)

    def _op_rti(self, _: Addr):
        self._unpack_flags(self._pull())
        self._pull_pc()

    # --- Public API ---------------------------------------------------------------------
    def tick(self):
        """Tick the clock and let the magic happen!"""
        if self._cycles_left > 1:
            self._cycles_left -= 1
            return
        op_fn, addr_fn, base_cycles, has_page_penalty = self.opcodes[self._fetch_byte()]
        addr, page_was_crossed = addr_fn()
        self._cycles_left = base_cycles + (has_page_penalty and page_was_crossed)
        op_fn(addr)  # TODO: defer actual execution to last cycle


class Tia:
    """Television Interface Adaptor and the TV itself"""
    def __init__(self, palette: Palette):
        # TV behavior, real TIA has no framebuffer or scanline counter
        self.framebuffer = array.array("I", [COLOR_BLACK] * GAME_PIXELS)
        self.frame_ready = False
        self.beam_y = 0
        self.beam_y_last_vsync = 0
        self.idx_y = BEAM_RESET_IDX

        # Beam & Sync State
        self.beam_x = 0
        self.wsync = False
        self.vsync = False
        self.vblank = False

        # Colors & Graphics Registers
        self.palette = palette
        self.colubk = 0
        self.colup0 = 0
        self.grp0 = 0
        self.p0_x = 0

        # 64-entry Write Register Table ($00-$3F) & 16-entry Read Table ($00-$0F)
        self.write_table: list[Callable[[int], None]] = [self._reg_unimplemented] * 64
        self.read_table: list[Callable[[], int]] = [lambda: 0] * 16
        self._build_register_tables()

    def _build_register_tables(self):
        self.write_table[0x00] = self._w_vsync   # VSYNC
        self.write_table[0x01] = self._w_vblank  # VBLANK
        self.write_table[0x02] = self._w_wsync   # WSYNC
        self.write_table[0x06] = self._w_colup0  # COLUP0
        self.write_table[0x09] = self._w_colubk  # COLUBK
        self.write_table[0x10] = self._w_resp0   # RESP0
        self.write_table[0x1B] = self._w_grp0    # GRP0

        self.read_table[0x0C] = lambda: 0x80     # INPT4 (Fire button unpressed)

    def _reg_unimplemented(self, _: int):
        pass

    # --- Register Write Handlers ---
    def _w_vsync(self, val: int):
        """0x00: VSYNC (W): pulls beam up on edge rise"""
        new_vsync = bool(val & 0x02)
        if new_vsync and not self.vsync:
            if self.beam_y_last_vsync != self.beam_y:
                logger.debug("VSYNC requested on (%s, %s)", self.beam_x, self.beam_y)
                self.beam_y_last_vsync = self.beam_y
            # TODO: should wait for 3 full scanlines (and/or?) falling edge
            self.frame_ready = True
            self.beam_y = 0
            self.idx_y = BEAM_RESET_IDX
        self.vsync = new_vsync

    def _w_vblank(self, val: int):
        self.vblank = bool(val & 0x02)

    def _w_wsync(self, _val: int):
        self.wsync = True

    def _w_colup0(self, val: int):
        self.colup0 = val

    def _w_colubk(self, val: int):
        self.colubk = val

    def _w_resp0(self, _val: int):
        self.p0_x = max(0, self.beam_x - HORIZONTAL_BLANK)

    def _w_grp0(self, val: int):
        self.grp0 = val

    # --- Bus Interface ---
    def read(self, reg: int) -> int:
        return self.read_table[reg & 0x0F]()

    def write(self, reg: int, val: int):
        self.write_table[reg & 0x3F](val)

    # --- 3 Color Clocks Per CPU Cycle ---
    def tick(self, cycles: int):
        fb = self.framebuffer
        beam_x = self.beam_x
        beam_y = self.beam_y
        palette = self.palette
        bg_rgb = COLOR_BLACK if self.vblank else palette[self.colubk]
        p0_rgb = palette[self.colup0]
        idx_y = self.idx_y

        visible_line = BLANK_LINES <= beam_y < SCANLINES
        if not visible_line:
            beam_x += cycles
        elif beam_x == HORIZONTAL_BOUNDARY:  # Crossing it would miss beam_x == 68 (px=0)
            offset = -self.p0_x
            if not self.vblank and 0 <= offset < 8 and (self.grp0 & (0x80 >> offset)):
                fb[idx_y] = p0_rgb
            else:
                fb[idx_y] = bg_rgb
            beam_x += cycles
        elif beam_x >= HORIZONTAL_BLANK:  # Regular visible area, hottest path of all!
            for _ in range(cycles):
                px = beam_x - HORIZONTAL_BLANK

                offset = px - self.p0_x
                if not self.vblank and 0 <= offset < 8 and (self.grp0 & (0x80 >> offset)):
                    fb[idx_y + px] = p0_rgb
                else:
                    fb[idx_y + px] = bg_rgb
                beam_x += 1
        else:  # Visible line within HORIZONTAL_BLANK
            beam_x += cycles

        if beam_x >= SCANLINE_TICKS:
            beam_x = 0
            beam_y += 1
            idx_y += GAME_WIDTH
            self.wsync = False

        if beam_y >= MAX_SCANLINES:
            # Force new frame as if TV issued it
            logger.warning("Forced VSYNC emitted after %s scanlines", MAX_SCANLINES)
            self.frame_ready = True
            beam_y = 0
            idx_y = BEAM_RESET_IDX

        self.idx_y = idx_y
        self.beam_x = beam_x
        self.beam_y = beam_y


class Riot6532:
    def __init__(self):
        self.ram = bytearray(RAM_SIZE)
        self.swcha = 0xFF  # Joysticks (all bits 1 = centered/unpressed)
        self.swchb = 0x0B  # Console switches (Color TV, Difficulty B)
        self.intim = 0
        self.interval = 1024  # TODO: start value should be random
        self.ticks = 0

    def read(self, reg: int) -> int:
        reg &= 0x1F
        if reg == 0x00:    # SWCHA
            return self.swcha
        if reg == 0x02:    # SWCHB
            return self.swchb
        if reg == 0x04:    # INTIM (Timer read)
            return self.intim
        return 0

    def write(self, reg: int, val: int):
        reg &= 0x1F
        # First intim decrement happens immediately on the next cycle
        # Setting ticks=interval-1 to prime tick() is more accurate than intim=val-1 here
        # Can be deduced from Riot 6532 datasheet, but easier to understand in AtariAge:
        # https://forums.atariage.com/topic/215787-understanding-tim64t/#comment-2814973
        # https://forums.atariage.com/topic/316035-what-a-riot-timer-weirdness/
        if reg == 0x14:    # TIM1T
            self.intim, self.interval, self.ticks = val, 1, 0
        elif reg == 0x15:  # TIM8T
            self.intim, self.interval, self.ticks = val, 8, 7
        elif reg == 0x16:  # TIM64T
            self.intim, self.interval, self.ticks = val, 64, 63
        elif reg == 0x17:  # T1024T
            self.intim, self.interval, self.ticks = val, 1024, 1023

    def tick(self):
        self.ticks += 1
        if self.ticks >= self.interval:
            self.ticks = 0
            if self.intim == 0:
                self.intim = 0xFF
                self.interval = 1  # Underflow switches interval to 1 cycle/tick
            else:
                self.intim -= 1


class Atari2600:
    """Main emulator class, acting as the bus for all components"""
    def __init__(self, rom: bytes, palette: Palette = NTSC_PALETTE):
        # TODO: create a dedicated Cartridge class when adding bank-switching
        # 2K cartridges lack A11 address line, so it automatically mirrors data to 4K
        # For simplicity, duplicate its data here instead of masking A11 on read()
        if (size := len(rom)) == MAX_ROM_SIZE // 2:
            rom *= 2
        elif not size == MAX_ROM_SIZE:
            raise NotImplementedError(f"Unsupported ROM size: expected {MAX_ROM_SIZE} or"
                                      f" {MAX_ROM_SIZE // 2}, got {size} bytes")
        self.rom = rom
        self.tia = Tia(palette)
        self.riot = Riot6532()
        self.cpu = Cpu6507(self)

        # Re-exporting the attributes needed by the frontend
        self.framebuffer = self.tia.framebuffer

    def read(self, addr: int) -> int:
        addr &= 0x1FFF
        if addr & 0x1000:
            return self.rom[addr & 0x0FFF]
        if (addr & 0x0280) == 0x0080:
            return self.riot.ram[addr & 0x7F]
        if addr <= 0x007F:
            return self.tia.read(addr & 0x0F)
        return self.riot.read(addr & 0x1F)

    def write(self, addr: int, val: int):
        addr &= 0x1FFF
        val &= 0xFF
        if addr <= 0x007F:
            self.tia.write(addr & 0x3F, val)
        elif (addr & 0x0280) == 0x0080:
            self.riot.ram[addr & 0x7F] = val
        else:
            self.riot.write(addr & 0x1F, val)

    def run_frame(self):
        tia = self.tia
        riot = self.riot
        cpu = self.cpu

        tia.frame_ready = False
        while not tia.frame_ready:
            tia.tick(COLOR_CLOCK_RATIO)
            riot.tick()
            # TIA itself, not the bus, hardwired to pause the CPU by pulling its /RDY pin low
            if not tia.wsync:
                cpu.tick()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("-q", "--quiet", dest="loglevel", action="store_const",
                       const=logging.WARNING, default=logging.INFO,
                       help="Suppress informative messages.")
    group.add_argument("-v", "--verbose", dest="loglevel", action="store_const",
                       const=logging.DEBUG, help="Verbose mode, output extra info.")
    parser.add_argument("--fps", default=FPS, type=int,
                        help="Target FPS, 0 for unrestricted [Default: %(default)s]")
    parser.add_argument("rom", nargs="?", help="ROM file, otherwise runs a built-in demo")
    parser.add_argument("--benchmark", nargs="?", type=int,
                        const=BENCHMARK_FRAMES, metavar="FRAMES",
                        help="Run for %(metavar)s frames and quit [Default if set: %(const)s]")
    parser.add_argument("--headless", action="store_true",
                        help="Full emulation logic without any frontend. Implies --fps 0")
    parser.add_argument("--dummy", action="store_true",
                        help="Dummy emulator with constant output, to benchmark the frontend")
    args = parser.parse_args()
    logging.basicConfig(level=args.loglevel, format="%(levelname)s: %(message)s")

    rom: bytes
    if args.rom:
        with open(args.rom, "rb") as f:
            rom = f.read()
    else:
        rom = rom_from_hex(TEST_ROMS[DEFAULT_ROM])
    logger.debug("%s bytes ROM loaded: %s", len(rom), args.rom or f"{DEFAULT_ROM} demo")
    emu = Atari2600(rom)

    if args.dummy:
        emu.run_frame = lambda: None

    start_time = time.perf_counter()
    total_frames = 0
    if args.headless:
        try:
            while not (args.benchmark and total_frames >= args.benchmark):
                emu.run_frame()
                total_frames += 1
        finally:
            elapsed = time.perf_counter() - start_time
            logger.info("Exited after %s frames in %.2fs (%.2f FPS)",
                        total_frames, elapsed, total_frames / elapsed if elapsed else 0)
        return

    import pygame
    pygame.init()
    screen = pygame.display.set_mode(CRT_AREA, pygame.SCALED | pygame.RESIZABLE)
    logger.debug("%s native pixels, %s logical %s CRT with %.1f PAR in a %s window",
                 GAME_AREA, CRT_AREA, ':'.join(map(str, CRT_ASPECT)), PIXEL_ASPECT_RATIO,
                 pygame.display.get_window_size())
    # TODO: Check actual display format and convert emu.tia.palette if needed
    frame_surface = pygame.image.frombuffer(emu.framebuffer, GAME_AREA, "BGRA")
    clock = pygame.time.Clock()

    running = True
    while running:
        for event in pygame.event.get():
            if event.type == pygame.QUIT or (
                event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE
            ):
                running = False
                break
            elif event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER): ...
                elif event.key == pygame.K_SPACE: ...
        if not running: break

        emu.run_frame()
        pygame.transform.scale(frame_surface, CRT_AREA, screen)
        pygame.display.flip()

        total_frames += 1
        if args.benchmark and total_frames >= args.benchmark:
            running = False
        # Update window title FPS twice a second, or every 60 frames if unbounded
        if total_frames % (args.fps // 2 or FPS) == 1:
            pygame.display.set_caption(f"{str(__doc__).strip()} - {clock.get_fps():0.1f} FPS")
        clock.tick(args.fps)

    elapsed = pygame.time.get_ticks() / 1000.0
    logger.info("Exited after %s frames in %.2fs (%.2f FPS)",
                total_frames, elapsed, total_frames / elapsed if elapsed else 0)
    pygame.quit()


if __name__ == "__main__":
    try:
        main()
        sys.exit()
    except (OSError, NotImplementedError) as e:
        print(e, file=sys.stderr)
    except KeyboardInterrupt:
        pass
    sys.exit(1)
