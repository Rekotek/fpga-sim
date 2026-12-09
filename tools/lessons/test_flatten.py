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
    assert sorted(hello.generated) == ["prog.hex", "prog_sim.hex"]
    assert not (out / "lesson20_hello" / "prog.hex").exists()
    assert not (out / "lesson20_blink" / "main.c").exists()


def test_без_программы_процессора_сводка_называет_файлы_make(tmp_path: Path) -> None:
    course = cpu_course(tmp_path, with_hex=False)
    blink = by_name(flatten.flatten(course, tmp_path / "out", repo=tmp_path))["lesson20_blink"]
    assert sorted(blink.generated) == ["prog.hex", "prog_sim.hex"]


def test_файл_который_пишет_тестбенч_не_считается_недостающим(tmp_path: Path) -> None:
    """Lesson 17 shape: tb_layer.v writes fpga_h.hex with $fopen, the clean rule deletes it."""
    code = tmp_path / "fpga" / "lesson17" / "code"
    makefile = "sim:\n\tiverilog -o tb.vvp tb_layer.v top.v\n\nclean:\n\trm -f tb.vvp fpga_h.hex\n"
    bench = 'module tb_layer; integer f, g; initial begin f = $fopen("fpga_h.hex", "w"); %s end endmodule\n'
    put(code / "layer" / "Makefile", makefile)
    put(code / "layer" / "top.v", "module top; endmodule\n")
    put(code / "layer" / "tb_layer.v", bench % 'g = $fopen("log.hex", "a");')
    # A file opened for reading is still an input: make deletes in.hex, so the summary names it.
    put(code / "read" / "Makefile", makefile.replace("fpga_h.hex", "fpga_h.hex in.hex"))
    put(code / "read" / "top.v", "module top; endmodule\n")
    put(code / "read" / "tb_layer.v", bench % 'g = $fopen("in.hex", "r"); $readmemh("lost.hex", m);')
    practices = by_name(flatten.flatten(tmp_path / "fpga", tmp_path / "out", repo=tmp_path))
    layer, read = practices["lesson17_layer"], practices["lesson17_read"]
    assert layer.generated == [] and layer.missing == []
    assert read.generated == ["in.hex"] and read.missing == ["lost.hex"]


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
