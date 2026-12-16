"""Tests of the server parts that need no Docker: parsing, keys, cache, the shim template."""

from __future__ import annotations

import asyncio
import hashlib
import itertools
import json
import os
import random
import re
import sys
import time
import tracemalloc
from pathlib import Path

import pytest
from fpgasim_server import admin
from fpgasim_server.api import guest_owner, structure_bytes
from fpgasim_server.cache import BuildCache, copy_untrusted, read_untrusted
from fpgasim_server.config import Limits, Settings, load_settings
from fpgasim_server.cst import parse_cst
from fpgasim_server.diagnostics import load_gowin_primitives, parse_verilator
from fpgasim_server.jobs import Busy, FairSlots, TooMany
from fpgasim_server.keys import KeyStore, read_keys
from fpgasim_server.resolve import (
    MAX_PORT_BITS,
    _canonical,
    bind,
    find_modules,
    order_ports,
    resolve,
    resolve_testbench,
    strip_code,
)

REPO = Path(__file__).resolve().parents[2]
DATA = Path(__file__).resolve().parent / "data"
sys.path.insert(0, str(REPO / "server" / "job"))


def run_resolve(files: dict[str, str], config: dict | None = None, visibility: str | None = None, **kw: str):  # noqa: ANN201
    return resolve(files, config, visibility, share_dir=REPO, toolchain=kw.get("toolchain", "t"), runtime="0.1.0")


TOP = "module top (input wire clk, input wire btn, output wire [1:0] led);\n  assign led = {btn, clk};\nendmodule\n"
PORTS = [
    {"name": "led", "cname": "led", "dir": "Out", "width": 2, "msb": 1, "lsb": 0, "ctype": "CData"},
    {"name": "btn", "cname": "btn", "dir": "In", "width": 1, "msb": 0, "lsb": 0, "ctype": "CData"},
    {"name": "clk", "cname": "clk", "dir": "In", "width": 1, "msb": 0, "lsb": 0, "ctype": "CData"},
]


# --- Shim template ------------------------------------------------------------------


def test_shim_template_matches_reference() -> None:
    """The template server/templates/shim.cpp.j2 gives the reference output stored in tests/data/shim_sample.cpp.txt."""
    import shimgen

    ports = shimgen.parse_ports((DATA / "Vtop_sample.h.txt").read_text(encoding="utf-8"))
    assert [p.name for p in ports][:3] == ["clk", "in8", "io1"]
    assert next(p for p in ports if p.cname == "bus__02Da").name == "bus-a"
    text = shimgen.render_shim(ports, "top")
    assert text == (DATA / "shim_sample.cpp.txt").read_text(encoding="utf-8")
    assert 'kTop = "top"' in text and "Shim() { init(); }" in text


def test_shim_rejects_bad_top() -> None:
    import shimgen

    with pytest.raises(ValueError):
        shimgen.render_shim([], 'top"; int x = 1; //')


# --- Modules and the top module ----------------------------------------------------


def test_find_modules_ports_and_comments() -> None:
    text = strip_code(
        "// module fake(input a);\n"
        'module a #(parameter N = 1) (input wire x); initial $display("module str(x)"); endmodule\n'
        "/* module hidden (input q); */\n"
        "module b; endmodule\nmodule c (); endmodule\nmodule tb_d (input x); endmodule\n"
    )
    mods = {m.name: m for m in find_modules(text, "f.v")}
    assert list(mods) == ["a", "b", "c", "tb_d"]
    assert mods["a"].has_ports and not mods["b"].has_ports and not mods["c"].has_ports
    assert [m.is_testbench for m in mods.values()] == [False, True, True, True]


def test_top_is_unused_module() -> None:
    files = {
        "top.v": "module top (input a, output b);\n  inner u (.a(a), .b(b));\nendmodule : top\n",
        "inner.v": "module inner (input a, output b); assign b = a; endmodule\n",
        "tb_top.v": "module tb_top; top dut (); endmodule\n",
        "notes.txt": "module ghost (input a);",
    }
    res = run_resolve(files)
    assert not res.failed
    assert res.resolved["top"] == "top"
    assert res.resolved["files"] == ["inner.v", "top.v"]
    assert res.resolved["testbenches"] == ["tb_top.v"]
    assert "tb_top.v" not in res.sources and "notes.txt" not in res.sources


def test_explicit_top_and_missing_top() -> None:
    files = {"a.v": "module a (input x); endmodule\n", "b.v": "module b (input x); endmodule\n"}
    assert [d["code"] for d in run_resolve(files).diagnostics] == ["TOP_AMBIGUOUS"]
    assert run_resolve(files).diagnostics[0]["args"]["candidates"] == ["a", "b"]
    assert run_resolve(files, {"format": 1, "design": {"top": "b"}}).resolved["top"] == "b"
    missing = run_resolve(files, {"format": 1, "design": {"top": "zzz"}})
    assert [d["code"] for d in missing.diagnostics] == ["TOP_NOT_FOUND"]
    assert [d["code"] for d in run_resolve({"readme.md": "x"}).diagnostics] == ["TOP_NOT_FOUND"]


# --- Cache key -----------------------------------------------------------------------


def test_build_id_ignores_binding_and_testbenches() -> None:
    base = run_resolve({"top.v": TOP, "top.cst": 'IO_LOC "clk" 4;\n'})
    assert base.build_id and len(base.build_id) == 64
    other_cst = run_resolve({"top.v": TOP, "top.cst": 'IO_LOC "clk" 4;\nIO_LOC "btn" 88;\n'})
    with_tb = run_resolve({"top.v": TOP, "top.cst": 'IO_LOC "clk" 4;\n', "tb_top.v": "module tb_top; endmodule\n"})
    with_pins = run_resolve({"top.v": TOP}, {"format": 1, "pins": {"clk": {"pin": 4}}, "watch": []})
    assert base.build_id == other_cst.build_id == with_tb.build_id == with_pins.build_id


def test_build_id_depends_on_design() -> None:
    base = run_resolve({"top.v": TOP})
    changed = [
        run_resolve({"top.v": TOP + "// правка\n"}),
        run_resolve({"top.v": TOP}, visibility="all"),
        run_resolve({"top.v": TOP}, {"format": 1, "design": {"parameters": {"N": 2}}}),
        run_resolve({"top.v": TOP}, {"format": 1, "design": {"defines": {"FAST": True}}}),
        run_resolve({"top.v": TOP, "inc.vh": "`define X 1\n"}),
        run_resolve({"top.v": TOP, "rom.hex": "00\n"}),
        run_resolve({"top.v": TOP}, toolchain="other"),
    ]
    ids = {r.build_id for r in changed}
    assert None not in ids and base.build_id not in ids and len(ids) == len(changed)


