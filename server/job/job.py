#!/usr/bin/env python3
"""The job script inside the build container (spec sections 8.1 and 8.4).

    job build    Verilator → parse Vtop.h → shim.cpp → compile → link
    job check    Verilator and parse Vtop.h, no compilation
    job testbench    Icarus Verilog: iverilog → vvp, output and the waveform file
    job probe    what the job can access: network and writing (for the limits test)
    job pch <file>   a precompiled header; called when the image is built

The job reads /work/request.json and the project files in /work/src, writes /work/result.json
and, on a successful build, /work/out/sim.wasm and /work/out/sim.mjs. The job does not parse
Verilator messages: the text goes to the service as is.

Request:
    { "top": "top", "visibility": "all", "signals": ["top.u1.cnt"], "files": ["top.v"], "includeDirs": ["."],
      "parameters": {"N": 8}, "defines": {"FAST": true}, "dataFiles": ["rom.hex"],
      "vStandard": "1364-2005", "maxWasmBytes": 16777216, "jobs": 2 }
The field signals is present in mode "selected" only (decision 203): a build makes these signals readable
through a .vlt file; a check ignores it.
The field vStandard is the standard of .v files (+<standard>ext+v, also for .V); without it Verilator
reads them as SystemVerilog, as before the field existed.

Result (field status): ok, verilator_failed, c_code, toolchain_failed, oom, too_large.
Status c_code: the design would put its own C code into the model (decision 238); the field cCode is
{"file": path or null, "line": number or null} of the first such place.

Testbench request:
    { "files": ["top.v", "tb_top.v"], "roots": ["tb_top"], "includeDirs": ["."], "defines": {},
      "vStandard": "1364-2005", "tbSeconds": 90, "maxOutputBytes": 262144, "maxVcdBytes": 20971520 }
Testbench result (field status): ok, compile_failed, timeout, oom, toolchain_failed; fields compilerLog,
exitCode, stdout, truncated, vcd (whether /work/out/dump.vcd exists), vcdTooLarge.
The request field maxSeconds is the time limit of the job itself: when it expires, the job exits
with code 124, even if the service that started it is no longer running.
"""

from __future__ import annotations

import concurrent.futures
import json
import os
import pty
import re
import resource
import shutil
import signal
import socket
import subprocess
import sys
import termios
import threading
import time
from dataclasses import asdict
from pathlib import Path

import shimgen

WORK = Path(os.environ.get("FPGASIM_WORK", "/work"))
PREFIX = Path(os.environ.get("FPGASIM_PREFIX", "/opt/fpgasim"))
VL_INC = Path("/opt/verilator/include")
PCH = PREFIX / "rt" / "engine.pch"

# Verilator support files that sit in libfpgasim_rt.a (decision 5).
RT_VERILATOR = {"verilated", "verilated_dpi", "verilated_threads"}

# Model compile flags. The library (core/CMakeLists.txt) and the precompiled header
# are built with the same flags: if they differ, the compiler rejects the header.
CXXFLAGS = [
    "-std=c++20", "-O2", "-fbracket-depth=4096", "-w",
    "-DVM_COVERAGE=0", "-DVM_SC=0", "-DVM_TIMING=0", "-DVM_TRACE=0",
    "-DVM_TRACE_FST=0", "-DVM_TRACE_VCD=0", "-DVM_TRACE_SAIF=0",
    "-DVL_IGNORE_UNKNOWN_ARCH",
    f"-I{VL_INC}", f"-I{VL_INC}/vltstd", f"-I{PREFIX}/include",
    "-include", "cstdint",
]  # fmt: skip

LINK_FLAGS = [
    "-O2",
    "-sMODULARIZE=1", "-sEXPORT_ES6=1", "-sENVIRONMENT=worker,node",
    "-sALLOW_MEMORY_GROWTH=1", "-sINITIAL_MEMORY=33554432", "-sMAXIMUM_MEMORY=536870912",
    "-sASSERTIONS=0",
    "-sEXPORTED_FUNCTIONS=_fs_init,_fs_alloc,_fs_free,_fs_json,_fs_binary,_fs_tick",
    "-sEXPORTED_RUNTIME_METHODS=HEAPU8",
    "--js-library", str(PREFIX / "rt" / "host.js"),
]  # fmt: skip


