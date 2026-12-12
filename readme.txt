PSION EPOC R5 C++ SDK for Linux
=============================

This adapts the original PSION EPOC/Symbian R5 C++ SDK to build ARM software
on Linux. The compiler still targets the ER5 ARM PE and E32 image formats.

Installation
------------

Verified on Debian 13.8 (amd64) with GCC 14.2, GNU make 4.4, Flex 2.6.4
and Bison 3.8. The kernel needs support for running 32-bit x86 executables.

  sudo apt install build-essential gcc-multilib g++-multilib flex bison \
      zlib1g-dev unzip patch perl python3

From the checkout, install into the checkout or into a separate directory.

  ./install/install.sh
  # Or, for a separate installation:
  JOBS=8 ./install/install.sh /tmp/er5-sdk

The full installation path may use only ASCII letters, digits, and the
characters `_`, `.`, `-` and `/`. For example, `/tmp/er5-sdk` works.
Spaces and colons are rejected because the legacy build tools cannot
reliably handle them. The directory may already exist if it contains
no previous SDK installation or build files.

The SDK, compiler sources and historical patches come from this
repository. The installer works offline,
requires no Wine setup, and writes its log to .epoc-build/install.log in
the installation directory. JOBS controls the parallel portion of the host
build. The legacy GCC build runs serially because its makefile can compile
before generated headers exist.

install/clean.sh accepts the same optional directory and removes the SDK,
toolchain and build log there, including edits inside the installed SDK.

Building an ARM example
-----------------------

In Bash, source the installed environment file. Use its absolute path for
a separate installation.

  source ./start_epoc_sdk.sh
  cd "$EPOCROOT/epoc32ex/cone"
  makmake cosmiley marm
  make -f cosmiley.marm rel

The ARM release directory is $EPOCROOT/epoc32/release/marm/rel. Cosmiley
builds cosmiley.app, cosmiley.rsc, an import library and a link map. For
device installation, the app and resource go in System/Apps/Cosmiley.
Device execution remains unverified.

The generated ARM makefile uses native rcomp, petran and bmconv. Run its
recipes serially. ARM_KEEP_PE=1 retains the intermediate PE for inspection.
ARM_RCOMP, ARM_PETRAN and ARM_RCPPFLAGS let you select alternate converters.
For example, with an initialized Wine prefix:

  make -B -f cosmiley.marm rel ARM_RCPPFLAGS=-P \
      ARM_RCOMP="wine $EPOCROOT/epoc32/tools/rcomp.exe" \
      ARM_PETRAN="wine $EPOCROOT/epoc32/tools/petran.exe"

Regression checks and example results
-------------------------------------

From the checkout, with the SDK environment loaded:

  python3 tests/regression.py
  python3 tests/build-examples.py /tmp/er5-example-results

The first command checks resources against hashes captured from the Windows
rcomp, checks E32 images against the archived sdk2unix reference files, and
builds and links a new ARM PE against a generated import library. The second
builds the MMP projects in a copy of the SDK and saves the project results
and individual logs. The Debian 13 run built 219 of 220 projects,
including every project under epoc32ex. See docs/validation.md and
docs/marm-rel.tsv for the results and the remaining Boss OPX failure.

The original 32-bit Windows tools run under Wine 10 on Debian 13. To rerun
the comparisons against them, install Wine with 32-bit support and use a
dedicated prefix:

  sudo dpkg --add-architecture i386
  sudo apt update
  sudo apt install wine wine32:i386
  export WINEPREFIX="$HOME/.wine-er5"
  export WINEARCH=win32
  wineboot -u
  python3 tests/regression.py --wine

Known limitations
-----------------

Most of the work here went into getting MARM builds going. I've checked the
builds and the files they produce on Linux. The archive comes with ARM
libraries for rel and deb (release and debug). The resource compiler can
generate UTF-16 resources.  To build a complete Unicode ARM application you'll
also need the matching startup objects and import libraries.

You can build the ARM examples without Wine. Even Word's bitmap resources build
with the native bmconv. The original AIF writer and a few of the other old
utilities still need Wine. The Boss OPX example is the one build that still
fails in the ARM release sweep, however it doesnt build on windows with the
unmodified SDK either. See docs/validation.md for the details.

I got the WINS emulator running under Wine when I first put this SDK
together. Once you've loaded the SDK environment and set up Wine, you
can run the launcher like this.

  "$EPOCROOT/epoc32/tools/startemul.sh"

The launcher deletes and recreates the emulated C: drive inside the SDK, so
save anything you want to keep from it first. I had trouble getting the
emulator to run at different resolutions. Missing registry entries are my best
guess. That still needs looking into, along with building WINS applications
with Visual Studio 6 under Wine. The latest round of testing concentrated on
ARM.

WINS runs the EPOC API on top of x86 Windows and needs applications built
specifically for WINS. I'd still like to try WindEmu [1], which emulates the
Series 5mx itself and could let us test the same ARM binaries we put on the
machine.
It might even be possible to add a GDB stub. Bare-metal debugging would
be a start, and understanding EPOC threads would take more work.

Background
----------
The SDK, despite being based on GCC, was never intended to work on a Linux
system.  However, various parties worked to make it compatible with Linux,
using somewhat different approaches (though all were abandoned 10-20 years
ago). The SDK presented here is a mash up of the GnuPoc [2] and sdk2unix [3]
approaches.

The SDK consists of three parts:

1. Compiler
2. Headers, static libraries, example programs
3. Tools: for resource compiling, exe translation, the wins "emulator" etc

The C++ SDK originally relied on an ancient GCC 2.9. However thanks to a team
at the University of Szeged [4] a version of GCC 3.0 was also available, with
improved performance over the original gcc. With a lot of patching this
version builds on contemporary x86 Linux. The changes required
are based on patches from Jake Hamby (of GnuPoc), fixes for building old gccs
on modern systems, taken from an archive of Trevor Pound's blog [5], a backport
of the _bfd_ar_spacepad fixes to binutils [6], and other compatibility
fixes. The installer configures this toolchain for an i386 host and
builds its host binaries in 32-bit mode on amd64.

For the headers and example programs, the GnuPoc approach of lowercasing
archived filenames is retained. The installer also normalizes include paths
and the filename arguments to bundled MMP directives, and adds missing types
to old implicit-int C++ declarations. GnuPoc's Perl makmake generates GNU
makefiles for MARM. This repository keeps its earlier Perl and Wine patches
and adds native converter recipes for ARM.

sdk2unix provides the native resource compiler, executable converter and
other tools, including the ports by Alfred E. Heggestad. The previous port
built the native rcomp but used the Windows executable under Wine for ARM
resources. It also removed preprocessor line markers to work around Windows
path handling. Native rcomp now generates its scanner and parser with Flex
and Bison from the historical MKS lexer and yacc sources, writes ER5
resources, and accepts the line markers directly.

[1] https://github.com/Treeki/WindEmu
[2] https://web.archive.org/web/20220928110753/https://gnupoc.sourceforge.net/
[3] http://www.koeniglich.de/sdk2unix/symbian_sdk_on_unix.html
[4] https://web.archive.org/web/20170404055228/http://www.inf.u-szeged.hu/projectdirs/symbian-gcc/dload.php
[5] https://web.archive.org/web/20120516030400/https://www.trevorpounds.com/blog/?p=111
[6] https://sourceware.org/legacy-ml/binutils/2005-03/msg00180.html