def test_build_id_depends_on_v_standard() -> None:
    """The standard of .v files goes to the job and into the key: a build made with another reading mode
    is not served from the cache."""
    import job

    res = run_resolve({"top.v": TOP})
    assert res.job is not None and res.job["vStandard"] == "1364-2005"
    cmd = job.verilator_cmd(res.job, Path("obj"))
    assert "+1364-2005ext+v" in cmd and "+1364-2005ext+V" in cmd
    # Without the field the job reads .v as before: an older service with a newer image builds the same way.
    assert not any(a.startswith("+") for a in job.verilator_cmd({**res.job, "vStandard": None}, Path("obj")))
    sources = [["top.v", hashlib.sha256(TOP.encode()).hexdigest()]]
    key = {"toolchain": "t", "runtime": "0.1.0", **res.job, "sources": sources}
    old_key = {k: v for k, v in key.items() if k != "vStandard"}
    assert res.build_id == hashlib.sha256(_canonical(key)).hexdigest()
    assert res.build_id != hashlib.sha256(_canonical(old_key)).hexdigest()


def test_selected_signals_go_to_the_job_and_the_key() -> None:
    """Mode "selected" (decision 203): the sorted list goes to the job and into the key; other modes have no field,
    so their keys did not change."""
    selected = {"format": 1, "design": {"visibility": "selected", "signals": ["top.b", "top.a"]}}
    res = run_resolve({"top.v": TOP}, selected)
    assert res.job is not None and res.job["visibility"] == "selected" and res.job["signals"] == ["top.a", "top.b"]
    reordered = run_resolve(
        {"top.v": TOP}, {**selected, "design": {**selected["design"], "signals": ["top.a", "top.b"]}}
    )
    other = run_resolve({"top.v": TOP}, {**selected, "design": {**selected["design"], "signals": ["top.a"]}})
    assert reordered.build_id == res.build_id != other.build_id
    # The list without mode "selected" does not go to the job and does not change the key.
    ports = run_resolve({"top.v": TOP}, {"format": 1, "design": {"signals": ["top.a"]}})
    assert (
        ports.job is not None and "signals" not in ports.job and ports.build_id == run_resolve({"top.v": TOP}).build_id
    )


def test_selected_signal_path_is_checked_by_the_schema() -> None:
    """A path goes into a Verilator file: quotes, spaces and wildcards are refused by the schema."""
    for bad in ['top.a"b', "top.*", "top", "top.a b", "top.u1.cnt\n"]:
        res = run_resolve({"top.v": TOP}, {"format": 1, "design": {"visibility": "selected", "signals": [bad]}})
        assert [d["code"] for d in res.diagnostics] == ["CONFIG_INVALID"], bad


def test_select_pairs_maps_instances_to_modules() -> None:
    """Paths of the core → (module, variable): instances with other parameters keep the source module name, generate
    blocks stay in their module, a missing path is skipped. The tree is server/tests/data/select/tree.json."""
    import job

    tree = json.loads((REPO / "server" / "tests" / "data" / "select" / "tree.json").read_text(encoding="utf-8"))
    paths = ["top.g[0].r", "top.g[1].u.nxt", "top.u2.cnt", "top.u1.cnt", "top.u1.missing", "top.nope.x", "top.a",
             "other.x"]  # fmt: skip
    assert job.select_pairs(tree, "top", paths) == [("top", "r"), ("counter", "nxt"), ("counter", "cnt"), ("top", "a")]
    assert job.select_pairs(tree, "absent", paths) == []
    req = {"top": "top", "visibility": "selected", "files": ["top.v"]}
    assert str(Path("x.vlt")) in job.verilator_cmd(req, Path("obj"), Path("x.vlt"))
    assert job.verilator_cmd(req, Path("obj"))[-1] == "src/top.v"


def test_iverilog_reads_v_files_in_their_standard() -> None:
    """Icarus has no language per file: service files switch the keywords before each group of .v and .sv files."""
    import job

    begin, end = str(job.KEYWORDS_BEGIN), str(job.KEYWORDS_END)
    req = {"files": ["a.sv", "b.v", "C.V", "d.sv", "tb_top.v"], "roots": ["tb_top"], "vStandard": "1364-2005"}
    assert job.iverilog_sources(req) == ["./a.sv", begin, "./b.v", "./C.V", end, "./d.sv", begin, "./tb_top.v"]
    # Without the field the files go as before.
    assert job.iverilog_sources({**req, "vStandard": None}) == [f"./{p}" for p in req["files"]]
    tb = resolve_testbench({"top.v": TOP, "tb_top.v": "module tb_top; top t(); endmodule\n"}, None, "tb_top.v",
                           share_dir=REPO)  # fmt: skip
    assert tb.job is not None and tb.job["vStandard"] == "1364-2005"


# --- Binding -------------------------------------------------------------------------


def test_cst_parse() -> None:
    text = (
        "// комментарий\n"
        'IO_LOC "clk" 4;  # такт\n'
        'io_port "clk" IO_TYPE=LVCMOS33 pull_mode=up DRIVE=8;\n'
        "IO_LOC btn 88;\n"
        'IO_LOC "d" 33,34;\n'
        'IO_PORT "d" PULL_MODE=KEEPER;\n'
        "CLOCK_LOC clk BUFG;\n"
        'IO_LOC "broken";\n'
        'IO_LOC "clk" 5;\n'
        'IO_LOC "tail" 7\n'
    )
    entries, diagnostics = parse_cst(text, "top.cst")
    by_name = {e.name: e for e in entries}
    assert (by_name["clk"].pin, by_name["clk"].pull, by_name["clk"].line) == ("4", "up", 2)
    assert by_name["clk"].attrs == {"IO_TYPE": "LVCMOS33", "DRIVE": "8"}
    assert (by_name["btn"].pin, by_name["btn"].pull) == ("88", "none")
    assert (by_name["d"].pin, by_name["d"].pull) == ("33", "none")
    assert [(d["code"], d["severity"], d["line"]) for d in diagnostics] == [
        ("CST_DIFF_PAIR", "warning", 5),
        ("CST_KEEPER", "warning", 6),
        ("CST_UNKNOWN", "warning", 7),
        ("CST_SYNTAX", "error", 8),
        ("CST_PORT_TWICE", "error", 9),
        ("CST_SYNTAX", "error", 10),
    ]


def test_bind_ports_clock_and_unbound() -> None:
    cst = 'IO_LOC "clk" 4;\nIO_LOC "led[1]" 16;\nIO_LOC "btn" 88;\nIO_PORT "btn" PULL_MODE=DOWN;\n'
    res = run_resolve({"top.v": TOP, "top.cst": cst})
    diagnostics = bind(res, PORTS)
    assert [p["name"] for p in res.resolved["ports"]] == ["clk", "btn", "led"]  # source text order
    assert res.resolved["ports"][2] == {"name": "led", "dir": "out", "width": 2, "msb": 1, "lsb": 0}
    assert res.resolved["clock"] == {"port": "clk", "pin": 4, "hz": 27000000}
    assert res.resolved["pins"] == [
        {"port": "clk", "bit": 0, "pin": 4, "pull": "none"},
        {"port": "btn", "bit": 0, "pin": 88, "pull": "down"},
        {"port": "led", "bit": 1, "pin": 16, "pull": "none"},
    ]
    assert res.resolved["unbound"] == [{"port": "led", "bit": 0}]
    assert [(d["code"], d["args"]["port"], d["args"]["bits"]) for d in diagnostics] == [("PORT_UNBOUND", "led", [0])]