# Up to this many files (model and shim) the build runs as one translation unit.
# Verilator splits the model into files by size, so the file count grows with the design.
UNITY_MAX_FILES = 9
MAX_LOG_BYTES = 2 * 1024 * 1024  # Verilator output in the job result; the service reads the result with a limit
OOM_EVENTS = Path("/sys/fs/cgroup/memory.events")


def oom_kills() -> int:
    """How many container processes the kernel killed for lack of memory (cgroup v2).

    Verilator and em++ are wrappers: the kernel kills their child, and the wrapper exits with an ordinary error.
    So lack of memory is detected by the counter, not by the exit code.
    """
    try:
        for line in OOM_EVENTS.read_text(encoding="ascii").splitlines():
            key, _, value = line.partition(" ")
            if key == "oom_kill":
                return int(value)
    except (OSError, ValueError):
        pass
    return 0


class StepFailed(Exception):
    def __init__(self, status: str, log: str) -> None:
        super().__init__(status)
        self.status = status
        self.log = log


def run(cmd: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, errors="replace")


def tool(cmd: list[str], cwd: Path | None = None) -> str:
    """A compile or link step: a failure is a tool failure, not a user error."""
    res = run(cmd, cwd)
    if res.returncode != 0 and (res.returncode == -signal.SIGKILL or oom_kills() > 0):
        # The kernel kills a process that exceeds the container memory.
        raise StepFailed("oom", f"{cmd[0]}: процесс убит (нехватка памяти)")
    if res.returncode != 0:
        raise StepFailed("toolchain_failed", f"$ {' '.join(cmd)}\n{res.stdout}{res.stderr}")
    return res.stdout + res.stderr


IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_$]*")
SCOPE_TYPES = {"CELL", "GENBLOCK", "BEGIN"}


def _scopes(node: object) -> list[dict]:
    """Instances and named blocks directly inside a node: the search does not go into them or into other modules."""
    found: list[dict] = []
    stack: list[object] = [node]
    first = True
    while stack:
        item = stack.pop()
        if isinstance(item, list):
            stack.extend(item)
        elif isinstance(item, dict):
            kind = item.get("type")
            if not first and (kind in SCOPE_TYPES or kind == "MODULE"):
                if kind in SCOPE_TYPES:
                    found.append(item)
                continue
            first = False
            stack.extend(v for v in item.values() if isinstance(v, (list, dict)))
    return found


def _has_var(node: object, name: str) -> bool:
    """A variable of the module or of its named blocks (not of its instances)."""
    stack: list[object] = [node]
    while stack:
        item = stack.pop()
        if isinstance(item, list):
            stack.extend(item)
        elif isinstance(item, dict):
            if item is not node and item.get("type") in ("CELL", "MODULE"):
                continue
            if item.get("type") == "VAR" and item.get("name") == name:
                return True
            stack.extend(v for v in item.values() if isinstance(v, (list, dict)))
    return False


def select_pairs(tree: dict, top: str, paths: list[str]) -> list[tuple[str, str]]:
    """Signal paths of the core (top.u1.cnt, top.g[0].r) → pairs (module, variable) for public_flat_rd.

    Verilator marks a variable of a module, not of an instance: all instances of the module get it. The module is the
    source name (origName): a module with other parameters is a copy with another name but the same origName. A path
    that is not in the design (the design changed after the list was made) is skipped.
    """
    modules: dict[str, dict] = {}
    stack: list[object] = [tree]
    while stack:
        item = stack.pop()
        if isinstance(item, list):
            stack.extend(item)
        elif isinstance(item, dict):
            if item.get("type") == "MODULE" and isinstance(item.get("addr"), str):
                modules[item["addr"]] = item
            stack.extend(v for v in item.values() if isinstance(v, (list, dict)))
    top_node = next((m for m in modules.values() if m.get("name") == top), None)
    pairs: list[tuple[str, str]] = []
    if top_node is None:
        return pairs
    for path in paths:
        parts = path.split(".")
        if len(parts) < 2 or parts[0] != top:
            continue
        module, scope = top_node, top_node
        for part in parts[1:-1]:
            child = next((s for s in _scopes(scope) if s.get("name") == part), None)
            if child is None:
                break
            if child.get("type") == "CELL":
                found = modules.get(str(child.get("modp")))
                if found is None:
                    child = None
                    break
                module = scope = found
            else:
                scope = child
        else:
            child = scope
        name = str(module.get("origName") or module.get("name") or "")
        var = parts[-1]
        if child is None or not IDENT_RE.fullmatch(name) or not IDENT_RE.fullmatch(var):
            continue
        if _has_var(scope, var) and (name, var) not in pairs:
            pairs.append((name, var))
    return pairs


