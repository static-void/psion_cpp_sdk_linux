# ER5 SDK validation

The tested host was Debian 13.8 amd64 with GCC 14.2, GNU make 4.4,
Flex 2.6.4, Bison 3.8.2, and Perl 5.40. The original Windows tools
ran under Wine 10 in a dedicated 32-bit prefix. The installer used the
archives from this checkout and made no network requests.

## Resource compiler

The bundled sdk2unix resource compiler originated from a later Symbian
release. For the same single-resource input, the ER5 Windows compiler
started its output with two little-endian words. The first locates the
index and the second gives the index length. The payload starts at byte
four, and the last index entry points back to the start of the index.
The sdk2unix compiler instead wrote a 16-byte UID record (including
0x101f4a6b), flags, the maximum uncompressed resource size, and a
Unicode-compression bitmap. Removing that prefix alone would leave the
index, Unicode layout and offsets incompatible with ER5.

The port also truncated pointers to 32 bits when it passed link and size
markers to the resource writer. A forward link could therefore crash on
amd64. Empty strings exposed a separate assertion when writing SDK
resources such as Cosmiley. The native writer now emits the ER5 index
and packed UTF-16LE fields, and keeps the full width of stream pointers.

The Flex/Bison build retains the historical grammar productions and
precedence, with adaptations for Bison's parser interface and Flex's
start conditions. It accepts GCC preprocessor line markers, including
absolute Linux paths, without removing them from the ARM build.
The Windows tool accepts reserved words as resource names in directives
such as `NAME WORD`, and accumulates numeric literals modulo 2^32
before applying range checks. The native compiler reproduces both
behaviors. The unmodified Word resource was also compared directly
against the Windows output after generating its bitmap header.

`tests/regression.py` compares all eight ANSI and Unicode resource builds
to the reference hashes. The inputs exercise empty files, unaligned
Unicode, enums, arrays, length prefixes, default values, arithmetic,
escaped text, forward links, and the bundled Cosmiley resource.
The test compares RSC files byte for byte and normalizes CRLF to LF in RSG
headers. A separate check verifies that invalid input reports the Linux
source path and line number and exits without a resource output.

## ARM images and import libraries

The archived sdk2unix PE fixtures for `esidplay` and `snus` translate to
the same ARM E32 file bytes with native petran and with the original
ER5 Windows petran. The comparisons check the ARM machine type and
the actual converter version, then omit the converter build number and
timestamp. The archives used Windows builds 110 and 156, the bundled
SDK uses Windows build 110, and native petran identifies itself as
build 175.

Both converters crashed on some newly linked PE files, including
`dfbosrd2.exe` and `tcone0.exe`. The PE link map showed that the generated
import archive used Windows path separators in its head and tail member
names. The PE linker sorted those names after the import stubs. The
resulting descriptors pointed at empty import tables while the
relocations referenced actual entries earlier in the section. The
Unix dlltool now uses a consistent path separator and the native
translator reports an error if a relocation falls outside the declared
import tables. The link regression creates a new import library, links
a new ARM PE, translates it natively, and compares that E32 image with
the Windows conversion when run with `--wine`. The complete Cosmiley
application also matched both converters with the same exclusions,
and its E32 export table contained the single application factory.

The ARM generator also keeps frozen export definitions when a project
provides them, emits `NONAME` in the order dlltool expects, and places
the application factory at ordinal 1 for generated app exports.
dlltool now exits with an error on invalid export syntax.

## Example builds

The build sweep covers all 220 shipped MMP projects, including the 128
under `epoc32ex`. It uses a separate copy of the SDK, builds the MARM
`rel` configuration, and records a result and logs for each project.
It follows the BOSS tutorial's dependency variants and runs the bitmap
compiler for Word before building the project. A successful build
includes an ARM E32 image or the project's library archive. The sweep
built **219 of 220 projects**, including all 128 projects under
`epoc32ex`. [Full project results](marm-rel.tsv)

`boss/opx0/bossenx.mmp` is the remaining failure. It expects
`epoc32/include/opx.def`, which the archive omits. The original tutorial
documents a WINS-specific setup. Pointing the project at the shipped
`epoc32/release/marm/opx.def` reaches the ARM link, where that definition
requires a `Version(void)` export the BOSS source does not implement.
The ARM export contract for this example remains unresolved.

Hardware execution, Unicode ARM executables, the WINS toolchain, SIS and
AIF packaging, and rebuild-and-replace of Psion ROM components remain
outside the validation performed here. The historical ARM CPU and
interworking warnings are still emitted by the bundled GCC toolchain.