def test_bind_refuses_ports_wider_than_the_limit() -> None:
    """The port list comes from the job; one record per port bit is built only for a design within the limit."""
    wide = {"cname": "w", "dir": "Out", "msb": 0, "lsb": 0, "ctype": "VlWide"}

    def port(name: object, width: int) -> dict[str, object]:
        return {**wide, "name": name, "width": width, "msb": width - 1}

    cases = [
        [port("w", 2**40)],
        [port(f"w{i}", 4096) for i in range(1000)],
        [port("a", MAX_PORT_BITS), port("b", 1)],
    ]
    for ports in cases:
        res = run_resolve({"top.v": TOP, "top.cst": 'IO_LOC "clk" 4;\n'})
        started = time.monotonic()
        diagnostics = bind(res, ports)
        assert time.monotonic() - started < 2
        assert [(d["code"], d["severity"]) for d in diagnostics] == [("TOP_PORTS_TOO_WIDE", "error")]
        assert diagnostics[0]["args"] == {"top": "top", "limit": MAX_PORT_BITS}
        assert not {"ports", "pins", "unbound", "clock"} & set(res.resolved)
    # A port name is repeated for each bit: a long name or a name that is not a string is refused as well.
    for name in ("n" * 256, "n" * 500_000):
        res = run_resolve({"top.v": TOP})
        diagnostics = bind(res, [port(name, 4096)])
        assert [(d["code"], d["args"]["limit"]) for d in diagnostics] == [("PORT_NAME_TOO_LONG", 255)]
        assert "unbound" not in res.resolved
    # A port record of the wrong shape is a failure of the job, not a property of the design.
    for broken in (
        {**wide, "name": "w", "width": -1},
        {**wide, "name": "w", "width": "8"},
        {**wide, "name": "w", "width": True, "msb": True},
        {**wide, "name": "w", "width": 8},  # the bounds give a width of 1
        {"name": "w", "width": 1},
        {**wide, "name": None, "width": 1},
        {**wide, "name": 5, "width": 1},
        {**wide, "name": "w", "width": 1, "dir": "out"},
        {**wide, "name": "w", "width": 1, "dir": "x" * 500_000},
        "w",
    ):
        res = run_resolve({"top.v": TOP})
        assert [d["code"] for d in bind(res, [broken])] == ["TOOLCHAIN_FAILED"]  # type: ignore[list-item]
        assert "unbound" not in res.resolved
    res = run_resolve({"top.v": TOP})
    diagnostics = bind(res, [port("w", MAX_PORT_BITS)])
    assert [d["code"] for d in diagnostics] == ["PORT_UNBOUND"] and len(res.resolved["unbound"]) == MAX_PORT_BITS


def test_bind_errors() -> None:
    cst = 'IO_LOC "led" 15;\nIO_LOC "led[2]" 16;\nIO_LOC "nosuch" 17;\nIO_LOC "btn[0]" 88;\n'
    res = run_resolve({"top.v": TOP, "top.cst": cst})
    diagnostics = [d for d in bind(res, PORTS) if d["severity"] == "error"]
    assert [(d["code"], d["line"]) for d in diagnostics] == [("CST_NO_PORT", 1), ("CST_NO_PORT", 2), ("CST_NO_PORT", 3)]
    assert {"port": "btn", "bit": 0, "pin": 88, "pull": "none"} in res.resolved["pins"]


def test_bind_descending_range_uses_offset_from_lsb() -> None:
    ports = [{"name": "d", "cname": "d", "dir": "Out", "width": 4, "msb": 4, "lsb": 7, "ctype": "CData"}]
    res = run_resolve(
        {"top.v": "module top (output wire [4:7] d); endmodule\n", "top.cst": 'IO_LOC "d[7]" 15;\nIO_LOC "d[4]" 16;\n'}
    )
    bind(res, ports)
    assert [(p["bit"], p["pin"]) for p in res.resolved["pins"]] == [(0, 15), (3, 16)]


def test_clock_extra_on_board_with_two_clocks(tmp_path: Path) -> None:
    """Tang Nano 20K has one clock pin, so the second clock is checked on an invented board."""
    board = json.loads((REPO / "boards" / "tang-nano-20k.json").read_text(encoding="utf-8"))
    board["id"] = "two-clocks"
    board["clocks"].append({"id": "osc2", "pin": 10, "hz": 12000000, "label": {"ru": "12 МГц", "en": "12 MHz"}})
    (tmp_path / "boards").mkdir()
    (tmp_path / "boards" / "two-clocks.json").write_text(json.dumps(board), encoding="utf-8")
    os.symlink(REPO / "spec", tmp_path / "spec")
    res = resolve(
        {"top.v": TOP, "top.cst": 'IO_LOC "clk" 4;\nIO_LOC "btn" 10;\n'},
        {"format": 1, "board": "two-clocks"}, None, share_dir=tmp_path, toolchain="t", runtime="r",
    )  # fmt: skip
    diagnostics = bind(res, PORTS)
    assert res.resolved["clock"]["port"] == "clk"
    assert [(d["code"], d["args"]["port"]) for d in diagnostics if d["code"] == "CLOCK_EXTRA"] == [
        ("CLOCK_EXTRA", "btn")
    ]


def test_board_from_config_tang_nano_9k() -> None:
    """A board from the board field: on 9K the clock is on pin 52, and pin 4 is a button; the board has no pin 88."""
    cst = 'IO_LOC "clk" 52;\nIO_LOC "btn" 4;\nIO_PORT "btn" IO_TYPE=LVCMOS18 PULL_MODE=UP;\nIO_LOC "led[0]" 10;\n'
    res = run_resolve({"top.v": TOP, "top.cst": cst}, {"format": 1, "board": "tang-nano-9k"})
    diagnostics = bind(res, PORTS)
    assert res.resolved["board"] == "tang-nano-9k"
    assert res.resolved["clock"]["port"] == "clk"
    assert {(p["port"], p["pin"], p["pull"]) for p in res.resolved["pins"]} == {
        ("clk", 52, "none"),
        ("btn", 4, "up"),
        ("led", 10, "none"),
    }
    assert [d["code"] for d in diagnostics if d["severity"] == "error"] == []
    assert "CST_IO_TYPE" not in [d["code"] for d in res.diagnostics]

    # Bank 1.8 V: LVCMOS33 on a button gives a notice; for the clock (pin 52) the board standard is LVCMOS33.
    cst = (
        'IO_LOC "clk" 52;\nIO_PORT "clk" IO_TYPE=LVCMOS18;\n'
        'IO_LOC "btn" 4;\nIO_PORT "btn" IO_TYPE=LVCMOS33;\nIO_PORT "led[1]" IO_TYPE=LVCMOS33;\n'
    )
    res = run_resolve({"top.v": TOP, "top.cst": cst}, {"format": 1, "board": "tang-nano-9k"})
    assert [(d["args"]["port"], d["args"]["given"], d["args"]["expected"], d["line"])
            for d in res.diagnostics if d["code"] == "CST_IO_TYPE"] == [
        ("clk", "LVCMOS18", "LVCMOS33", 2),
        ("btn", "LVCMOS33", "LVCMOS18", 4),
    ]  # fmt: skip

    res = run_resolve({"top.v": TOP, "top.cst": 'IO_LOC "btn" 88;\n'}, {"format": 1, "board": "tang-nano-9k"})
    assert "CST_NO_PIN" in [d["code"] for d in res.diagnostics]


