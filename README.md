Simple Atari 2600 Emulator in Python
====================================

Who needs Stella for Adventure?

### Features:
- 6507 CPU is 14 bytes away from full completion on
    [Klaus Dormann Functional Test](https://github.com/Klaus2m5/6502_65C02_functional_tests)
- Besides `pygame` it only imports `typing` for type annotations, and that's it!
    Eventually it'll likely also import `os`, `sys`, `argparse` and `pathlib`, but not much more.
- Single file (for now), ~1000 lines only!

### Goals:
- Vast majority of commercially-released game library playable. 80% minimum, preferably 95%+.
- Pure Python, standard-library only with Pygame as frontend for display, sound and input.
- 60 FPS fullscreen in a nicely-scaled lare enough window (~5x, for 1280x960)
- Be easy to read and understand, making liberal use of constants and comments
- Use standard, conventional names and API for constants, methods, etc. 

### Rules:
- No Cython, C wrappers, external binaries or low-level wizardry.

- Clean room / Chinese Wall: No code from Stella, DASM or other projects.
    - However, their tech specs and data are invaluable, such as Stella's NTSC palette and DASM's
      `vcs.h` and `common.h` constants and macros. It also keeps terminology consistent within
      the community.

- No AI implementation.

    AI may be used for generating data, proofreading, and general consulting,
    for example to save me the hassle of crafting the 256 `opcodes` list by hand.
    But it won't code `ADC/SBC` for me. 

    OK prompts and tasks:
    - _Easiest games to emulate, requiring little over `COLUBK` to show something?_
    - _Do I **really** need to implement BCD mode, "illegal" opcodes, or cycle-accurate
      CPU / TIA execution behavior for basic games? How far can I get away without it?_
    - _So, `JSR` pushes PC "minus-one" compared which address exactly? Why it was the 6502
      designed this way? And if `RTS` adjusts for that, why `RTI` doesn't?
      And `BRK` does **what**? You **gotta** be kidding me!_
    - _Is this poorly scanned PDF manual really needed, or is already covered by those others?_
    - _How does the NTSC Palette on Wikipedia compare to this chart?
      Or that website, or to Stella's? Which one should I choose, and why?_
    - _Frogger's screen is shaking, is it a bug, or expected from missing an illegal opcode
      or incomplete TIA / RIOT implementation?_ 

    Forbidden prompts:
    - _I'm tired of fiddling bits and masks, please do BCD mode for me._
    - _This essential but poorly scanned PDF manual is too long, boring and technical.
       Summarize it please_
    - _Frogger's screen is shaking, why? How to fix it?_ 
    - _"Create a complete Atari 2600 emulator in pure Python, using nothing but standard
      library and Pygame as backed, capable of running most of its licenced game library"_.
      Yeah, I bet it can do that.

### Non-goals:
- Recreate Stella. This is a hobby project, not meant to be a full-blown, state-of-the-art emulator
- Be perfectly cycle-accurate. Although it uses a cycle-based architecture, and it is currently
    fairly accurate (especially the 6507 CPU), it won't try to cover obscure corner cases or mimic
    sub-cycle behavior. 
- Run 100% of commercial games and homebrews. Requiring 8K bank-switching support or an extra
    in-cartridge RAM chip is fine, beyond that is not. If it runs Frogger and Pac-Man I'm happy.
- Have a ton of features like save states, rewind, palette and display options and GUI. You name
    a ROM file in the CLI arguments, it opens a window, you play.

### To-do, in no particular order:
- `Decimal Binary Mode` in 6507
- More dispatchers, more constants!
- TIA / RIOT full implementation
- Improve TIA scanline / vsync handling (more flexible overscan)
- Decouple Pygame from main
- Get Addressing Mode from opcode in 6502
- TIA's hottest loop optimization: `(r, g, b)` ⇒ `0x00bbggrr`
- Pygame inputs control: ESC, SPACE, ENTER, full-screen
- Tests and instrumentation
- Headless (no pygame) and Dummy (no emu) mode to ease profiling
- Bank-switching to support 8K+ ROMs
- Randomize RIOT on boot: RAM, INTIM
- Support compressed ROMs
- Logging for all messages
- Convert to multi-module package once ~1000 threshold met
- Sounds! Music! Joy!
