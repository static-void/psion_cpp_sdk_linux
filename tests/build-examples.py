#!/usr/bin/env python3
"""Build the supplied MMP projects and record results and per-project logs."""

import argparse
import csv
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys


def build(project, configuration, log):
    def diagnose(status):
        lines = log.read_text(errors="replace").splitlines()
        for line in reversed(lines):
            if ("No rule to make target" in line or "Segmentation fault" in line
                    or "undefined reference" in line or "has no import table entry" in line):
                return line.strip().replace(os.environ["EPOCROOT"] + "/", "")
        for line in reversed(lines):
            if re.search(r"(?:error:|No such file|not declared|undeclared|with no type|conversion from)", line):
                return line.strip().replace(os.environ["EPOCROOT"] + "/", "")
        return f"exit {status}"

    makefile = project.with_suffix(".marm")
    makefile.unlink(missing_ok=True)
    commands = [
        ("makmake", ["makmake", project.stem, "marm"]),
        ("make", ["make", "-B", "-j1", "-f", makefile.name, configuration]),
    ]
    with log.open("wb") as output:
        for stage, command in commands:
            output.write(("+ " + " ".join(command) + "\n").encode())
            output.flush()
            try:
                result = subprocess.run(command, cwd=project.parent, stdout=output,
                                        stderr=subprocess.STDOUT, timeout=120)
            except subprocess.TimeoutExpired:
                return stage, "timed out"
            if result.returncode:
                return stage, diagnose(result.returncode)
            if stage == "makmake" and not makefile.is_file():
                return stage, "no makefile generated"

    # Some old drivers return success without building anything. Verify the
    # generated target and its format in addition to the command exit status.
    generated = makefile.read_text(errors="replace")
    rule = re.search(rf"(?m)^{configuration}:", generated)
    if not rule:
        return "make", f"no {configuration} rule"
    target = re.search(r"(?im)^\s*TARGET\s+(\S+)", project.read_text(errors="replace"))
    if not target:
        return "verify", "no TARGET declaration"
    name = target[1].lower()
    if re.search(r"(?im)^\s*TARGETTYPE\s+EXEDLL\b", project.read_text(errors="replace")):
        name = str(Path(name).with_suffix(".exe"))
    image = Path(os.environ["EPOCROOT"]) / "epoc32/release/marm" / configuration / name
    if not image.is_file():
        return "verify", f"missing {name}"
    with image.open("rb") as artifact:
        header = artifact.read(20)
    if name.endswith(".lib"):
        valid = header.startswith(b"!<arch>\n")
    else:
        valid = header[16:20] == b"EPOC"
    return ("pass", name) if valid else ("verify", f"invalid {name}")


def boss_dependencies(sdk):
    """Read only the dependency calls in the original Boss batch file."""
    text = (sdk / "boss/group/edeps.bat").read_text()
    variants = {}
    for label, body in re.findall(r"(?m)^:([a-z]+[0-9])\n((?:(?!:).+\n)*)", text):
        variants[label] = [name for name in re.findall(r"(?m)^call \.\.\\(\w+)\\doebld ", body)
                           if name != label]
    return variants