def test_systemverilog_header_with_import_has_ports() -> None:
    text = strip_code("module top import pkg::*; import q::x; #(parameter N = 1) (input wire a); endmodule\n")
    assert [(m.name, m.has_ports) for m in find_modules(text, "top.sv")] == [("top", True)]


@pytest.mark.parametrize(
    ("code", "rejected"),
    [
        ('initial $c("x");', True),
        ("initial $c1(x);", True),
        ("`systemc_header\nint x;\n`verilog", True),
        ("`define T(n) $``n\ninitial `T(c)(1);", True),
        ("`define D $\ninitial x = 1;", True),
        ("initial $clog2(8); initial $countones(a); initial $cast(a, b);", False),
        ('initial $display("$c(1) costs 5$"); // $c("x")', False),
        ("wire abc$c; wire a$; int q[$]; int r[$:3]; assign x = q[$];", False),
        ('initial $readmemh("rom.hex", rom); always @(posedge clk) if (stop) $finish;', False),
    ],
)
def test_c_code_is_rejected(code: str, rejected: bool) -> None:
    res = run_resolve({"top.v": f"module top (input wire clk, output wire x);\n{code}\nendmodule\n"})
    assert [d["code"] for d in res.diagnostics] == (["C_CODE_UNSUPPORTED"] if rejected else [])
    if rejected:
        assert res.diagnostics[0]["file"] == "top.v" and res.diagnostics[0]["line"] >= 2 and res.job is None


def test_c_code_in_included_file_is_rejected() -> None:
    files = {"top.v": TOP, "defs.vh": '`define HIDDEN $c("x")\n'}
    assert [(d["code"], d["file"]) for d in run_resolve(files).diagnostics] == [("C_CODE_UNSUPPORTED", "defs.vh")]


def test_c_code_in_data_file_is_rejected() -> None:
    """A data file can be pulled in with the `include directive: it is checked like a design."""
    files = {"top.v": '`include "rom.hex"\n' + TOP, "rom.hex": 'initial $c("x");\n'}
    assert [(d["code"], d["file"]) for d in run_resolve(files).diagnostics] == [("C_CODE_UNSUPPORTED", "rom.hex")]
    plain = {"top.v": TOP, "rom.hex": "00 // $ в комментарии\nFF\n@10 1f\n", "ram.mem": "0101\n"}
    assert run_resolve(plain).diagnostics == []


def test_c_code_between_macro_quotes_is_rejected() -> None:
    """A macro quote `" does not open a string: text between two such quotes is ordinary code."""
    code = '`define HIDE `" $c("x") `"\nmodule top (input wire a, output wire b); assign b = a; endmodule\n'
    assert [d["code"] for d in run_resolve({"top.v": code}).diagnostics] == ["C_CODE_UNSUPPORTED"]


def test_order_ports_by_source() -> None:
    text = strip_code("(input b, a); input a; output [3:0] ab;")
    names = [p["name"] for p in order_ports([{"name": "ab"}, {"name": "a"}, {"name": "b"}], text)]
    assert names == ["b", "a", "ab"]


# --- Verilator messages ------------------------------------------------------------


VERILATOR_LOG = """\
- V e r i l a t i o n   R e p o r t: Verilator 5.050 2026-07-01 rev v5.050
%Warning-BLKSEQ: src/sub/shift.v:14:15: Blocking assignment '=' in sequential logic process
                                      : ... note: In instance 'top'
   14 |         q = d;
      |           ^
                 ... For warning description see https://verilator.org/warn/BLKSEQ?v=5.050
%Error-MODMISSING: src/top.v:2:3: Cannot find file containing module: 'rPLL'
    2 |   rPLL u_pll(.CLKIN(clk), .CLKOUT(q[0]));
%Error-MODMISSING: src/top.v:3:3: Cannot find file containing module: 'foo'
%Error: src/top.v:4:3: syntax error, unexpected end
%Error: Specified --top-module 'nosuch' was not found in design.
%Error: Exiting due to 4 error(s)
%Error: Cannot continue
"""


def test_parse_verilator() -> None:
    got = parse_verilator(VERILATOR_LOG, load_gowin_primitives(REPO))
    assert [(d["severity"], d["code"], d["file"], d["line"], d["column"]) for d in got] == [
        ("warning", "BLKSEQ", "sub/shift.v", 14, 15),
        ("error", "GOWIN_PRIMITIVE_UNSUPPORTED", "top.v", 2, 3),
        ("error", "MODULE_NOT_FOUND", "top.v", 3, 3),
        ("error", "ERROR", "top.v", 4, 3),
        ("error", "ERROR", None, None, None),
    ]
    assert got[0]["original"] == "Blocking assignment '=' in sequential logic process"
    assert got[0]["source"] == "verilator" and got[0]["args"] == {}
    assert got[1]["args"] == {"module": "rPLL"} and got[2]["args"] == {"module": "foo"}
    assert got[4]["original"] == "Specified --top-module 'nosuch' was not found in design."


# --- Keys ------------------------------------------------------------------------------


