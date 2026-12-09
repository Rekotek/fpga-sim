"""Tests of tools/lessons/flatten.py on a small fake course tree.

uvx --with pytest pytest -q tools/lessons
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import jsonschema
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import flatten  # noqa: E402

MAKEFILE = """\
# Lesson Makefile: the comment names files that are not sources: uart_tx.v other.v
CORE    = core.v   # shared core
SRC     = top.v $(CORE) pll.v
SIM_SRC = top.v $(CORE) pll_sim.v \\
          extra.v
HEX     = font.hex

top.json: $(SRC) gen.hex
\tyosys -q -p "read_verilog $(SRC); synth_gowin -top top"

top_pnr.json: top.json top.cst
\tnextpnr-himbaechel --vopt cst=top.cst

gen.hex: ref.py
\tpython3 ref.py

sim: tb_top.v $(SIM_SRC)
\tiverilog -g2005 -o tb.vvp tb_top.v $(SIM_SRC)

clean:
\trm -f top.json step*.hex
"""

COMMON_README = """\
# Lesson 05: shared files

```sh
cd lesson05_alpha
cp ../lesson05_common/{core.v,pll_sim.v} ../twoboard_common/extra.v .
cd ..
for d in lesson05_beta lesson05_gamma; do
  cp lesson05_common/{core.v,pll_sim.v,extra.v} $d/
done
cp lesson05_common/top.cst lesson05_beta/
cp <папка с ip.v>/ip.v lesson05_gamma/
```
"""


def put(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture
def course(tmp_path: Path) -> Path:
    root = tmp_path / "fpga"
    code = root / "lesson05" / "code"
    # Shared folder: its README copies out of it.
    put(code / "common" / "README.md", COMMON_README)
    put(code / "common" / "core.v", "module core; endmodule\n")
    put(code / "common" / "pll_sim.v", "module pll; // sim\nendmodule\n")
    put(code / "common" / "extra.v", "module extra; endmodule\n")
    put(code / "common" / "top.cst", "IO_LOC clk 4;\n")
    put(root / "extras" / "twoboard" / "common" / "extra.v", "module extra; endmodule\n")
    # Practice alpha: own top.v, top.cst, pll.v (not taken: SIM_SRC has pll_sim.v) and a data file.
    for name in ("alpha", "beta", "gamma"):
        put(code / name / "Makefile", MAKEFILE)
        put(code / name / "top.v", f'module top; // {name}\ninitial $readmemh("text.hex", m);\nendmodule\n')
        put(code / name / "tb_top.v", "module tb_top; top t(); endmodule\n")
    put(code / "gamma" / "Makefile", MAKEFILE.replace("extra.v\n", "extra.v ip.v\n"))
    put(code / "alpha" / "top.cst", "IO_LOC clk 4;\n")
    put(code / "alpha" / "pll.v", "module pll; rPLL p(); endmodule\n")
    put(code / "alpha" / "font.hex", "00\n")
    put(code / "alpha" / "text.hex", "01\n")
    put(code / "alpha" / "notes.py", "print()\n")
    put(code / "alpha" / "fpgasim.json", '{"format": 1}\n')
    # Two different text.hex in other folders of the lesson: ambiguous for beta and gamma.
    put(code / "beta" / "font.hex", "00\n")
    put(code / "other" / "text.hex", "02\n")
    put(code / "other2" / "text.hex", "03\n")
    put(code / "other" / "top.v", "module top; endmodule\n")
    # Folders without a design.
    put(code / "var" / "variant.py", "print()\n")
    put(code / "py" / "Makefile", "run:\n\tpython3 x.py\n")
    return root


def tree_digest(root: Path) -> str:
    h = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        h.update(str(path.relative_to(root)).encode())
        if path.is_file():
            h.update(path.read_bytes())
    return h.hexdigest()


def by_name(practices: list[flatten.Practice]) -> dict[str, flatten.Practice]:
    return {p.name: p for p in practices}


def test_разбор_makefile_переменные_комментарии_продолжения() -> None:
    make = flatten.parse_makefile(MAKEFILE)
    design, benches = flatten.design_list(make)
    assert design == ["top.v", "core.v", "pll_sim.v", "extra.v"]
    assert benches == ["tb_top.v"]
    assert make.makes("gen.hex") and make.makes("step1.hex") and not make.makes("font.hex")


def test_список_из_iverilog_без_переменных() -> None:
    make = flatten.parse_makefile("sim:\n\tiverilog -g2005 -o tb.vvp tb_top.v top.v\n\tvvp -n tb.vvp\n")
    assert flatten.design_list(make) == (["top.v"], ["tb_top.v"])


def test_cp_шаги_cd_цикл_явная_папка_и_заглушка(course: Path) -> None:
    readme = course / "lesson05" / "code" / "common" / "README.md"
    steps = flatten.readme_copies(course, readme)
    code = course / "lesson05" / "code"
    alpha = [(c.name, c.source) for c in steps[code / "alpha"]]
    assert ("extra.v", course / "extras" / "twoboard" / "common") in alpha
    assert ("core.v", code / "common") in alpha
    beta = [c.name for c in steps[code / "beta"]]
    assert beta == ["core.v", "pll_sim.v", "extra.v", "top.cst"]
    gamma = [(c.name, c.source) for c in steps[code / "gamma"]]
    assert ("ip.v", None) in gamma


def test_цикл_с_переносом_строки_обратной_косой(tmp_path: Path) -> None:
    """Список папок цикла перенесён на вторую строку через ``\\`` (README уроков 31-35)."""
    code = tmp_path / "lesson31" / "code"
    for name in ("common", "adc", "sum"):
        (code / name).mkdir(parents=True)
    readme = code / "common" / "README.md"
    readme.write_text(
        "```sh\n"
        "for d in lesson31_adc \\\n"
        "         lesson31_sum; do\n"
        "  cp lesson31_common/{cpu.v,top.v} $d/\n"
        "done\n"
        "```\n",
        encoding="utf-8",
    )
    steps = flatten.readme_copies(tmp_path, readme)
    assert [c.name for c in steps[code / "adc"]] == ["cpu.v", "top.v"]
    assert [c.name for c in steps[code / "sum"]] == ["cpu.v", "top.v"]


def test_папки_практик_общие_и_без_схемы_пропускаются(course: Path, tmp_path: Path) -> None:
    practices = by_name(flatten.flatten(course, tmp_path / "out", repo=tmp_path))
    assert set(practices) == {"lesson05_alpha", "lesson05_beta", "lesson05_gamma", "lesson05_other"}


def test_копирует_только_нужные_файлы(course: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"
    flatten.flatten(course, out, repo=tmp_path)
    alpha = sorted(p.name for p in (out / "lesson05_alpha").iterdir())
    assert alpha == [
        "core.v",
        "extra.v",
        "font.hex",
        "fpgasim.json",
        "pll_sim.v",
        "tb_top.v",
        "text.hex",
        "top.cst",
        "top.v",
    ]
    assert (out / "lesson05_alpha" / "pll_sim.v").read_text() == "module pll; // sim\nendmodule\n"
    assert not (out / "lesson05_alpha" / "pll_sim.v").is_symlink()


def test_нехватка_неоднозначность_и_файлы_make(course: Path, tmp_path: Path) -> None:
    practices = by_name(flatten.flatten(course, tmp_path / "out", repo=tmp_path))
    beta, gamma = practices["lesson05_beta"], practices["lesson05_gamma"]
    assert set(beta.ambiguous) == {"text.hex"}
    assert beta.files["top.cst"] == course / "lesson05" / "code" / "common" / "top.cst"
    # gamma has no top.cst by a cp step: the shared folder of the lesson is the next tier.
    assert gamma.files["top.cst"] == course / "lesson05" / "code" / "common" / "top.cst"
    # font.hex: beta has its own copy; gamma takes it from the lesson (alpha and beta agree).
    assert gamma.files["font.hex"].read_text() == "00\n"
    assert beta.missing == [] and beta.generated == []


def test_пример_fpgasim_json_из_репозитория(course: Path, tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    put(repo / "examples" / "lessons" / "lesson05_beta" / "fpgasim.json", '{"format": 1, "board": "x"}\n')
    out = tmp_path / "out"
    flatten.flatten(course, out, repo=repo)
    assert (out / "lesson05_beta" / "fpgasim.json").read_text() == '{"format": 1, "board": "x"}\n'
    assert (out / "lesson05_gamma" / "fpgasim.json").read_text() == flatten.TOP_CONFIG


def test_fpgasim_json_с_верхним_модулем_по_схеме(course: Path, tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    put(repo / "examples" / "lessons" / "lesson05_beta" / "fpgasim.json", '{"format": 1, "board": "x"}\n')
    out = tmp_path / "out"
    flatten.flatten(course, out, repo=repo)
    written = json.loads((out / "lesson05_gamma" / "fpgasim.json").read_text())
    assert written == {"format": 1, "design": {"top": "top"}}
    schema = json.loads((flatten.REPO / "spec" / "fpgasim.schema.json").read_text())
    jsonschema.Draft202012Validator(schema).validate(written)
    # The own and the example fpgasim.json stay as they are.
    assert (out / "lesson05_alpha" / "fpgasim.json").read_text() == '{"format": 1}\n'
    assert (out / "lesson05_beta" / "fpgasim.json").read_text() == '{"format": 1, "board": "x"}\n'


def test_без_module_top_fpgasim_json_не_пишется(course: Path, tmp_path: Path) -> None:
    code = course / "lesson05" / "code"
    put(code / "gamma" / "top.v", "module main; endmodule\n")
    put(code / "gamma" / "tb_top.v", "module top; endmodule\n")
    out = tmp_path / "out"
    flatten.flatten(course, out, repo=tmp_path)
    assert not (out / "lesson05_gamma" / "fpgasim.json").exists()


def test_повторный_запуск_удаляет_старое_только_в_своей_папке(course: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"
    put(out / "lesson05_alpha" / "stale.v", "old\n")
    put(out / "keep" / "mine.txt", "mine\n")
    put(out / "note.txt", "note\n")
    before = tree_digest(course)
    flatten.flatten(course, out, repo=tmp_path)
    flatten.flatten(course, out, repo=tmp_path)
    assert not (out / "lesson05_alpha" / "stale.v").exists()
    assert (out / "keep" / "mine.txt").read_text() == "mine\n"
    assert (out / "note.txt").read_text() == "note\n"
    assert tree_digest(course) == before


def test_повторный_запуск_в_папку_sim_внутри_курса(course: Path, tmp_path: Path) -> None:
    flatten.flatten(course, course / "sim", repo=tmp_path)
    put(course / "sim" / "lesson05_alpha" / "stale.v", "old\n")
    flatten.flatten(course, course / "sim", repo=tmp_path)
    assert (course / "sim" / "lesson05_alpha" / "top.v").is_file()
    assert not (course / "sim" / "lesson05_alpha" / "stale.v").exists()


def test_отказ_писать_в_папку_курса(course: Path) -> None:
    with pytest.raises(SystemExit):
        flatten.flatten(course, course, repo=course)
    with pytest.raises(SystemExit):
        flatten.flatten(course, course / "lesson05" / "out", repo=course)


def test_сводка_по_русски(course: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"
    text = flatten.report(flatten.flatten(course, out, repo=tmp_path), course, out)
    assert text.startswith("папок сделано: 4")
    assert "неоднозначно text.hex" in text
    assert "ip.v (README: взять вне курса)" in text


IP = b"module ip; endmodule\n"
IP_PIN = f"""
```sh
curl -O https://example.org/cores/abc123/ip.v
shasum -a 256 ip.v                # {hashlib.sha256(IP).hexdigest()}
```
"""


def test_файл_вне_курса_скачивается_по_закреплённой_ссылке(course: Path, tmp_path: Path) -> None:
    readme = course / "lesson05" / "code" / "common" / "README.md"
    put(readme, readme.read_text(encoding="utf-8") + IP_PIN)
    asked: list[str] = []

    def fetch(url: str) -> bytes:
        asked.append(url)
        return IP

    out = tmp_path / "out"
    gamma = by_name(flatten.flatten(course, out, repo=tmp_path, fetch=fetch))["lesson05_gamma"]
    assert "ip.v" not in " ".join(gamma.missing)
    assert (out / "lesson05_gamma" / "ip.v").read_bytes() == IP
    assert asked == ["https://example.org/cores/abc123/ip.v"]


def test_скачанный_файл_с_другой_суммой_не_кладётся(course: Path, tmp_path: Path) -> None:
    readme = course / "lesson05" / "code" / "common" / "README.md"
    put(readme, readme.read_text(encoding="utf-8") + IP_PIN)
    out = tmp_path / "out"
    gamma = by_name(flatten.flatten(course, out, repo=tmp_path, fetch=lambda _: b"module evil; endmodule\n"))[
        "lesson05_gamma"
    ]
    assert not (out / "lesson05_gamma" / "ip.v").exists()
    assert any(m.startswith("ip.v (SHA-256 не совпал") for m in gamma.missing)


def test_сбой_сети_оставляет_файл_в_недостающих(course: Path, tmp_path: Path) -> None:
    readme = course / "lesson05" / "code" / "common" / "README.md"
    put(readme, readme.read_text(encoding="utf-8") + IP_PIN)

    def offline(url: str) -> bytes:
        raise OSError("нет сети")

    gamma = by_name(flatten.flatten(course, tmp_path / "out", repo=tmp_path, fetch=offline))["lesson05_gamma"]
    assert any(m.startswith("ip.v (не скачан: нет сети") for m in gamma.missing)


def test_без_закрепления_в_readme_сеть_не_трогается(course: Path, tmp_path: Path) -> None:
    def no_network(url: str) -> bytes:
        raise AssertionError(f"неожиданное скачивание {url}")

    gamma = by_name(flatten.flatten(course, tmp_path / "out", repo=tmp_path, fetch=no_network))["lesson05_gamma"]
    assert "ip.v (README: взять вне курса)" in gamma.missing


CPU_MAKEFILE = """\
SRC = top.v
prog.elf: main.c
\triscv64-elf-gcc -o $@ main.c
prog_sim.elf: main.c
\triscv64-elf-gcc -DDELAY=100 -o $@ main.c
%.hex: %.elf
\tpython3 makehex.py $*.bin 2048 > $@
sim: tb_top.v $(SRC) prog_sim.hex
\tiverilog -g2005 -s tb_top -o tb.vvp tb_top.v $(SRC)
"""


def cpu_course(tmp_path: Path, with_hex: bool) -> Path:
    """Lesson 20 shape: top.v names prog.hex, tb_top.v overrides it with prog_sim.hex, make builds both."""
    root = tmp_path / "fpga"
    code = root / "lesson20" / "code"
    for name in ("blink", "hello"):
        put(code / name / "Makefile", CPU_MAKEFILE)
        put(code / name / "top.v", 'module top #(parameter PROG = "prog.hex"); endmodule\n')
        put(code / name / "tb_top.v", 'module tb_top; top #(.PROG("prog_sim.hex")) dut(); endmodule\n')
        put(code / name / "main.c", "int main(void) { return 0; }\n")
    if with_hex:
        put(code / "blink" / "prog.hex", "00000013\n")
        put(code / "blink" / "prog_sim.hex", "00000093\n")
    return root


def test_программа_процессора_копируется_из_папки_практики(tmp_path: Path) -> None:
    course = cpu_course(tmp_path, with_hex=True)
    out = tmp_path / "out"
    practices = by_name(flatten.flatten(course, out, repo=tmp_path))
    blink, hello = practices["lesson20_blink"], practices["lesson20_hello"]
    assert (out / "lesson20_blink" / "prog.hex").read_text() == "00000013\n"
    assert (out / "lesson20_blink" / "prog_sim.hex").read_text() == "00000093\n"
    assert blink.generated == [] and blink.missing == []
    # Another practice of the lesson does not borrow blink's program: make builds its own from its main.c.
    # Only its testbench reads prog_sim.hex, so the testbench is not taken; top.v still lacks prog.hex.
    assert hello.generated == ["prog.hex"] and hello.skipped == {"tb_top.v": ["prog_sim.hex"]}
    assert not (out / "lesson20_hello" / "prog.hex").exists()
    assert not (out / "lesson20_blink" / "main.c").exists()


def test_без_программы_процессора_сводка_называет_файлы_make(tmp_path: Path) -> None:
    course = cpu_course(tmp_path, with_hex=False)
    blink = by_name(flatten.flatten(course, tmp_path / "out", repo=tmp_path))["lesson20_blink"]
    assert blink.generated == ["prog.hex"] and blink.skipped == {"tb_top.v": ["prog_sim.hex"]}
    assert "создаёт make, в курсе нет: prog.hex" in flatten.report([blink], course, tmp_path / "out")
    assert "тестбенч не взят: tb_top.v (нет prog_sim.hex)" in flatten.report([blink], course, tmp_path / "out")


def test_файл_который_пишет_тестбенч_не_считается_недостающим(tmp_path: Path) -> None:
    """Lesson 17 shape: tb_layer.v writes fpga_h.hex with $fopen, the clean rule deletes it."""
    code = tmp_path / "fpga" / "lesson17" / "code"
    makefile = "sim:\n\tiverilog -o tb.vvp tb_layer.v top.v\n\nclean:\n\trm -f tb.vvp fpga_h.hex\n"
    bench = 'module tb_layer; integer f, g; initial begin f = $fopen("fpga_h.hex", "w"); %s end endmodule\n'
    put(code / "layer" / "Makefile", makefile)
    put(code / "layer" / "top.v", "module top; endmodule\n")
    put(code / "layer" / "tb_layer.v", bench % 'g = $fopen("log.hex", "a");')
    # A file opened for reading is still an input: make deletes in.hex, so the summary names it. The design
    # reads in.hex too, so the testbench stays (see the tests of a testbench without its data below).
    put(code / "read" / "Makefile", makefile.replace("fpga_h.hex", "fpga_h.hex in.hex"))
    put(code / "read" / "top.v", 'module top; initial $readmemh("in.hex", m); endmodule\n')
    put(code / "read" / "tb_layer.v", bench % 'g = $fopen("in.hex", "r"); $readmemh("lost.hex", m);')
    practices = by_name(flatten.flatten(tmp_path / "fpga", tmp_path / "out", repo=tmp_path))
    layer, read = practices["lesson17_layer"], practices["lesson17_read"]
    assert layer.generated == [] and layer.missing == []
    assert read.generated == ["in.hex"] and read.missing == ["lost.hex"]
    assert layer.skipped == {} and read.skipped == {}


STEPS_MAKEFILE = """\
SIM_SRC = top.v
STEPS   = step1.hex step2.hex
$(STEPS): deep_ref.py
\tpython3 deep_ref.py keys "1" step1
sim: tb_top.v $(SIM_SRC) $(STEPS) ref.hex
\tiverilog -g2005 -o tb.vvp tb_top.v $(SIM_SRC)
\tvvp -n tb.vvp
"""


def steps_course(tmp_path: Path, with_hex: bool) -> Path:
    """Lesson 26 shape: the testbench builds the reference names with $sformat, the sim rule lists them."""
    root = tmp_path / "fpga"
    deep = root / "lesson26" / "code" / "deep"
    put(deep / "Makefile", STEPS_MAKEFILE)
    put(deep / "top.v", "module top; endmodule\n")
    put(deep / "tb_top.v", 'module tb_top; initial $sformat(name, "step%0d.hex", 1); top dut(); endmodule\n')
    if with_hex:
        for name in ("step1.hex", "step2.hex", "ref.hex"):
            put(deep / name, "00\n")
    return root


def test_эталоны_из_зависимостей_цели_sim_копируются(tmp_path: Path) -> None:
    out = tmp_path / "out"
    deep = by_name(flatten.flatten(steps_course(tmp_path, with_hex=True), out, repo=tmp_path))["lesson26_deep"]
    for name in ("step1.hex", "step2.hex", "ref.hex"):
        assert (out / "lesson26_deep" / name).read_text() == "00\n"
    assert deep.generated == [] and deep.missing == []


def test_без_эталонов_сводка_называет_файлы_цели_sim(tmp_path: Path) -> None:
    deep = by_name(flatten.flatten(steps_course(tmp_path, with_hex=False), tmp_path / "out", repo=tmp_path))
    assert sorted(deep["lesson26_deep"].generated) == ["step1.hex", "step2.hex"]
    assert deep["lesson26_deep"].missing == ["ref.hex"]


DORMANN_MAKEFILE = """\
SRC = top.v cpu.v
tb.vvp: tb_top.v $(SRC) rom.hex
\tiverilog -g2005 -s tb_top -o tb.vvp tb_top.v $(SRC)
sim: tb.vvp
\tvvp -n tb.vvp
test.hex: test.bin testhex.py
\tpython3 testhex.py test.bin test.hex
tbd.vvp: tb_dormann.v cpu.v
\tiverilog -g2005 -s tb_dormann -o tbd.vvp tb_dormann.v cpu.v
itest: tbd.vvp test.hex
\tvvp -n tbd.vvp
"""


def dormann_course(tmp_path: Path, design_reads: bool = False) -> Path:
    """Lesson 34 shape: a second testbench reads test.hex, which make builds from a downloaded test."""
    root = tmp_path / "fpga"
    hello = root / "lesson34" / "code" / "hello"
    put(hello / "Makefile", DORMANN_MAKEFILE)
    put(hello / "top.v", 'module top; initial $readmemh("rom.hex", m); cpu c(); endmodule\n')
    put(hello / "cpu.v", "module cpu; %s endmodule\n" % ('initial $readmemh("test.hex", m);' if design_reads else ""))
    put(hello / "rom.hex", "00\n")
    put(hello / "tb_top.v", "module tb_top; top dut(); endmodule\n")
    put(hello / "tb_dormann.v", '`include "trace.vh"\nmodule tb_dormann; initial $readmemh("test.hex", m); endmodule\n')
    put(hello / "trace.vh", "// used by tb_dormann.v only\n")
    return root


def test_тестбенч_без_файла_который_создаёт_make_не_берётся(tmp_path: Path) -> None:
    course, out = dormann_course(tmp_path), tmp_path / "out"
    hello = by_name(flatten.flatten(course, out, repo=tmp_path))["lesson34_hello"]
    assert hello.skipped == {"tb_dormann.v": ["test.hex"]}
    assert hello.generated == [] and hello.missing == []
    # The testbench and the file only it includes are not copied; the main testbench and the design are.
    assert sorted(p.name for p in (out / "lesson34_hello").iterdir()) == [
        "cpu.v",
        "fpgasim.json",
        "rom.hex",
        "tb_top.v",
        "top.v",
    ]
    line = flatten.report([hello], course, out).splitlines()[1]
    assert line == "  lesson34_hello: файлов 4; тестбенч не взят: tb_dormann.v (нет test.hex)"


def test_тестбенч_остаётся_когда_файл_читает_и_схема(tmp_path: Path) -> None:
    course, out = dormann_course(tmp_path, design_reads=True), tmp_path / "out"
    hello = by_name(flatten.flatten(course, out, repo=tmp_path))["lesson34_hello"]
    assert hello.skipped == {} and hello.generated == ["test.hex"]
    assert (out / "lesson34_hello" / "tb_dormann.v").is_file()


def test_тестбенч_остаётся_когда_файл_есть_в_курсе(tmp_path: Path) -> None:
    course, out = dormann_course(tmp_path), tmp_path / "out"
    put(course / "lesson34" / "code" / "hello" / "test.hex", "00\n")
    hello = by_name(flatten.flatten(course, out, repo=tmp_path))["lesson34_hello"]
    assert hello.skipped == {} and hello.generated == []
    assert (out / "lesson34_hello" / "tb_dormann.v").is_file() and (out / "lesson34_hello" / "test.hex").is_file()


def test_эталон_цели_sim_уходит_вместе_с_единственным_тестбенчем(tmp_path: Path) -> None:
    """Lesson 24 shape: the sim rule lists dive_all.hex, and only tb_top.v reads it."""
    dive = tmp_path / "fpga" / "lesson24" / "code" / "dive"
    makefile = "SIM_SRC = top.v\ndive_all.hex: ref.py\n\tpython3 ref.py\n"
    makefile += "sim: tb_top.v $(SIM_SRC) dive_all.hex\n\tiverilog -g2005 -o tb.vvp tb_top.v $(SIM_SRC)\n"
    put(dive / "Makefile", makefile)
    put(dive / "top.v", "module top; endmodule\n")
    put(dive / "tb_top.v", 'module tb_top; initial $readmemh("dive_all.hex", r); top dut(); endmodule\n')
    out = tmp_path / "out"
    practice = by_name(flatten.flatten(tmp_path / "fpga", out, repo=tmp_path))["lesson24_dive"]
    assert practice.skipped == {"tb_top.v": ["dive_all.hex"]} and practice.generated == []
    assert sorted(p.name for p in (out / "lesson24_dive").iterdir()) == ["fpgasim.json", "top.v"]


def generated_course(tmp_path: Path, files: dict[str, str], benches: str = "tb_top.v") -> Path:
    """One practice whose Makefile makes x.hex; the course does not keep it."""
    folder = tmp_path / "fpga" / "lesson40" / "code" / "one"
    names = benches.split()
    recipes = "".join(f"\tiverilog -g2005 -o {n}.vvp {n} top.v\n" for n in names)
    put(folder / "Makefile", f"SRC = top.v\nx.hex: ref.py\n\tpython3 ref.py\nsim: {benches} top.v\n{recipes}")
    for name, text in {"top.v": "module top; endmodule\n", **files}.items():
        put(folder / name, text)
    return tmp_path / "fpga"


def one(tmp_path: Path, files: dict[str, str], benches: str = "tb_top.v") -> flatten.Practice:
    course = generated_course(tmp_path, files, benches)
    return by_name(flatten.flatten(course, tmp_path / "out", repo=tmp_path))["lesson40_one"]


def test_заголовок_схемы_с_именем_tb_остаётся(tmp_path: Path) -> None:
    files = {
        "top.v": '`include "tb_helpers.vh"\nmodule top; endmodule\n',
        "tb_helpers.vh": '`define LOAD $readmemh("x.hex", m);\n',
        "tb_top.v": "module tb_top; top dut(); endmodule\n",
    }
    practice = one(tmp_path, files)
    assert practice.skipped == {} and practice.generated == ["x.hex"]
    assert (tmp_path / "out" / "lesson40_one" / "tb_helpers.vh").is_file()


def test_имя_файла_в_комментарии_не_чтение(tmp_path: Path) -> None:
    bench = 'module tb_top; // $readmemh("x.hex", m);\n/* "x.hex"\n "x.hex" */ initial $finish; endmodule\n'
    practice = one(tmp_path, {"tb_top.v": bench})
    # The testbench stays; the name still counts for copying and for the report, as before the rule.
    assert practice.skipped == {} and practice.generated == ["x.hex"]
    assert (tmp_path / "out" / "lesson40_one" / "tb_top.v").is_file()


def test_тестбенч_читает_файл_через_вложенный_include(tmp_path: Path) -> None:
    files = {
        "tb_top.v": '`include "load.vh"\nmodule tb_top; top dut(); endmodule\n',
        "load.vh": '`define LOAD $readmemh("x.hex", m);\n',
    }
    practice = one(tmp_path, files)
    assert practice.skipped == {"tb_top.v": ["x.hex"]} and practice.generated == []
    assert sorted(p.name for p in (tmp_path / "out" / "lesson40_one").iterdir()) == ["fpgasim.json", "top.v"]


def test_файл_который_пишет_другой_тестбенч_не_спасает_читателя(tmp_path: Path) -> None:
    """The server runs one chosen testbench: what another testbench writes is not there."""
    files = {
        "tb_writer.v": 'module tb_writer; integer f; initial f = $fopen("x.hex", "w"); endmodule\n',
        "tb_reader.v": 'module tb_reader; initial $readmemh("x.hex", m); endmodule\n',
        "tb_both.v": 'module tb_both; initial begin f = $fopen("x.hex", "w"); $readmemh("x.hex", m); end endmodule\n',
    }
    practice = one(tmp_path, files, benches="tb_writer.v tb_reader.v tb_both.v")
    assert practice.skipped == {"tb_reader.v": ["x.hex"]} and practice.generated == []
    assert sorted(p.name for p in (tmp_path / "out" / "lesson40_one").iterdir()) == [
        "fpgasim.json",
        "tb_both.v",
        "tb_writer.v",
        "top.v",
    ]


def test_тестбенч_открывает_файл_на_чтение_и_не_берётся(tmp_path: Path) -> None:
    bench = 'module tb_top; integer g; initial g = $fopen("x.hex", "r"); endmodule\n'
    assert one(tmp_path, {"tb_top.v": bench}).skipped == {"tb_top.v": ["x.hex"]}


def test_две_косые_черты_в_строке_не_комментарий(tmp_path: Path) -> None:
    top = 'module top; initial begin $display("https://x.test \\" //"); $readmemh("present.hex", m); end endmodule\n'
    practice = one(tmp_path, {"top.v": top, "present.hex": "42\n", "tb_top.v": "module tb_top; endmodule\n"})
    assert practice.missing == [] and practice.generated == []
    assert (tmp_path / "out" / "lesson40_one" / "present.hex").read_text() == "42\n"


def test_пропущенный_тестбенч_остаётся_когда_его_включает_другой(tmp_path: Path) -> None:
    files = {
        "tb_helper.v": '`define DONE $finish\nmodule tb_helper; initial $readmemh("x.hex", m); endmodule\n',
        "tb_main.v": '`include "tb_helper.v"\nmodule tb_main; initial f = $fopen("x.hex", "w"); endmodule\n',
    }
    practice = one(tmp_path, files, benches="tb_helper.v tb_main.v")
    assert practice.skipped == {} and practice.generated == []
    assert (tmp_path / "out" / "lesson40_one" / "tb_helper.v").is_file()
    assert (tmp_path / "out" / "lesson40_one" / "tb_main.v").is_file()


def test_файл_названный_только_в_комментарии_копируется_как_раньше(tmp_path: Path) -> None:
    top = 'module top; wire \\net//suffix ; initial $readmemh("a.hex", m); // data: "b.hex"\nendmodule\n'
    files = {"top.v": top, "a.hex": "01\n", "b.hex": "02\n", "tb_top.v": "module tb_top; endmodule\n"}
    practice = one(tmp_path, files)
    assert practice.missing == [] and practice.generated == []
    assert (tmp_path / "out" / "lesson40_one" / "a.hex").is_file()
    assert (tmp_path / "out" / "lesson40_one" / "b.hex").is_file()
