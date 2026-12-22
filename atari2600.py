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
Simple Atari 2600 emulator
"""
import os
from typing import Callable, Protocol

# Disable Pygame advertisement. Must be done before importing pygame
# https://github.com/pygame/pygame/commit/18a31449de93866b369893057f1e60330b53da95
os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = ""  # the key just need to exist
import pygame  # noqa

##########################################################################################
# Constants

# NTSC specs, in scanlines
SCANLINES      = 262  # Per frame, simplified
VERTICAL_SYNC  =   3  # Standard required by NTSC/PAL
VERTICAL_BLANK =  37  # Convention
SAFE_SCANLINES = 192  # Recommendation
# PAL
# SCANLINES      = 312
# VERTICAL_SYNC  =   3
# VERTICAL_BLANK =  45
# SAFE_SCANLINES = 228

# TIA / CRT
SCANLINE_TICKS = 228  # Hardwired, both NTSC and PAL
HORIZONTAL_BLANK = 68  # Simplified
SAFE_AREA = (SCANLINE_TICKS - HORIZONTAL_BLANK, SAFE_SCANLINES)  # (160, 192)
OVERSCAN = max(0, SCANLINES - VERTICAL_SYNC - VERTICAL_BLANK - SAFE_SCANLINES)  # 30 / 45
MAX_SCANLINES = SCANLINES + 100  # 362. CRT forced VSYNC, arbitrary. 342 in Stella

# 6507 CPU
OPCODES_COUNT = 256

# Atari 2600 / Bus
COLOR_CLOCK_RATIO = 3  # Hardwired CPU clock divisor, 3.58 MHz master to TIA vs 1.19 MHz to 6507

# Output / Pygame
FPS = 60
SCALE = 5
CRT_ASPECT = (4, 3)  # 4:3 DAR, Display Aspect Ratio. Actually imposed by NTSC / PAL
PIXEL_ASPECT_RATIO = CRT_ASPECT[0] * SAFE_AREA[1] / (CRT_ASPECT[1] * SAFE_AREA[0])  # 1.6
SCREEN_SIZE = (HORIZONTAL_BLANK + SAFE_AREA[0], SCANLINES)

# Stella's default NTSC palette (PaletteHandler::ourNTSCPalette)
# https://github.com/stella-emu/stella/blob/master/src/common/PaletteHandler.cxx
NTSC_PALETTE: list[tuple[int, int, int]] = [
    ((c >> 16) & 0xFF, (c >> 8) & 0xFF, c & 0xFF) for c in (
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
    )[::2]
]


##########################################################################################
# Test ROMs

TEST_ROMS = {
    # Classic moving rainbow
    "hello_world":
        "78 D8 A2 FF 9A A9 00 95 00 CA D0 FB A9 00 85 80 "
        "A9 02 85 00 85 02 85 02 85 02 A9 00 85 00 A2 25 "
        "85 02 CA D0 FB E6 80 A9 00 85 01 A2 C0 A5 80 85 "
        "02 85 09 18 69 02 CA D0 F6 A9 02 85 01 A2 1E 85 "
        "02 CA D0 FB 4C 10 F0",
}


def rom_from_hex(hexstring: str) -> bytearray:
    rom = bytearray(4096)
    program = bytes.fromhex(hexstring)
    rom[:len(program)] = program
    rom[0xFFC] = 0x00  # Reset vector low byte ($F000)
    rom[0xFFD] = 0xF0  # Reset vector high byte
    return rom


##########################################################################################
# Supporting classes

class SupportsBusReadWrite(Protocol):
    def read(self, addr: int, /) -> int: ...
    def write(self, addr: int, val: int, /) -> None: ...


class Cpu6507:
    # Just to satisfy Pycharm:
    read: Callable[[int], int]
    write: Callable[[int, int], None]

    def __init__(self, bus: SupportsBusReadWrite):
        self.read = bus.read
        self.write = bus.write

        # Registers & Status Flags
        self.pc = (self.read(0xFFFD) << 8) | self.read(0xFFFC)
        self.a = 0
        self.x = 0
        self.y = 0
        self.sp = 0xFD
        self.flag_z = False
        self.flag_n = False
        self.flag_c = False
        self.flag_v = False
        self.flag_i = False
        self.flag_d = False
        self.cycles_left = 0

        # Opcode list: (op_fn, addr_fn, base_cycles, page_penalty)
        self.opcodes: list[
            tuple[Callable[[int], None], Callable[[], tuple[int, bool]], int, bool]
        ] = list(map({
            # Flags & Stack
            0x78: (self._op_sei, self._am_imp, 2, False),
            0xD8: (self._op_cld, self._am_imp, 2, False),
            0x18: (self._op_clc, self._am_imp, 2, False),
            0x9A: (self._op_txs, self._am_imp, 2, False),

            # Loads & Stores
            0xA9: (self._op_lda, self._am_imm, 2, False),
            0xA5: (self._op_lda, self._am_zp,  3, False),
            0xA2: (self._op_ldx, self._am_imm, 2, False),
            0x85: (self._op_sta, self._am_zp,  3, False),
            0x95: (self._op_sta, self._am_zpx, 4, False),

            # Math & Counters
            0x69: (self._op_adc, self._am_imm, 2, False),
            0xE6: (self._op_inc, self._am_zp,  5, False),
            0xCA: (self._op_dex, self._am_imp, 2, False),

            # Branches & Jumps
            0xD0: (self._op_bne, self._am_rel, 2, False),
            0x4C: (self._op_jmp, self._am_abs, 3, False),
        }.get, range(OPCODES_COUNT), [
            (self._op_unimplemented, self._am_imp, 2, False)
        ] * OPCODES_COUNT))

    def fetch_byte(self) -> int:
        val = self.read(self.pc)
        self.pc = (self.pc + 1) & 0xFFFF
        return val

    def update_zn(self, val: int):
        val &= 0xFF
        self.flag_z = val == 0
        self.flag_n = bool(val & 0x80)

    # --- Addressing Modes (Return: (effective_addr, page_crossed)) ---
    # noinspection PyMethodMayBeStatic
    def _am_imp(self) -> tuple[int, bool]:
        """Implicit, no address needed: """
        return 0, False

    def _am_imm(self) -> tuple[int, bool]:
        addr = self.pc
        self.pc = (self.pc + 1) & 0xFFFF
        return addr, False

    def _am_zp(self) -> tuple[int, bool]:
        return self.fetch_byte(), False

    def _am_zpx(self) -> tuple[int, bool]:
        return (self.fetch_byte() + self.x) & 0xFF, False

    def _am_abs(self) -> tuple[int, bool]:
        lo = self.fetch_byte()
        hi = self.fetch_byte()
        return (hi << 8) | lo, False

    def _am_rel(self) -> tuple[int, bool]:
        offset = self.fetch_byte()
        signed = offset - 256 if offset >= 128 else offset
        addr = (self.pc + signed) & 0xFFFF
        return addr, (self.pc & 0xFF00) != (addr & 0xFF00)

    # --- Operation Handlers ---
    def _op_unimplemented(self, _addr: int):
        bad_op = self.read((self.pc - 1) & 0xFFFF)
        raise NotImplementedError(f"Opcode ${bad_op:02X} at PC=${self.pc - 1:04X}")

    def _op_sei(self, _addr: int):
        self.flag_i = True

    def _op_cld(self, _addr: int):
        self.flag_d = False

    def _op_clc(self, _addr: int):
        self.flag_c = False

    def _op_txs(self, _addr: int):
        self.sp = self.x

    def _op_lda(self, addr: int):
        self.a = self.read(addr)
        self.update_zn(self.a)

    def _op_ldx(self, addr: int):
        self.x = self.read(addr)
        self.update_zn(self.x)

    def _op_sta(self, addr: int):
        self.write(addr, self.a)

    def _op_adc(self, addr: int):
        val = self.read(addr)
        total = self.a + val + (1 if self.flag_c else 0)
        self.flag_v = bool(~(self.a ^ val) & (self.a ^ total) & 0x80)
        self.flag_c = total > 0xFF
        self.a = total & 0xFF
        self.update_zn(self.a)

    def _op_inc(self, addr: int):
        """Increment value at addr by 1"""
        val = (self.read(addr) + 1) & 0xFF
        self.write(addr, val)
        self.update_zn(val)

    def _op_dex(self, _addr: int):
        self.x = (self.x - 1) & 0xFF
        self.update_zn(self.x)

    def _op_bne(self, addr: int):
        if not self.flag_z:
            page_crossed = (self.pc & 0xFF00) != (addr & 0xFF00)
            self.cycles_left += 2 if page_crossed else 1
            self.pc = addr

    def _op_jmp(self, addr: int):
        self.pc = addr

    def tick(self):
        if self.cycles_left > 1:
            self.cycles_left -= 1
            return

        op_fn, addr_fn, base_cycles, page_penalty = self.opcodes[self.fetch_byte()]
        addr, page_crossed = addr_fn()
        self.cycles_left = base_cycles + (1 if (page_penalty and page_crossed) else 0)
        op_fn(addr)


class Tia:
    """Television Interface Adaptor and the TV itself"""
    def __init__(self, palette: list[tuple[int, int, int]]):
        # TV behavior, real TIA has no framebuffer or scanline counter
        self.framebuffer = bytearray(160 * 192 * 3)
        self.frame_ready = False
        self.beam_y = 0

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

    def _reg_unimplemented(self, _val) -> None:
        pass

    # --- Register Write Handlers ---
    def _w_vsync(self, val: int):
        """0x00: VSYNC (W): pulls beam up on edge rise"""
        new_vsync = bool(val & 0x02)
        if new_vsync and not self.vsync:
            # TODO: should wait for 3 full scanlines (and/or?) falling edge
            self.frame_ready = True
            self.beam_y = 0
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
        bg_rgb = (0, 0, 0) if self.vblank else self.palette[self.colubk >> 1]
        p0_rgb = self.palette[self.colup0 >> 1]

        for _ in range(cycles):
            if HORIZONTAL_BLANK <= beam_x < SCANLINE_TICKS and 40 <= beam_y < 232:
                px = beam_x - HORIZONTAL_BLANK
                py = beam_y - 40

                offset = px - self.p0_x
                if not self.vblank and 0 <= offset < 8 and (self.grp0 & (0x80 >> offset)):
                    rgb = p0_rgb
                else:
                    rgb = bg_rgb

                idx = (py * 160 + px) * 3
                fb[idx] = rgb[0]
                fb[idx + 1] = rgb[1]
                fb[idx + 2] = rgb[2]

            beam_x += 1
            if beam_x == SCANLINE_TICKS:
                beam_x = 0
                beam_y += 1
                self.wsync = False

            if beam_y >= MAX_SCANLINES:
                # Force new frame as if TV issued it
                self.frame_ready = True
                beam_y = 0

        self.beam_x = beam_x
        self.beam_y = beam_y


class Riot6532:
    def __init__(self):
        self.ram = bytearray(128)
        self.swcha = 0xFF  # Joysticks (all bits 1 = centered/unpressed)
        self.swchb = 0x0B  # Console switches (Color TV, Difficulty B)
        self.intim = 0
        self.prescaler = 1024
        self.sub_cycles = 0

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
        if reg == 0x14:    # TIM1T
            self.intim, self.prescaler, self.sub_cycles = val, 1, 0
        elif reg == 0x15:  # TIM8T
            self.intim, self.prescaler, self.sub_cycles = val, 8, 0
        elif reg == 0x16:  # TIM64T
            self.intim, self.prescaler, self.sub_cycles = val, 64, 0
        elif reg == 0x17:  # T1024T
            self.intim, self.prescaler, self.sub_cycles = val, 1024, 0

    def tick(self):
        self.sub_cycles += 1
        if self.sub_cycles >= self.prescaler:
            self.sub_cycles = 0
            if self.intim == 0:
                self.intim = 0xFF
                self.prescaler = 1  # Underflow switches prescaler to 1 cycle/tick
            else:
                self.intim -= 1


class Atari2600:
    """Main emulator class, acting as the bus for all components"""
    def __init__(self, rom: bytearray):
        self.rom = rom
        self.tia = Tia(NTSC_PALETTE)
        self.riot = Riot6532()
        self.cpu = Cpu6507(self)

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
            # TIA itself, not the bus, is hardwired to pause the CPU by pulling its RDY pin low
            if not tia.wsync:
                cpu.tick()


def main():
    pygame.init()
    window_size = int(SAFE_AREA[0] * PIXEL_ASPECT_RATIO * SCALE), int(SAFE_AREA[1] * SCALE)
    print(f"Window size: {window_size}, native {SAFE_AREA}, {PIXEL_ASPECT_RATIO} PAR, {SCALE}x scale")
    screen = pygame.display.set_mode(window_size)
    title = "Atari 2600 Emulator"
    pygame.display.set_caption(title)
    clock = pygame.time.Clock()

    emu = Atari2600(rom_from_hex(TEST_ROMS["hello_world"]))

    frame_counter_title = 0
    running = True
    while running:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False

        emu.run_frame()

        frame_surface = pygame.image.frombuffer(emu.tia.framebuffer, SAFE_AREA, "RGB")
        scaled_surface = pygame.transform.scale(frame_surface, window_size)
        screen.blit(scaled_surface, (0, 0))
        pygame.display.flip()

        frame_counter_title += 1
        if frame_counter_title >= FPS / 2:
            pygame.display.set_caption(f"{title} - {clock.get_fps():0.1f} FPS")
            frame_counter_title = 0
        clock.tick(FPS)

    pygame.quit()


if __name__ == "__main__":
    main()