# What in the Verilator tree puts the author's text into the C++ model (decision 238): $c as a statement and as an
# expression, the `systemc_* sections, functions of the DPI. In a JSON string a quote is escaped, so a name or a text
# of the design cannot look like a field. The tree is read as text: as Python objects a large one takes gigabytes.
C_NODE_RE = re.compile(rb'"type":"(?:CSTMTUSER|CEXPRUSER|SYSTEMCSECTION)"|"dpi(?:Import|Export)":true')
# A function of the DPI in Vtop__Dpi.h. The file alone says nothing: with readable signals Verilator writes it empty.
DPI_DECLARATION_RE = re.compile(rb'^\s*extern\s+(?!"C")', re.M)
NODE_LOC_RE = re.compile(rb'"loc":"([a-z]+),(\d+):')


def design_tree(req: dict, result: dict) -> Path | None:
    """The design as Verilator reads it (--json-only: a fraction of a second, no C++).

    None if the pass failed: that is a design error, and the main pass reports it.
    """
    started = time.perf_counter()
    folder = WORK / "tree"
    cmd = verilator_cmd(req, folder)
    cmd[cmd.index("--cc")] = "--json-only"
    res = run(cmd, cwd=WORK)
    result["timings"]["treeMs"] = round((time.perf_counter() - started) * 1000, 1)
    tree_file = folder / "Vtop.tree.json"
    return tree_file if res.returncode == 0 and tree_file.exists() else None


def find_c_code(tree_file: Path) -> dict | None:
    """The first place of C code in the tree: {"file", "line"}, null when Verilator names no file; None if none."""
    with tree_file.open("rb") as lines:
        for line in lines:
            found = C_NODE_RE.search(line)
            if found is None:
                continue
            # A node takes one line up to its children, and "loc" stands before the dpi* fields and after "type".
            place: dict = {"file": None, "line": None}
            if loc := NODE_LOC_RE.search(line):
                try:
                    meta = json.loads(tree_file.with_name("Vtop.tree.meta.json").read_text(encoding="utf-8"))
                    name = str(meta["files"][loc.group(1).decode()]["filename"])
                except (OSError, ValueError, KeyError, TypeError):
                    return place
                place = {"file": name.removeprefix("src/"), "line": int(loc.group(2))}
            return place
    return None


def reject_c_code(tree_file: Path | None, objdir: Path, result: dict) -> None:
    """Runs after the main pass: a design Verilator accepted, but whose tree is missing, is not built."""
    if tree_file is None:
        raise StepFailed("toolchain_failed", "дерево схемы не получено: проверить её на код C нельзя")
    place = find_c_code(tree_file)
    if place is None and any(DPI_DECLARATION_RE.search(h.read_bytes()) for h in objdir.glob("*__Dpi*.h")):
        place = {"file": None, "line": None}  # the second sign of the DPI, in the C++ itself
    if place is not None:
        result["cCode"] = place
        raise StepFailed("c_code", "")


def selection_file(req: dict, result: dict, tree_file: Path | None) -> Path | None:
    """Mode "selected": a .vlt file that makes only the listed signals readable; None if there is nothing to mark.

    The module of each instance comes from the design tree.
    """
    paths = req.get("signals") or []
    if req.get("visibility") != "selected" or not paths:
        return None
    started = time.perf_counter()
    pairs: list[tuple[str, str]] = []
    if tree_file is not None:
        try:
            pairs = select_pairs(json.loads(tree_file.read_text(encoding="utf-8")), req["top"], paths)
        except (ValueError, OSError):
            pairs = []
    result["timings"]["selectMs"] = round((time.perf_counter() - started) * 1000, 1)
    if not pairs:
        return None
    vlt = WORK / "select.vlt"
    lines = ["`verilator_config"] + [f'public_flat_rd -module "{m}" -var "{v}"' for m, v in pairs]
    vlt.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return vlt


