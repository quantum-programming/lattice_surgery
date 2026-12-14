"""Run one TopoLS case and export metrics and the verified TQEC representation."""
import json
import pickle
import shutil
import subprocess
import sys
from pathlib import Path

from qiskit import qasm2
from tqec_interop import build_topols_block_graph, export_verified_block_graph

ROOT = Path(__file__).resolve().parents[1]


# Fixed search budget for every size; only the placement width varies.
# Reference: external/TopoLS/docs/exp.py (paper reproduction script).
# Use its Full-Opt configuration and ghz_16 search budget at every size.
# The paper uses different search budgets for different benchmarks; these
# are not universal paper settings. Only the Python engine is our override.
SEARCH_SETTINGS = {
    "block_size_max": 20,  # 論文再現設定: Full-Optのblock size。
    "zx_opt": 1,  # 論文再現設定: ZX簡略化を有効化。
    "dir_opt": 1,  # 論文再現設定: Full-Optのdirection optimization。
    "random_seed": 0,  # 論文再現設定: ghz_16の最初の内部seed。
    "seed_step": 2,  # 論文再現設定: ghz_16の2 internal seeds。
    "time_bound": 2,  # 論文再現設定: ghz_16の2秒相当/MCTS call。
    "iter_num": 1000,  # 論文再現設定: ghz_16のiterations/call上限。
    "backtrack": 1,  # 論文再現設定: ghz_16と同じく代替状態を1つ再試行。
    "engine": "python",  # こちらで変更: Rustの有無によらず実装を固定 (再現スクリプトはauto)。
}


def run(
        source: Path, output: Path, bgraph_path: Path,
        qubits_per_row: int = 3,
        log_path: Path | None = None) -> None:
    source, output = source.resolve(), output.resolve()
    name = source.stem
    output.mkdir(parents=True, exist_ok=True)
    (output / "benchmark").mkdir(exist_ok=True)
    shutil.copy2(source, output / "benchmark" / source.name)

    program = ROOT / "external" / "TopoLS" / "docs" / "prog.py"
    settings = {**SEARCH_SETTINGS, "qubits_per_row": qubits_per_row}
    command = [sys.executable, str(program), "-f", name, "-l", str(qubits_per_row)]
    for option, value in SEARCH_SETTINGS.items():
        command.extend([f"--{option}", str(value)])
    if log_path is None:
        subprocess.run(command, cwd=output, check=True)
    else:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("w") as log:
            subprocess.run(
                command, cwd=output, check=True,
                stdout=log, stderr=subprocess.STDOUT)

    data = pickle.loads((output / "result" / "topols" / f"{name}.pkl").read_bytes())
    metrics = {
        "total_execution_time": int(data["time"]),
        "spatial_footprint": int(data["space"]),
        "compilation_seconds": data["compilation_time"],
        "settings": settings,
    }
    block_graph = build_topols_block_graph(output / "result" / "topols" / f"{name}.pkl")
    circuit = qasm2.load(source)
    circuit.name = source.stem
    metrics["tqec"] = export_verified_block_graph(circuit, block_graph, bgraph_path)
    (output / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n")
