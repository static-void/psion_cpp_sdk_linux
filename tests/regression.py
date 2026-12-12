#!/usr/bin/env python3
"""Compare native ER5 resources and executables with Windows reference output."""

import argparse
from hashlib import sha256
import os
from pathlib import Path
import subprocess
import tarfile
from tempfile import TemporaryDirectory
from zipfile import ZipFile


HERE = Path(__file__).resolve().parent
INSTALL = HERE.parent / "install"
PETRAN_FIXTURES = "sdk2unix-1.9/helpers/petran-1.1.0/test/"


def run(command, directory, **kwargs):
    result = subprocess.run(command, cwd=directory, capture_output=True, timeout=120, **kwargs)
    if result.returncode:
        raise RuntimeError(f"{command!r} exited {result.returncode}\n"
                           + (result.stdout + result.stderr).decode(errors="replace"))
    return result.stdout


def compare(actual, expected, name):
    if actual != expected:
        raise AssertionError(f"{name} differs (SHA-256 {sha256(actual).hexdigest()} vs "
                             f"{sha256(expected).hexdigest()})")


def compile_resource(command, options, source, name, directory):
    run([*command, *options, f"-s{source}", f"-i{source}",
         f"-o{name}.rsc", f"-h{name}.rsg"], directory)
    return {
        extension: (directory / f"{name}.{extension}").read_bytes()
        for extension in ("rsc", "rsg")
    }


def resource_tests(sdk, directory, use_wine):
    expected = dict(line.split() for line in (HERE / "resource-sha256.txt").read_text().splitlines()
                    if line and not line.startswith("#"))
    sources = [
        *sorted((HERE / "fixtures").glob("*.rss")),
        sdk / "epoc32ex/cone/cosmiley.rss",
    ]
    for source in sources:
        for mode, options in [("ansi", []), ("unicode", ["-u"])]:
            name = f"{source.stem}-{mode}"
            cpp = ["arm-pe-cpp", "-I", str(source.parent), "-I", str(sdk / "epoc32/include"),
                   "-DLANGUAGE_sc"]
            if options:
                cpp.append("-D_UNICODE")

            # Native rcomp receives the real cpp line markers and absolute paths.
            preprocessed = run([*cpp, str(source)], directory)
            (directory / "native input.rpp").write_bytes(b"/* comment */\n// comment\n" + preprocessed)
            native = compile_resource(["rcomp"], options, "native input.rpp", name, directory)
            if use_wine:
                (directory / "reference.rpp").write_bytes(run([*cpp, "-P", str(source)], directory))
                reference = compile_resource(["wine", "./rcomp.exe"], options, "reference.rpp",
                                             name + "-ref", directory)
            for extension, contents in native.items():
                key = f"{name}.{extension}"
                # The Windows compiler emits CRLF in text headers only.
                if extension == "rsg":
                    contents = contents.replace(b"\r\n", b"\n")
                if use_wine:
                    original = reference[extension]
                    if extension == "rsg":
                        original = original.replace(b"\r\n", b"\n")
                    compare(contents, original, key)
                digest = sha256(contents).hexdigest()
                if expected.get(key) != digest:
                    raise AssertionError(f"{key}: got {digest}, expected {expected.get(key)}")
            print(f"PASS {name}.rsc/.rsg", flush=True)

    bad_input = directory / "broken.rpp"
    bad_input.write_text('# 42 "/tmp/sdk source/invalid.rh" 1\nSTRUCT BAD { BYTE a = ; }\n')
    failure = subprocess.run(["rcomp", "-sbroken.rpp", "-obroken.rsc", "-hbroken.rsg"],
                             cwd=directory, capture_output=True, timeout=30)
    assert failure.returncode > 0, "invalid resource must produce a normal error exit"
    diagnostics = failure.stderr.replace(b"\\", b"/")
    assert b"/tmp/sdk source/invalid.rh(42)" in diagnostics, failure.stderr
    assert not (directory / "broken.rsc").exists(), "parse errors must leave no resource file"
    print("PASS rcomp source location and parse failure", flush=True)