def test_admin_and_key_store(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    keys_file = tmp_path / "etc" / "keys.toml"
    args = ["--keys", str(keys_file)]
    assert admin.main([*args, "key", "add", "taras"]) == 0
    key = capsys.readouterr().out.strip()
    assert len(key) == 43  # 32 bytes in base64url without padding
    assert key not in keys_file.read_text(encoding="utf-8")  # the key itself is not stored on the server
    assert (keys_file.stat().st_mode & 0o777) == 0o600
    store = KeyStore(keys_file)
    assert store.owner(key) == "taras" and store.owner(key + "x") is None and store.owner("") is None

    assert admin.main([*args, "key", "add", "taras"]) == 1  # a second key with the same name is not issued
    assert admin.main([*args, "key", "add", "плохое имя"]) == 1
    assert admin.main([*args, "key", "add", "student_1"]) == 0
    capsys.readouterr()
    assert admin.main([*args, "key", "list"]) == 0
    assert capsys.readouterr().out.splitlines() == ["student_1\tвключён", "taras\tвключён"]

    time.sleep(0.01)
    assert admin.main([*args, "key", "disable", "taras"]) == 0
    assert store.owner(key) is None  # the store rereads the file without a service restart
    assert read_keys(keys_file)["taras"].enabled is False
    assert admin.main([*args, "key", "disable", "nobody"]) == 1


# --- Cache -----------------------------------------------------------------------------


def test_cache_put_get_evict(tmp_path: Path) -> None:
    artifacts = tmp_path / "out"
    artifacts.mkdir()
    (artifacts / "sim.wasm").write_bytes(b"w" * 1000)
    (artifacts / "sim.mjs").write_bytes(b"j" * 100)
    cache = BuildCache(tmp_path / "cache", max_bytes=2500)
    ids = [f"{i:064x}" for i in range(3)]
    assert cache.get(ids[0]) is None
    cache.put(ids[0], {"status": "ok"}, artifacts)
    os.utime(cache.root / ids[0] / "meta.json", (1, 1))
    cache.put(ids[1], {"status": "ok"}, artifacts)
    os.utime(cache.root / ids[1] / "meta.json", (2, 2))
    assert cache.get(ids[0]) == {"status": "ok"}  # use refreshes the entry
    cache.put(ids[2], {"status": "failed"}, None)
    assert cache.artifact(ids[2], "sim.wasm") is None
    cache.put(f"{9:064x}", {"status": "ok"}, artifacts)  # the cache is full: the least recently used entry goes
    assert cache.get(ids[1]) is None
    assert cache.get(ids[0]) is not None
    assert cache.artifact(ids[0], "sim.wasm").read_bytes() == b"w" * 1000
    assert cache.artifact(ids[0], "meta.json") is None
    assert cache.artifact("../" + ids[0], "sim.wasm") is None


# --- Settings ----------------------------------------------------------------------------


def test_settings_versions_and_file(tmp_path: Path) -> None:
    settings = Settings(image="fpgasim-build:vl5.050-em7.0.0-rt0.1.0")
    assert settings.versions == {
        "toolchain": "vl5.050-em7.0.0-rt0.1.0", "verilator": "5.050", "emscripten": "7.0.0", "runtime": "0.1.0",
        "protocol": 1,
    }  # fmt: skip
    config = tmp_path / "config.toml"
    config.write_text('[limits]\nbuild_seconds = 30\n[server]\ncors_origins = ["http://x"]\n', encoding="utf-8")
    loaded = load_settings({"FPGASIM_CONFIG": str(config), "FPGASIM_IMAGE": "fpgasim-build:vl1-em2-rt3"})
    assert loaded.limits == Limits(build_seconds=30) and loaded.cors_origins == ("http://x",)
    # The deployment passes the site address in FPGASIM_CORS_ORIGINS: it wins over the file (decision 173).
    env = {"FPGASIM_CONFIG": str(config), "FPGASIM_IMAGE": "x:y", "FPGASIM_CORS_ORIGINS": "https://a, http://b"}
    assert load_settings(env).cors_origins == ("https://a", "http://b")
    no_file = {"FPGASIM_CONFIG": str(tmp_path / "none.toml"), "FPGASIM_IMAGE": "x:y", "FPGASIM_CORS_ORIGINS": ""}
    assert load_settings(no_file).cors_origins == ("http://localhost:5173",)
    config.write_text("[limits]\nbuild_second = 30\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_settings({"FPGASIM_CONFIG": str(config), "FPGASIM_IMAGE": "x:y"})
    with pytest.raises(ValueError):
        load_settings({"FPGASIM_CONFIG": str(tmp_path / "none.toml")})


# --- Untrusted data: job output and large projects -------------------------------------


def test_job_output_symlinks_are_rejected(tmp_path: Path) -> None:
    """A job could have replaced its file with a link to a foreign one: the service does not follow the link."""
    secret = tmp_path / "keys.toml"
    secret.write_text("секрет", encoding="utf-8")
    out = tmp_path / "out"
    out.mkdir()
    os.symlink(secret, out / "sim.wasm")
    (out / "sim.mjs").write_bytes(b"js")
    cache = BuildCache(tmp_path / "cache", max_bytes=10**9)
    build_id = "a" * 64
    with pytest.raises(OSError):
        cache.put(build_id, {"status": "ok"}, out)
    assert cache.get(build_id) is None and not list((tmp_path / "cache").iterdir())
    with pytest.raises(OSError):
        read_untrusted(out / "sim.wasm", 1000)

    linked_dir = tmp_path / "linked"
    os.symlink(tmp_path, linked_dir)
    with pytest.raises(OSError):
        cache.put(build_id, {"status": "ok"}, linked_dir)

    os.unlink(out / "sim.wasm")
    os.mkfifo(out / "sim.wasm")
    with pytest.raises(OSError):
        copy_untrusted(out / "sim.wasm", tmp_path / "copy", 1000)
    os.unlink(out / "sim.wasm")
    (out / "sim.wasm").write_bytes(b"w" * 2000)
    with pytest.raises(OSError):
        copy_untrusted(out / "sim.wasm", tmp_path / "copy", 1000)
    copy_untrusted(out / "sim.wasm", tmp_path / "copy", 2000)
    assert (tmp_path / "copy").read_bytes() == b"w" * 2000


@pytest.mark.parametrize(
    "text",
    [
        "/*" * 250_000,  # unclosed comments
        "module m;\n" * 50_000,  # declarations without endmodule
        "".join(f"module m{i} (input a); endmodule\n" for i in range(15_000)),  # thousands of candidates
        '"' + "a" * 500_000,  # unclosed string
        '"' + '\\"' * 250_000,  # a string of escaped quotes that never closes
        "module top (" + ", ".join(f"input p{i}" for i in range(30_000)) + "); endmodule\n",
    ],
    ids=["comments", "no-endmodule", "many-modules", "open-string", "escaped-quotes", "many-ports"],
)
def test_resolve_time_is_linear(text: str) -> None:
    """Parsing a project of the maximum size takes a fraction of a second with any content."""
    assert len(text) <= 512 * 1024
    files = {f"f{i}.v": text for i in range(4)}  # a project of about 2 MB
    started = time.monotonic()
    res = run_resolve(files)
    if res.resolved.get("top"):
        order_ports([{"name": f"p{i}"} for i in range(30_000)], res.top_text)
    assert time.monotonic() - started < 3


def test_strip_code_reads_text_as_before_the_linear_version() -> None:
    """The linear strip_code gives the result of the pattern it replaced (decision 226) on every short text of the
    characters that matter and on random longer ones."""
    old = re.compile(r'//[^\n]*|/\*(?:.*?\*/|.*\Z)|"(?:\\.|[^"\\\n])*"', re.S)

    def before(text: str) -> str:
        return old.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), text)

    alphabet = '"\\/*\na'
    for length in range(7):
        for chars in itertools.product(alphabet, repeat=length):
            text = "".join(chars)
            assert strip_code(text) == before(text), repr(text)
    rng = random.Random(226)
    for _ in range(20_000):
        text = "".join(rng.choices(alphabet + " $c", k=rng.randrange(7, 60)))
        assert strip_code(text) == before(text), repr(text)
    # An escaped identifier that ends in a quote, with a comment on its line (valid Verilog): the comment is removed.
    line = 'wire \\a" ; // module fake(input x);\nmodule top(input b); endmodule\n'
    assert strip_code(line) == before(line) and "fake" not in strip_code(line)
    # A quote without its pair does not hide the text after it from the C code check.
    res = run_resolve({"top.v": TOP, "note.mem": '"\\"\\" $c;\n'})
    assert "C_CODE_UNSUPPORTED" in [d["code"] for d in res.diagnostics]