def verilator_cmd(req: dict, objdir: Path, config: Path | None = None) -> list[str]:
    """Flags of spec section 7.4. File paths start with src/, so they do not read as flags."""
    cmd = [
        "verilator", "--cc", "--prefix", "Vtop", "--top-module", req["top"], "-Mdir", str(objdir),
        "--x-assign", "0", "--x-initial", "0", "--no-timing",
        "-Wall", "-Wno-fatal", "--error-limit", "30",
        "-O3", "--compiler", "clang",
    ]  # fmt: skip
    if standard := req.get("vStandard"):
        # The service takes the extension in any case (top.V is a design file too).
        cmd += [f"+{standard}ext+v", f"+{standard}ext+V"]
    if req.get("visibility", "ports") == "all":
        cmd.append("--public-flat-rw")
    for name, value in req.get("parameters", {}).items():
        text = json.dumps(value, ensure_ascii=False) if isinstance(value, str) else str(value)
        cmd.append(f"-G{name}={text}")
    for name, value in req.get("defines", {}).items():
        cmd.append(f"-D{name}" if value is True else f"-D{name}={value}")
    for folder in req.get("includeDirs", ["."]):
        cmd.append("-Isrc" if folder in (".", "") else f"-Isrc/{folder}")
    if config is not None:
        cmd.append(str(config))  # the .vlt file of mode "selected" goes before the sources
    return cmd + [f"src/{path}" for path in req["files"]]


def verilate(req: dict, objdir: Path, result: dict, select: bool = False) -> list[shimgen.Port]:
    tree_file = design_tree(req, result)
    config = selection_file(req, result, tree_file) if select else None
    started = time.perf_counter()
    res = run(verilator_cmd(req, objdir, config), cwd=WORK)
    result["timings"]["verilatorMs"] = round((time.perf_counter() - started) * 1000, 1)
    result["verilatorLog"] = (res.stdout + res.stderr)[:MAX_LOG_BYTES]
    if res.returncode != 0 and (res.returncode == -signal.SIGKILL or oom_kills() > 0):
        result["verilatorLog"] = ""
        raise StepFailed("oom", "verilator: процесс убит (нехватка памяти)")
    header = objdir / "Vtop.h"
    if res.returncode != 0 or not header.exists():
        raise StepFailed("verilator_failed", "")
    reject_c_code(tree_file, objdir, result)
    try:
        ports = shimgen.parse_ports(header.read_text(encoding="utf-8"))
    except ValueError as e:
        raise StepFailed("toolchain_failed", f"Vtop.h: {e}") from e
    if not ports:
        raise StepFailed("toolchain_failed", "Vtop.h: у верхнего модуля нет портов")
    result["ports"] = [asdict(p) for p in ports]
    return ports


def op_check(req: dict, result: dict) -> None:
    verilate(req, WORK / "obj", result)


