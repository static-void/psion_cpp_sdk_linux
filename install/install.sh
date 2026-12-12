#!/bin/sh
set -eu

sources=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd -P)
destination=${1:-"$sources/.."}
if [ "$#" -gt 1 ]; then
    echo "Usage: $0 [installation-directory]" >&2
    exit 2
fi
mkdir -p -- "$destination"
destination=$(CDPATH='' cd -- "$destination" && pwd -P)
case "$destination" in
    *[!a-zA-Z0-9_./-]*)
        echo "Use only ASCII letters, digits, and the characters _, ., - and / in the full installation path." >&2
        echo "For example, /tmp/er5-sdk works. Spaces and colons are unsupported." >&2
        exit 2
        ;;
esac

compiler=$destination/gcc-3.0-psion-98r2-9
sdk=$destination/epoc_cpp_sdk
build=$destination/.epoc-build
setup=$destination/start_epoc_sdk.sh
for path in "$compiler" "$sdk" "$build" "$setup"; do
    if [ -e "$path" ] || [ -L "$path" ]; then
        echo "Installation path already exists: $path" >&2
        exit 1
    fi
done

export LC_ALL=C
unset TMP
umask 022
mkdir "$build"
trap 'status=$?; if [ "$status" -ne 0 ]; then echo "Installation failed. See $build/install.log" >&2; fi' EXIT
jobs=${JOBS:-$(getconf _NPROCESSORS_ONLN)}
echo "Installing the ER5 SDK into $destination (log: $build/install.log)"
(
    set -ex
    cd "$build"

    tar xf "$sources/gcc-3.0-psion-98r2-9-src.tar.gz"
    patch --batch -p1 < "$sources/gcc-3.0-psion-98r2-9-patch"
    mkdir gcc
    cd gcc
    # The build predates x86-64 and the existing port builds its host tools in ILP32.
    CC='gcc -m32 -std=gnu89 -Wno-error=incompatible-pointer-types -Wno-error=int-conversion' \
        ../src/configure --prefix="$compiler" --target=arm-epoc-pe --host=i386-pc-linux-gnu
    make -j"$jobs" all-binutils all-gas all-ld all-byacc all-flex all-bison
    for component in binutils gas ld; do
        make -C "$component" install
    done
    make -C gcc -j1 LANGUAGES='c c++'
    make -C gcc LANGUAGES='c c++' install
    cd "$compiler/bin"
    for tool in arm-epoc-pe-*; do
        ln -s "$tool" "arm-pe-${tool#arm-epoc-pe-}"
    done

    cd "$build"
    tar xf "$sources/sdk2unix-1.9.tar.gz"
    patch --batch -p0 < "$sources/sdk2unix-1.9-patch"
    for changes in "$sources"/sdk2unix-*.patch; do
        [ -f "$changes" ] || continue
        patch --batch -p0 < "$changes"
    done
    cd sdk2unix-1.9
    for helper in bmconv-1.1.0-2 makesis-2.0.0 petran-1.1.0 rcomp-7.0.1; do
        # petran and uidcrc share an object file in the legacy recursive build.
        make -C "helpers/$helper" -j"$jobs"
    done
    install -m755 helpers/bmconv-1.1.0-2/src/bmconv helpers/makesis-2.0.0/src/makesis \
        helpers/petran-1.1.0/e32uid/uidcrc helpers/petran-1.1.0/petran/petran \
        helpers/rcomp-7.0.1/src/rcomp "$compiler/bin"
    gcc -m32 -std=gnu89 genaif/genaif.c -o "$compiler/bin/genaif"
    cp -R data/gcc539/makerules "$compiler/lib"
    install -m755 bin/xmakesis.pl "$compiler/bin"

    cd "$build"
    unzip -q -LL "$sources/cpp.zip"
    mv cpp "$sdk"
    chmod -R u+rwX "$sdk"
    cd "$sdk/epoc32"
    tar xf "$sources/gnupoc.er5.patch.011.tar.gz"
    find tools -type f \( -name '*.pm' -o -name '*.pl' \) -exec sed -i 's/\r$//' {} +
    patch --batch -p1 -E -d tools < gnupoc.er5.patch.011
    patch --batch -p2 < "$sources/gnupoc.er5.patch.011-patch"
    for changes in "$sources"/gnupoc-*.patch; do
        [ -f "$changes" ] || continue
        patch --batch -p0 < "$changes"
    done
    chmod +x tools/*

    cd "$sdk"
    mkdir tmp
    # The archive uses Windows line endings and case-insensitive paths.
    find . -type f \( -name '*.c' -o -name '*.cpp' -o -name '*.h' -o -name '*.hrh' \
        -o -name '*.inl' -o -name '*.ra' -o -name '*.mbg' -o -name '*.rh' -o -name '*.rss' \
        -o -name '*.rsg' -o -name '*.mmp' -o -name '*.pm' -o -name '*.pl' -o -name '*.ini' \
        -o -name '*.sh' -o -name '*.txt' \) -exec sed -i 's/\r$//' {} +
    find . -type f \( -name '*.c' -o -name '*.cpp' -o -name '*.h' -o -name '*.inl' \
        -o -name '*.hrh' -o -name '*.rss' -o -name '*.rh' -o -name '*.ra' \) \
        -exec perl -pi -e '
            sub sdk_path { my $path = lc shift; $path =~ tr{\\}{/}; return $path; }
            s{(^\s*#\s*include\s*["<])([^">]+)([">])}{$1 . sdk_path($2) . $3}e;
        ' {} +
    find . -type f \( -name '*.c' -o -name '*.cpp' -o -name '*.h' \) \
        -exec sed -Ei -e 's/^([[:space:]]*const[[:space:]]+)([A-Za-z_][A-Za-z0-9_]*[[:space:]]*=)/\1int \2/' \
        -e 's/inline operator!=/inline TBool operator !=/' {} +
    # Lowercase only path directives in bundled projects. C++ identifiers,
    # preprocessor macros, and export names retain their original case.
    find . -type f -name '*.mmp' -exec sed -Ei \
        's/^([[:space:]]*(project|subproject|source|target|targetpath|resource|systemresource|userinclude|systeminclude|library|staticlibrary|linkas|firstobject|object|deffile|document|aif|bitmap)[[:space:]]+)(.*)$/\1\L\3/I' {} +
    for changes in "$sources"/examples-*.patch; do
        [ -f "$changes" ] || continue
        patch --batch -p0 < "$changes"
    done

    cp "$sources/start_epoc_sdk.sh" "$setup"
) > "$build/install.log" 2>&1
echo "Installation complete. In Bash, run: source $setup"