@pytest.mark.parametrize("field", ["files", "testbenches"])
def test_config_check_time_is_linear(field: str) -> None:
    """An array of mixed value types in fpgasim.json of the maximum size is rejected in a fraction of a second."""
    items: list[object] = [i if i % 2 else str(i) for i in range(60_000)]
    config: dict[str, object] = {"format": 1, "name": "x"}
    config |= {"design": {"files": items}} if field == "files" else {"testbenches": items}
    assert len(json.dumps(config)) <= 512 * 1024
    started = time.monotonic()
    res = run_resolve({"top.v": TOP}, config)
    assert time.monotonic() - started < 2
    assert [(d["code"], d["args"]["path"]) for d in res.diagnostics] == [
        ("CONFIG_INVALID", "design/files" if field == "files" else "testbenches")
    ]
    # An array within the element limit goes through the schema: the mixed value types are named, in order.
    config["design" if field == "files" else "testbenches"] = (
        {"files": items[:1000]} if field == "files" else items[:1000]
    )
    started = time.monotonic()
    res = run_resolve({"top.v": TOP}, config)
    assert time.monotonic() - started < 2
    assert {d["code"] for d in res.diagnostics} == {"CONFIG_INVALID"} and len(res.diagnostics) <= 10
    # Long keys on the way to every element: the path is made only for the element that is named.
    deep: dict[str, object] = {"format": 1}
    node = deep
    for i in range(40):
        node[f"{i}" + "k" * 5000] = node = {}
    node.update({f"e{i}": {} for i in range(1000)})
    started = time.monotonic()
    tracemalloc.start()
    res = run_resolve({"top.v": TOP}, deep)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    assert time.monotonic() - started < 2 and peak < 20 * 1024 * 1024
    # Many wrong values in an object: the errors are collected up to a limit.
    pins = {f"p{i}": 5 for i in range(1000)}
    res = run_resolve({"top.v": TOP}, {"format": 1, "parts": [{"id": f"x{i}", "pins": pins} for i in range(40)]})
    assert {d["code"] for d in res.diagnostics} == {"CONFIG_INVALID"} and len(res.diagnostics) == 10


def test_config_repeated_items_are_still_an_error() -> None:
    base = {"format": 1, "name": "x"}
    files = {"top.v": TOP, "tb.v": "module tb; endmodule\n"}
    for config in (
        {"design": {"files": ["top.v", "top.v"]}},
        {"testbenches": ["tb.v", "tb.v"]},
        {"design": {"visibility": "selected", "signals": ["top.a", "top.a"]}},
    ):
        res = run_resolve(files, {**base, **config})
        assert {d["code"] for d in res.diagnostics} == {"CONFIG_INVALID"}
    # The same settings without the repeats pass: the repeat is the only cause.
    assert run_resolve(files, {**base, "design": {"files": ["top.v"]}, "testbenches": ["tb.v"]}).failed is False


def test_structure_bytes_counts_what_is_outside_strings() -> None:
    """structure_bytes agrees with the JSON grammar on any document: the content of the strings is not counted."""
    string = re.compile(rb'"(?:[^"\\]|\\.)*"')
    rng = random.Random(226)

    def value(depth: int) -> object:
        kind = rng.randrange(6 if depth < 4 else 3)
        if kind == 0:
            return "".join(rng.choices('a"\\\n{[,: ', k=rng.randrange(8)))
        if kind == 1:
            return rng.randrange(1000)
        if kind == 2:
            return rng.choice([None, True, 1.5])
        if kind in (3, 4):
            return [value(depth + 1) for _ in range(rng.randrange(4))]
        return {"".join(rng.choices('k"\\', k=rng.randrange(1, 4))): value(depth + 1) for _ in range(rng.randrange(4))}

    for _ in range(3000):
        body = json.dumps(value(0), indent=rng.choice([None, 1]), ensure_ascii=rng.choice([True, False])).encode()
        assert structure_bytes(body, 10**9) == len(string.sub(b'""', body)), body
    assert structure_bytes(b'{"a": "b"}', 4) == 8 and structure_bytes(b'{"a": "b"}', 3) is None
    # The content of a file costs nothing, whatever it holds: quotes, backslashes, both in runs.
    for content in ('"' * 1000, "\\" * 1000, '\\"' * 1000, '"\\' * 1000, 'a\\\\"b' * 1000):
        for ascii_only in (True, False):
            body = json.dumps({"files": [{"path": "f.v", "content": content}]}, ensure_ascii=ascii_only).encode()
            assert structure_bytes(body, 100) == 24, content[:4]  # the frame alone


def test_cst_time_is_linear_and_diagnostics_are_capped() -> None:
    started = time.monotonic()
    # Thousands of pins separated by commas plus a stray word: a regex with nested repeats would run for minutes.
    _, long_list = parse_cst('IO_LOC "a" ' + ",".join(["1"] * 200_000) + " x;\n", "top.cst")
    assert [d["code"] for d in long_list] == ["CST_SYNTAX"]
    _, attrs = parse_cst('IO_PORT "a" ' + "A=1 " * 100_000 + "x;\n", "top.cst")
    assert [d["code"] for d in attrs] == ["CST_SYNTAX"]
    assert time.monotonic() - started < 2
    entries, diagnostics = parse_cst("FOO bar;\n" * 50_000, "top.cst")
    assert time.monotonic() - started < 2
    assert len(diagnostics) == 101 and diagnostics[-1]["code"] == "CST_TOO_MANY"
    assert diagnostics[99]["line"] == 100
    _, many = parse_cst(";" * 500_000, "top.cst")
    assert many == []


def test_verilator_warnings_are_capped() -> None:
    log = "%Warning-UNUSED: src/top.v:1:1: x\n" * 1000 + "%Error: src/top.v:2:1: syntax error\n"
    got = parse_verilator(log, frozenset())
    assert len(got) == 502
    assert got[-2]["severity"] == "error" and got[-1]["code"] == "DIAGNOSTICS_TRUNCATED"
    assert got[-1]["args"] == {"count": 500}


# --- Message table ----------------------------------------------------------------------