def e32_without_converter_metadata(image, converter_build):
    assert image[16:20] == b"EPOC"
    assert int.from_bytes(image[20:24], "little") == 0x2000, "expected an ARM E32 image"
    assert image[32:34] == b"\x01\x00", "expected an E32 v1.00 tool version"
    assert int.from_bytes(image[34:36], "little") == converter_build
    # E32ImageHeader.iVersion.iBuild and iTime differ between tool builds/runs.
    return image[:34] + image[44:]


def executable_tests(directory, use_wine):
    with tarfile.open(INSTALL / "sdk2unix-1.9.tar.gz") as archive:
        # The archived references were captured with two Windows petran builds.
        for name, captured_build in [("esidplay", 110), ("snus", 156)]:
            source = f"{name}.exe.pe"
            (directory / source).write_bytes(archive.extractfile(PETRAN_FIXTURES + source).read())
            captured = archive.extractfile(PETRAN_FIXTURES + f"{name}.exe.ref").read()
            reference = e32_without_converter_metadata(captured, captured_build)
            arguments = ["-nocall", "-uid1", "0x1000007a", "-uid2", "0", "-uid3", "0"]
            run(["petran", source, f"{name}-native.exe", *arguments], directory)
            native = (directory / f"{name}-native.exe").read_bytes()
            compare(e32_without_converter_metadata(native, 175), reference, name)
            if use_wine:
                run(["wine", "./petran.exe", source, f"{name}-ref.exe", *arguments], directory)
                original = (directory / f"{name}-ref.exe").read_bytes()
                compare(e32_without_converter_metadata(original, 110), reference, name + " Wine")
            print(f"PASS {name}.exe", flush=True)


def linker_test(directory, use_wine):
    """Build an import library and use it to produce a new PE and E32 image."""
    asm = HERE / "fixtures/import.s"
    definition = HERE / "fixtures/import.def"
    run(["arm-pe-as", "-o", "import.o", str(asm)], directory)
    run(["arm-pe-dlltool", "--as=arm-pe-as", "--def", str(definition),
         "--dllname", "fixture[00000001].dll", "--output-lib", "fixture.lib"], directory)
    link = ["arm-pe-ld", "-e", "_E32Startup", "--image-base", "0x400000"]
    objects = ["import.o", "fixture.lib"]
    run([*link, "--base-file", "import.bas", "-o", "import-initial.pe", *objects], directory)
    run(["arm-pe-dlltool", "--as=arm-pe-as", "--base-file", "import.bas",
         "--output-exp", "import.exp", *objects], directory)
    run([*link, "-o", "import.pe", "import.exp", *objects], directory)

    arguments = ["-nocall", "-uid1", "0x1000007a", "-uid2", "0", "-uid3", "0"]
    run(["petran", "import.pe", "import-native.exe", *arguments], directory)
    native = (directory / "import-native.exe").read_bytes()
    assert int.from_bytes(native[84:88], "little") == 1, "expected one imported DLL"
    assert b"fixture[00000001].dll\0" in native
    if use_wine:
        run(["wine", "./petran.exe", "import.pe", "import-ref.exe", *arguments], directory)
        reference = (directory / "import-ref.exe").read_bytes()
        compare(e32_without_converter_metadata(native, 175),
                e32_without_converter_metadata(reference, 110), "linked ARM image")
    print("PASS linking a DLL import and converting the resulting PE", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wine", action="store_true", help="also run the originals in WINEPREFIX")
    args = parser.parse_args()
    if "EPOCROOT" not in os.environ:
        parser.error("source start_epoc_sdk.sh first")
    if args.wine and not os.environ.get("WINEPREFIX"):
        parser.error("set WINEPREFIX to a dedicated ER5 Wine prefix")
    cwd = Path(os.environ["EPOCROOT"]).resolve()
    os.environ["LC_ALL"] = "C"

    with TemporaryDirectory(prefix="epoc-er5-test-") as temporary:
        directory = Path(temporary)
        if args.wine:
            os.environ.setdefault("WINEDEBUG", "-all")
            with ZipFile(INSTALL / "cpp.zip") as archive:
                for tool in ("rcomp", "petran"):
                    (directory / f"{tool}.exe").write_bytes(
                        archive.read(f"Cpp/EPOC32/Tools/{tool.upper()}.EXE"))
        resource_tests(cwd, directory, args.wine)
        executable_tests(directory, args.wine)
        linker_test(directory, args.wine)


if __name__ == "__main__":
    main()