def op_build(req: dict, result: dict) -> None:
    objdir = WORK / "obj"
    ports = verilate(req, objdir, result, select=True)

    started = time.perf_counter()
    shim = WORK / "shim.cpp"
    try:
        shim.write_text(shimgen.render_shim(ports, req["top"]), encoding="utf-8")
    except ValueError as e:
        raise StepFailed("toolchain_failed", str(e)) from e
    classes = (objdir / "Vtop_classes.mk").read_text(encoding="utf-8")
    needed = set(re.findall(r"^\s+(verilated\w*)\s*\\?$", classes, re.M))
    if missing := sorted(needed - RT_VERILATOR):
        raise StepFailed("toolchain_failed", f"модель требует служебные файлы Verilator вне библиотеки: {missing}")
    result["timings"]["shimMs"] = round((time.perf_counter() - started) * 1000, 1)

    started = time.perf_counter()
    odir = WORK / "o"
    odir.mkdir(exist_ok=True)
    flags = [*(["-include-pch", str(PCH)] if PCH.exists() else []), *CXXFLAGS, f"-I{objdir}"]

    def compile_one(src: Path) -> Path:
        target = odir / (src.stem + ".o")
        tool(["em++", *flags, "-c", str(src), "-o", str(target)])
        return target

    units = [*sorted(objdir.glob("*.cpp")), shim]
    result["modelFiles"] = len(units) - 1
    if len(units) <= UNITY_MAX_FILES:
        # A small model: one translation unit. The headers are parsed once, and this is faster
        # than two processes (decisions 6 and 44). A large model cannot be built this way: parallelism
        # is lost and the compiler memory grows.
        unity = WORK / "unity.cpp"
        unity.write_text("".join(f'#include "{src}"\n' for src in units), encoding="utf-8")
        objects = [compile_one(unity)]
    else:
        with concurrent.futures.ThreadPoolExecutor(max_workers=int(req.get("jobs", 2))) as pool:
            objects = list(pool.map(compile_one, units))
    result["timings"]["compileMs"] = round((time.perf_counter() - started) * 1000, 1)

    started = time.perf_counter()
    out = WORK / "out"
    out.mkdir(exist_ok=True)
    link = ["em++", *map(str, objects), str(PREFIX / "rt" / "libfpgasim_rt.a"), "-o", str(out / "sim.mjs"), *LINK_FLAGS]
    data = req.get("dataFiles", [])
    if data:
        # Memory data files are embedded so that $readmemh works (spec section 7.5).
        link.append("-sFILESYSTEM=1")
        for path in data:
            # The "@" sign in the parameter separates the path inside the core; in the paths themselves it is doubled.
            link += ["--embed-file", f"src/{path.replace('@', '@@')}@{path.replace('@', '@@')}"]
    else:
        link.append("-sFILESYSTEM=0")
    tool(link, cwd=WORK)
    result["timings"]["linkMs"] = round((time.perf_counter() - started) * 1000, 1)

    size = (out / "sim.wasm").stat().st_size
    result["wasmBytes"] = size
    if size > int(req.get("maxWasmBytes", 16 * 1024 * 1024)):
        raise StepFailed("too_large", f"sim.wasm: {size} байт")


# The waveform file name in the testbench text: $dumpfile("name").
DUMPFILE_RE = re.compile(r'\$dumpfile\s*\(\s*"([^"\n]+)"')
DEFAULT_DUMP = "dump.vcd"  # the Icarus name when $dumpvars has no $dumpfile
READ_CHUNK = 64 * 1024


# Service files for iverilog: the keywords of a standard and the return to the -g2012 keywords.
KEYWORDS_BEGIN = WORK / "keywords" / "begin.v"
KEYWORDS_END = WORK / "keywords" / "end.v"


def write_keyword_files(standard: str) -> None:
    KEYWORDS_BEGIN.parent.mkdir(exist_ok=True)
    KEYWORDS_BEGIN.write_text(f'`begin_keywords "{standard}"\n', encoding="utf-8")
    KEYWORDS_END.write_text("`end_keywords\n", encoding="utf-8")


def iverilog_sources(req: dict) -> list[str]:
    """The project files in the order of the request. Icarus has no language per file, so with the field vStandard
    a service file with `begin_keywords stands before each group of .v files and one with `end_keywords before
    each .sv file after them: .v is read with the keywords of that standard (inside, cross, before are names),
    .sv with those of -g2012. An include file follows the file that includes it. The service files contain no
    code, so the messages keep the paths and lines of the project files."""
    out: list[str] = []
    standard = req.get("vStandard")
    in_standard = False
    for path in req["files"]:
        is_v = path.lower().endswith(".v")
        if standard and is_v != in_standard:
            out.append(str(KEYWORDS_BEGIN if is_v else KEYWORDS_END))
            in_standard = is_v
        out.append(f"./{path}")
    return out


def iverilog_cmd(req: dict, target: Path) -> list[str]:
    """Spec section 8.3: iverilog -g2005 or -g2012, -s <module>. Paths start with ./ so they do not read as flags.

    Without .sv files the whole compilation is Verilog-2005 (decision 207): in -g2012 an initial value in a declaration
    does not wake always @(*) at time 0, and the course testbenches, written for -g2005, fail. A .sv file needs -g2012.
    """
    generation = "-g2012"
    if req.get("vStandard") == "1364-2005" and not any(p.lower().endswith(".sv") for p in req["files"]):
        generation = "-g2005"
    cmd = ["iverilog", generation, "-o", str(target)]
    for root in req["roots"]:
        cmd += ["-s", root]
    for name, value in req.get("defines", {}).items():
        cmd.append(f"-D{name}" if value is True else f"-D{name}={value}")
    for folder in req.get("includeDirs", ["."]):
        cmd.append("-I." if folder in (".", "") else f"-I./{folder}")
    return cmd + iverilog_sources(req)