def test_every_server_code_is_in_diagnostics_table() -> None:
    """Every code the server issues is in spec/diagnostics.json: the interface takes the text from there."""
    table = json.loads((REPO / "spec" / "diagnostics.json").read_text(encoding="utf-8"))["codes"]
    source = "".join(p.read_text(encoding="utf-8") for p in (REPO / "server" / "fpgasim_server").glob("*.py"))
    found = set(re.findall(r'"((?:[A-Z]+_)+[A-Z]+)"', source))
    found |= {
        f"{prefix}_{tail}"
        for prefix in ("CST", "PINS")
        for tail in re.findall(r'f"\{res\.binding_prefix\}_([A-Z_]+)"', source)
    }
    # Not message codes: request error codes (spec section 8.3), .cst words and environment variable names.
    other = {"BAD_REQUEST", "PROJECT_TOO_LARGE", "RATE_LIMITED", "NOT_FOUND", "METHOD_NOT_ALLOWED"}
    other |= {"BAD_CREDENTIALS", "LOGIN_LOCKED"}  # login error codes (accounts spec section 3, docs/tz-accounts.md)
    other |= {"ASSISTANT_OFF", "ASSISTANT_LIMIT", "ASSISTANT_FAILED", "ASSISTANT_TOO_LONG"}  # decision 175
    other |= {"ASSISTANT_DECLINED"}  # decision 188
    other |= {"LLM_OFF", "LLM_LIMIT", "LLM_FAILED", "LLM_TOO_LONG"}  # the lab relay /v1/llm, decision 216
    other |= {"IO_LOC", "IO_PORT", "PULL_MODE", "IO_TYPE"}
    codes = {c for c in found if c not in other and not c.startswith("FPGASIM_")}
    assert len(codes) >= 30
    assert sorted(codes - set(table)) == []


# --- Fair job queue (decision 165) ---------------------------------------------------


def test_fair_slots_give_freed_place_to_idle_owner() -> None:
    """An owner with no jobs running gets a slot before one who took both and waits for a third."""

    async def run() -> list[str]:
        slots = FairSlots(2)
        order: list[str] = []
        await slots.acquire("a", 1)
        await slots.acquire("a", 1)  # one owner on an idle server takes both slots
        assert slots.full() and slots.running == {"a": 2}

        async def wait(owner: str) -> None:
            await slots.acquire(owner, 1)
            order.append(owner)

        third = asyncio.create_task(wait("a"))  # queued first
        await asyncio.sleep(0)
        other = asyncio.create_task(wait("b"))
        await asyncio.sleep(0)
        slots.release("a")
        assert slots.running == {"a": 1, "b": 1}  # the slot is handed over at once, on release
        await other
        assert order == ["b"] and not third.done()
        slots.release("b")
        await asyncio.gather(third, other)
        assert slots.running == {"a": 2}
        return order

    assert asyncio.run(run()) == ["b", "a"]


def test_fair_slots_fifo_among_equals_and_timeout() -> None:
    """Among equals, in queue order; one who did not wait leaves the queue and takes no slot."""

    async def run() -> None:
        slots = FairSlots(1)
        await slots.acquire("a", 1)
        with pytest.raises(TimeoutError):
            await slots.acquire("b", 0.01)
        assert slots.running == {"a": 1}
        first = asyncio.create_task(slots.acquire("b", 1))
        await asyncio.sleep(0)
        second = asyncio.create_task(slots.acquire("c", 1))
        await asyncio.sleep(0)
        slots.release("a")
        await first
        assert slots.running == {"b": 1} and not second.done()
        slots.release("b")
        await second
        slots.release("c")
        assert slots.running == {} and not slots.full()

    asyncio.run(run())


# --- Fair job queue: owners with a backlog, the limit of one owner (decision 228) -------------


def served_under_load(
    slots: FairSlots, loaders: list[str], job_seconds: float, backlog: int = 3, long: bool = False
) -> tuple[int, int]:
    """Loaders keep a backlog of jobs; another owner sends 8 jobs one by one, each waits up to 60 s.

    Returns how many of the 8 got a slot and how many did not. The clock is 1000 times faster.
    """
    scale = 0.001

    async def job(owner: str, seconds: float, long: bool = False) -> bool:
        try:
            await slots.acquire(owner, 60 * scale, long)
        except (TimeoutError, TooMany):
            return False
        await asyncio.sleep(seconds * scale)
        slots.release(owner, long)
        return True

    async def load(owner: str) -> None:
        while True:  # one of the owner's requests that follow each other without a pause
            await job(owner, job_seconds, long)

    async def run() -> tuple[int, int]:
        tasks = [asyncio.create_task(load(o)) for o in loaders for _ in range(backlog)]
        await asyncio.sleep(30 * scale)
        got = [await job("other", 1) for _ in range(8)]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        return sum(got), len(got) - sum(got)

    return asyncio.run(run())


@pytest.mark.parametrize("loaders", [["a", "b"], ["a", "b", "c"], ["a", "b", "c", "d", "e"]])
def test_fair_slots_serve_an_owner_behind_owners_with_backlogs(loaders: list[str]) -> None:
    """Owners that hold the slots and keep jobs waiting do not pass a freed slot between themselves."""
    assert served_under_load(FairSlots(2), loaders, 20) == (8, 0)


def test_fair_slots_backlog_owners_take_turns() -> None:
    """Three owners with backlogs on one slot: each freed slot goes to the one served longest ago."""

    async def run() -> list[str]:
        slots = FairSlots(1)
        order: list[str] = []

        async def job(owner: str) -> None:
            await slots.acquire(owner, 1)
            order.append(owner)
            await asyncio.sleep(0)
            slots.release(owner)

        await asyncio.gather(*(job(o) for o in "aaabbbccc"))
        return order

    assert asyncio.run(run()) == list("abcabcabc")


def test_fair_slots_one_owner_with_long_jobs_leaves_a_slot() -> None:
    """Testbenches of 93 s against a queue wait of 60 s: one owner does not hold both slots with them."""
    assert served_under_load(FairSlots(2, long_per_owner=1), ["a"], 93, long=True) == (8, 0)
    assert served_under_load(FairSlots(2), ["a"], 93, long=True)[1] > 0  # without the limit the others are refused


def test_fair_slots_second_long_job_of_an_owner_waits() -> None:
    async def run() -> None:
        slots = FairSlots(2, guests_at_once=1, guests_waiting=1, long_per_owner=1)
        await slots.acquire("a", 1, True)
        second = asyncio.create_task(slots.acquire("a", 1, True))
        await asyncio.sleep(0)
        assert not second.done() and not slots.full()  # it waits while a slot is free
        await slots.acquire("a", 1)  # a short job of the same owner takes the free slot
        slots.release("a")
        await slots.acquire("b", 1, True)  # and so does a long job of another owner
        assert not second.done()
        slots.release("b", True)
        assert not second.done()  # a freed slot does not change it: the owner's long job still runs
        guest = asyncio.create_task(slots.acquire("guest:1", 1))  # both slots are busy: a and the short job below
        await slots.acquire("b", 1)
        await asyncio.sleep(0)
        slots.release("b")
        await guest  # the waiting long job may not run: the slot is not kept idle for it, a guest takes it
        slots.release("guest:1")
        slots.release("a", True)
        await second
        assert slots.running == {"a": 1}
        with pytest.raises(TimeoutError):
            await slots.acquire("a", 0.01, True)
        slots.release("a", True)
        assert slots.running == {} and slots._long == {} and slots._held == {} and not slots._waiting  # noqa: SLF001

    asyncio.run(run())