def prepare_word(sdk, configuration, log):
    release = sdk / "epoc32/release/marm" / configuration
    release.mkdir(parents=True, exist_ok=True)
    with log.open("wb") as output:
        for folder, extension in [("resource", "mbw"), ("cdata", "mcl")]:
            directory = sdk / "word" / folder
            command = ["bmconv", "bld.txt"]
            output.write(f"+ cd word/{folder} && bmconv bld.txt\n".encode())
            output.flush()
            result = subprocess.run(command, cwd=directory, stdout=output,
                                    stderr=subprocess.STDOUT, timeout=60)
            if result.returncode or not all((directory / f"word.{ext}").is_file() for ext in ("mbg", "mbm")):
                return False
            shutil.copyfile(directory / "word.mbg", sdk / "epoc32/include/word.mbg")
            shutil.copyfile(directory / "word.mbm", release / f"word.{extension}")
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new directory for the logs and results.tsv")
    parser.add_argument("--configuration", choices=("rel", "urel", "deb", "udeb"), default="rel")
    parser.add_argument("--match", default="*", help="glob matched against paths relative to EPOCROOT")
    args = parser.parse_args()

    if "EPOCROOT" not in os.environ or not shutil.which("makmake"):
        parser.error("source start_epoc_sdk.sh in Bash first")
    installed_sdk = Path(os.environ["EPOCROOT"]).resolve()
    paths = sorted(p.relative_to(installed_sdk) for p in installed_sdk.rglob("*.mmp")
                   if p.relative_to(installed_sdk).match(args.match)
                   and p.relative_to(installed_sdk).parts[0] != "epoc32")
    if not paths:
        parser.error("no matching SDK projects")
    # Test the documented examples before testing the SDK's own components.
    paths.sort(key=lambda path: path.parts[0] != "epoc32ex")
    args.output = args.output.resolve()
    if args.output.is_relative_to(installed_sdk) or not re.fullmatch(r"[a-zA-Z0-9_./-]+", str(args.output)):
        parser.error("use an output path outside EPOCROOT without spaces or shell characters")
    args.output.mkdir(parents=True)
    sdk = args.output / "sdk"
    subprocess.run(["cp", "-a", "--reflink=auto", installed_sdk, sdk], check=True)
    os.environ["EPOCROOT"] = str(sdk)
    os.environ["TMP"] = str(sdk / "tmp")
    os.environ["PATH"] = os.environ["PATH"].replace(str(installed_sdk), str(sdk))

    os.environ["LC_ALL"] = "C"
    results = {}
    boss = boss_dependencies(sdk)
    active = {}
    for relative in paths:
        log = args.output / "logs" / relative.with_suffix(".log")
        log.parent.mkdir(parents=True, exist_ok=True)
        if relative.parts[0] == "boss":
            variant = relative.parts[1]
            for dependency in boss.get(variant, []):
                project = next((sdk / "boss" / dependency).glob("*.mmp"))
                if active.get(project.name) != project:
                    dep_log = log.with_suffix(f".{dependency}.log")
                    stage, detail = build(project, args.configuration, dep_log)
                    if stage == "pass":
                        active[project.name] = project
                    else:
                        active.pop(project.name, None)
                        print(f"{relative}: {dependency} prerequisite: {detail}", flush=True)
            if relative.stem in ("bosseng", "bossview", "tuiedit"):
                active.pop(relative.name, None)
        if relative == Path("word/group/word.mmp"):
            if not prepare_word(sdk, args.configuration, log.with_suffix(".bmconv.log")):
                results[relative] = ("bmconv", "could not generate Word bitmap resources")
                continue
        results[relative] = build(sdk / relative, args.configuration, log)
        if relative.parts[0] == "boss" and results[relative][0] == "pass":
            active[relative.name] = sdk / relative

    # Sample DLLs and import libraries may have been built later in the sweep.
    for relative, (stage, _) in results.items():
        log = args.output / "logs" / relative.with_suffix(".log")
        if stage == "make" and re.search(r"No rule to make target .*\.lib['\u2019]", log.read_text(errors="replace")):
            retry = log.with_suffix(".retry.log")
            results[relative] = build(sdk / relative, args.configuration, retry)

    passed = sum(stage == "pass" for stage, _ in results.values())
    with (args.output / "results.tsv").open("w", newline="") as table:
        writer = csv.writer(table, delimiter="\t", lineterminator="\n")
        writer.writerow(("project", "stage", "result"))
        for relative, (stage, result) in sorted(results.items()):
            writer.writerow((relative, stage, result))

    print(f"{args.configuration}: {passed}/{len(paths)} built. See {args.output / 'results.tsv'}")
    return passed != len(paths)


if __name__ == "__main__":
    sys.exit(main())