def limit_file_size(max_bytes: int):  # noqa: ANN201
    """The file size limit for vvp. The SIGXFSZ signal is ignored: a write past the limit
    ends with an error, while the testbench keeps running and prints its result."""

    def apply() -> None:
        signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
        resource.setrlimit(resource.RLIMIT_FSIZE, (max_bytes, max_bytes))

    return apply


def remove_path(path: Path) -> None:
    """Removes a file, a link or a folder: the testbench could have created anything in /work."""
    try:
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
        else:
            path.unlink(missing_ok=True)
    except OSError:
        pass


def find_dump(req: dict, run_dir: Path) -> Path | None:
    """The waveform file by $dumpfile in the testbench text (it is last in the file list)."""
    names: list[str] = []
    for path in reversed(req["files"]):
        try:
            names += DUMPFILE_RE.findall((run_dir / path).read_text(encoding="utf-8", errors="replace"))
        except OSError:
            continue
    root = run_dir.resolve()
    for name in [*names, DEFAULT_DUMP]:
        candidate = run_dir / name
        try:
            inside = candidate.resolve().is_relative_to(root)
            if inside and candidate.is_file() and not candidate.is_symlink():
                return candidate
        except (OSError, ValueError):  # a name that is too long, a null byte
            continue
    return None


def op_testbench(req: dict, result: dict) -> None:
    started = time.monotonic()
    deadline = started + float(req.get("tbSeconds", 90))
    # The project files belong to the service; the testbench writes next to them ($dumpfile, $fopen),
    # so it works in its own copy.
    run_dir = WORK / "run"
    shutil.copytree(WORK / "src", run_dir)
    program = WORK / "tb.vvp"
    if standard := req.get("vStandard"):
        write_keyword_files(standard)

    try:
        res = subprocess.run(
            iverilog_cmd(req, program), cwd=run_dir, capture_output=True, text=True, errors="replace",
            timeout=max(0.1, deadline - time.monotonic()),
        )  # fmt: skip
    except subprocess.TimeoutExpired:
        raise StepFailed("timeout", "") from None
    result["timings"]["compileMs"] = round((time.monotonic() - started) * 1000, 1)
    result["compilerLog"] = (res.stdout + res.stderr)[:MAX_LOG_BYTES]
    if res.returncode != 0 and (res.returncode == -signal.SIGKILL or oom_kills() > 0):
        raise StepFailed("oom", "iverilog: процесс убит (нехватка памяти)")
    if res.returncode != 0 or not program.exists():
        raise StepFailed("compile_failed", "")

    max_output = int(req.get("maxOutputBytes", 256 * 1024))
    max_vcd = int(req.get("maxVcdBytes", 20 * 1024 * 1024))
    run_started = time.monotonic()
    # Output goes through a pseudo-terminal: vvp writes to it line by line, so the output of a testbench stopped
    # by time is not lost in its buffer. Line feed translation is switched off.
    master, slave = pty.openpty()
    attrs = termios.tcgetattr(slave)
    attrs[1] &= ~termios.OPOST
    termios.tcsetattr(slave, termios.TCSANOW, attrs)
    proc = subprocess.Popen(
        ["vvp", "-n", str(program)], cwd=run_dir, stdin=subprocess.DEVNULL, stdout=slave, stderr=slave,
        preexec_fn=limit_file_size(max_vcd + 1),
    )  # fmt: skip
    os.close(slave)
    output = bytearray()
    truncated = False

    def drain() -> None:
        # Output past the limit is read and discarded: otherwise the testbench would stop on write.
        nonlocal truncated
        while True:
            try:
                chunk = os.read(master, READ_CHUNK)
            except OSError:  # the testbench ended, the terminal is closed
                return
            if not chunk:
                return
            room = max_output - len(output)
            output.extend(chunk[:room])
            truncated = truncated or len(chunk) > room

    reader = threading.Thread(target=drain, daemon=True)
    reader.start()
    timed_out = False
    try:
        proc.wait(timeout=max(0.1, deadline - time.monotonic()))
    except subprocess.TimeoutExpired:
        timed_out = True
        proc.kill()
        proc.wait()
    reader.join(timeout=5)
    os.close(master)
    result["timings"]["runMs"] = round((time.monotonic() - run_started) * 1000, 1)
    result["stdout"] = bytes(output).decode("utf-8", errors="replace")
    result["truncated"] = truncated
    result["exitCode"] = proc.returncode if proc.returncode is not None and proc.returncode >= 0 else None
    result["vcd"] = False
    if timed_out:
        raise StepFailed("timeout", "")
    if proc.returncode == -signal.SIGKILL and oom_kills() > 0:
        raise StepFailed("oom", "vvp: процесс убит (нехватка памяти)")

    dump = find_dump(req, run_dir)
    if dump is not None:
        size = dump.stat().st_size
        result["vcdBytes"] = size
        if size > max_vcd:
            result["vcdTooLarge"] = True
        else:
            out = WORK / "out"
            remove_path(out)  # the testbench could have created its own file at this place
            out.mkdir()
            dump.replace(out / "dump.vcd")
            result["vcd"] = True


