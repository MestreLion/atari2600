Reference sources
=================

Reference material used, and their sources

6502 / 6507 CPU
---------------
- [MCS6500 Microcomputer Family Programming Manual](6500-50A_MCS6500pgmManJan76.pdf):
  The official reference, covering not only the 6502, published by its original manufacturer, MOS.
  - [Internet Archive](https://archive.org/details/6500-50a_mcs6500pgmmanjan76)
    ([direct](https://archive.org/download/6500-50a_mcs6500pgmmanjan76/6500-50A_MCS6500pgmManJan76.pdf))

Online browsable references, way more palatable and friendly than the above: 

- [6502 Instruction Set](https://www.masswerk.at/6502/6502_instruction_set.html):
  interactive table with in-depth information by **Masswerk**, which also hosts a nice
  [virtual 6502 / Emulator](https://www.masswerk.at/6502/)

- [Programming 6502](https://6502.org/users/obelisk/6502/index.html)
  Another extensive 6502 reference, by the late **Andrew Jacobs** (aka Obelisk/BitWise).


TIA / RIOT
----------

Mandatory full read:

- [Stella Programmer's Guide](Stella_Programmers_Guide_20241214.pdf):
    _**THE**_ Book for making this emulator, and for any Atari 2600-related development.
    - Latest, improved PDF posted by **Dionoid** in AtariAge Forum topic
      [Stella Programmer's Guide: Digital download + Print on demand](https://forums.atariage.com/topic/278499-s/)
      ([direct](https://forums.atariage.com/applications/core/interface/file/attachment.php?id=1178571&key=e7290beb7e76ae4433ec0f2e967e5f34)).
    - An [online version](https://www.atariage.com/2600/programming/2600_101/docs/stella.html)
      also referenced in AtariAge's [2600 101](https://atariage.com/2600/programming/2600_101/)
      by **Kirk Israel**, an amazing tutorial on its own.

Below are some official, hardware-oriented manuals. Sometimes needed for some obscure behavior:

- [Atari 2600 TIA Technical Manual](Atari_2600_TIA_Technical_Manual.pdf):
    Internal architecture of the TIA chip, polynomial counters, audio LFSRs, color-delay logic.
    - Found on [Internet Archive](https://archive.org/details/Atari_2600_TIA_Technical_Manual)
      ([direct](https://archive.org/download/Atari_2600_TIA_Technical_Manual/Atari_2600_TIA_Technical_Manual.pdf))

- [Atari 2600 VCS Field Service Manual](vcs_domestic_field_service_manual.pdf):
    Full console schematics and pinouts, including cartridge slot and controller ports
    - From [AtariMania 2600 Technical Documents](https://www.atarimania.com/machines/atari-2600/docs/3)
      ([direct](https://www.atarimania.com/2600/files/vcs_domestic_field_service_manual.pdf))

- [NMOS 6532 Datasheet](mos_6532_riot.pdf):
    RIOT datasheet, has very useful examples about exact timer behavior
    - From [6502.org MOS Technology Datasheets](https://6502.org/documents/datasheets/mos/)
      ([direct](https://6502.org/documents/datasheets/mos/mos_6532_riot.pdf))