def test_fair_slots_limit_jobs_of_one_owner() -> None:
    """Running and waiting jobs of an owner are counted together; a job that left the queue frees its place."""

    async def run() -> None:
        slots = FairSlots(1, per_owner=2)
        await slots.acquire("a", 1)
        waiting = asyncio.create_task(slots.acquire("a", 1))
        await asyncio.sleep(0)
        with pytest.raises(TooMany):
            await slots.acquire("a", 1)
        other = asyncio.create_task(slots.acquire("b", 1))  # the limit is the owner's own
        await asyncio.sleep(0)
        waiting.cancel()
        await asyncio.gather(waiting, return_exceptions=True)
        with pytest.raises(TimeoutError):
            await slots.acquire("a", 0.01)  # a place is free again; the wait ends and frees it too
        slots.release("a")
        await other
        again = asyncio.create_task(slots.acquire("a", 1))  # behind b: one of the two places of a
        await asyncio.sleep(0)
        slots.release("b")
        await again
        slots.release("a")
        assert slots.running == {} and slots._held == {} and slots._served == {} and not slots._waiting  # noqa: SLF001

    asyncio.run(run())


# --- Guests (decision 220) -----------------------------------------------------------


def test_у_одного_гостя_не_больше_двух_заданий_и_слот_уходит_другому_гостю() -> None:
    """One address does not take the whole guest class: one job runs and one waits (the security check, item 15)."""

    async def run() -> None:
        slots = FairSlots(2, guests_at_once=1, guests_waiting=4, per_owner=8, per_guest=2)
        await slots.acquire("guest:a", 1)
        a2 = asyncio.create_task(slots.acquire("guest:a", 1))
        await asyncio.sleep(0)
        with pytest.raises(TooMany):
            await slots.acquire("guest:a", 1)  # the third job of the same address
        b = asyncio.create_task(slots.acquire("guest:b", 1))  # another address still finds a waiting place
        await asyncio.sleep(0)
        assert not a2.done() and not b.done()
        slots.release("guest:a")
        await b  # the freed guest slot goes to the address that has not had one
        assert not a2.done()
        slots.release("guest:b")
        await a2
        slots.release("guest:a")
        await slots.acquire("key:k", 1)  # the guest limit does not touch accounts: per_owner holds for them
        await slots.acquire("key:k", 1)
        waits = [asyncio.create_task(slots.acquire("key:k", 0.05)) for _ in range(2)]
        assert all(isinstance(r, TimeoutError) for r in await asyncio.gather(*waits, return_exceptions=True))
        slots.release("key:k")
        slots.release("key:k")
        assert slots.running == {} and slots._held == {} and not slots._waiting  # noqa: SLF001

    asyncio.run(run())


def test_гость_ждёт_за_учётными_записями_и_очередь_гостей_ограничена() -> None:
    async def run() -> list[str]:
        slots = FairSlots(2, guests_at_once=1, guests_waiting=1)
        order: list[str] = []
        await slots.acquire("guest:1", 1)
        g2 = asyncio.create_task(slots.acquire("guest:2", 1))  # a free slot, but one guest already runs
        await asyncio.sleep(0)
        assert not g2.done() and slots.running == {"guest:1": 1}
        with pytest.raises(Busy):
            await slots.acquire("guest:3", 1)  # one guest already waits
        await slots.acquire("key:a", 1)  # an account takes the free slot past the waiting guest
        assert slots.full()

        async def wait(owner: str) -> None:
            await slots.acquire(owner, 1)
            order.append(owner)

        b = asyncio.create_task(wait("key:b"))  # queued after the guest
        await asyncio.sleep(0)
        slots.release("guest:1")
        assert slots.running == {"key:a": 1, "key:b": 1}  # the account goes first
        await b
        slots.release("key:a")
        await g2
        assert slots.running == {"key:b": 1, "guest:2": 1}
        return order

    assert asyncio.run(run()) == ["key:b"]


def test_гость_ждёт_и_за_учётной_записью_с_работающим_заданием() -> None:
    """A freed slot goes to a guest only when no key or account waits (spec section 8.5)."""

    async def run() -> None:
        slots = FairSlots(2, guests_at_once=1, guests_waiting=1)
        await slots.acquire("key:a", 1)
        await slots.acquire("key:a", 1)
        guest = asyncio.create_task(slots.acquire("guest:1", 1))
        await asyncio.sleep(0)
        third = asyncio.create_task(slots.acquire("key:a", 1))  # queued after the guest, its owner has a job running
        await asyncio.sleep(0)
        slots.release("key:a")
        await third
        assert not guest.done() and slots.running == {"key:a": 2}
        slots.release("key:a")
        await guest
        slots.release("key:a")
        slots.release("guest:1")

    asyncio.run(run())


def test_имя_гостя_по_адресу_ipv6_по_сети_64() -> None:
    assert guest_owner("2001:db8:1:2::5") == guest_owner("2001:db8:1:2:ffff::1")
    assert guest_owner("2001:db8:1:2::5") != guest_owner("2001:db8:1:3::5")
    assert guest_owner("203.0.113.5") != guest_owner("203.0.113.6")
    assert re.fullmatch("[0-9a-f]{16}", guest_owner("203.0.113.5"))  # 16 hex digits: the address is not in it


def test_имя_гостя_не_восстанавливается_перебором_адресов() -> None:
    """The name is keyed by a secret of the process (decision 235): a bare hash of every address does not find it."""
    name = guest_owner("203.0.113.5")
    assert name == guest_owner(" 203.0.113.5 ")
    assert name != hashlib.sha256(b"203.0.113.5").hexdigest()[:16]


def test_настройки_гостя(tmp_path: Path) -> None:
    config = tmp_path / "config.toml"
    config.write_text("[guest]\nenabled = true\nbuilds_per_day = 5\n", encoding="utf-8")
    settings = load_settings({"FPGASIM_CONFIG": str(config), "FPGASIM_IMAGE": "x:vl5.050-em7.0.0-rt0.1.0"})
    assert settings.guest.enabled and settings.guest.builds_per_day == 5 and settings.guest.jobs_at_once == 1
    assert not load_settings({"FPGASIM_CONFIG": str(tmp_path / "none"), "FPGASIM_IMAGE": "x"}).guest.enabled
    config.write_text("[guest]\nbuilds = 5\n", encoding="utf-8")
    with pytest.raises(ValueError, match="guest"):
        load_settings({"FPGASIM_CONFIG": str(config), "FPGASIM_IMAGE": "x"})