def can_write(path: str) -> bool:
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write("x")
        os.unlink(path)
        return True
    except OSError:
        return False


def op_probe(req: dict, result: dict) -> None:
    """What the job can do. The server test compares this with spec section 8.1."""
    try:
        socket.create_connection(("1.1.1.1", 53), timeout=3).close()
        network = True
    except OSError:
        network = False
    # IPv4 routing table: the first line is a header. Without a network there are no routes at all.
    # (A list of interfaces does not fit: in an empty namespace the kernel shows tunnel stubs.)
    routes = Path("/proc/net/route").read_text(encoding="ascii").splitlines()[1:]
    result["probe"] = {
        "uid": os.getuid(),
        "gid": os.getgid(),
        "network": network,
        "routes": len(routes),
        "writable": {
            path: can_write(f"{path}/fpgasim-probe")
            for path in ("/work", "/tmp", "/", "/etc", "/home", "/var/tmp", "/opt/fpgasim", "/opt/fpgasim/rt", "/usr")
        },
    }


def op_pch(target: str) -> int:
    """A precompiled header (decision 6). The flags are the same as for the model."""
    header = PREFIX / "include" / "fpgasim" / "engine_verilator.h"
    res = run(["em++", *CXXFLAGS, "-x", "c++-header", str(header), "-o", target])
    sys.stderr.write(res.stdout + res.stderr)
    return res.returncode


def main() -> int:
    if len(sys.argv) == 3 and sys.argv[1] == "pch":
        return op_pch(sys.argv[2])
    ops = {"build": op_build, "check": op_check, "probe": op_probe, "testbench": op_testbench}
    if len(sys.argv) != 2 or sys.argv[1] not in ops:
        print(__doc__, file=sys.stderr)
        return 2
    os.environ.setdefault("HOME", "/tmp")
    req = json.loads((WORK / "request.json").read_text(encoding="utf-8"))
    if limit := int(req.get("maxSeconds", 0)):
        # The job is the first process of the container: when it ends, the whole container stops.
        # A handler is required: a signal without a handler is not delivered to the first process.
        signal.signal(signal.SIGALRM, lambda *_: os._exit(124))
        signal.alarm(limit)
    result: dict = {"status": "ok", "timings": {}}
    started = time.perf_counter()
    try:
        ops[sys.argv[1]](req, result)
    except StepFailed as e:
        result["status"] = e.status
        # Spec section 7.6: on a tool failure the last 40 lines of output are returned.
        result["log"] = "\n".join(e.log.splitlines()[-40:])
    except Exception as e:  # noqa: BLE001
        # Only the job writes the result. The /work folder is open to the testbench too:
        # without this catch a job failure
        # would leave in it a result.json that the testbench wrote itself.
        result["status"] = "toolchain_failed"
        result["log"] = f"сбой задания: {type(e).__name__}: {e}"
    result["timings"]["totalMs"] = round((time.perf_counter() - started) * 1000, 1)
    tmp = WORK / "result.json.tmp"
    remove_path(tmp)
    tmp.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    tmp.replace(WORK / "result.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
