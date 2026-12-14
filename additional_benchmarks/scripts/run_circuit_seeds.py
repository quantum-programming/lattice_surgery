"""Compile seeded instances with both methods and summarize verified pairs."""
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
import os
import subprocess
import sys
import time
from typing import Any

from comparison_common import (
    EXPERIMENTS, FAMILIES, ROOT, SEEDS, benchmark_name, check_circuit,
    get_commit_id, source_hash,
)
from qasm2in import qasm2in
from run_topols import SEARCH_SETTINGS, run as run_topols
from tqec_interop import build_ours_block_graph, export_verified_block_graph

# TopoLS also searches two internal seeds in parallel per case.
MAX_PARALLEL_CASES = max(
    1, min(4, (os.cpu_count() or 2) // int(SEARCH_SETTINGS["seed_step"])))


def main() -> None:
    if sys.platform != "linux":
        raise SystemExit("Run this comparison under WSL/Linux.")

    work = ROOT / "work"
    work.mkdir(exist_ok=True)
    os.environ["MPLCONFIGDIR"] = str(work / "matplotlib")
    generator_python = ROOT / "benchmarks" / ".venv" / "bin" / "python"
    if not generator_python.is_file():
        raise FileNotFoundError("Run `uv sync --project benchmarks --frozen` first.")
    subprocess.run([
        str(generator_python), str(ROOT / "benchmarks" / "generate_benchmarks.py"),
    ], cwd=ROOT, check=True)

    outputs = ROOT / "results"
    outputs.mkdir(exist_ok=True)
    partial = ROOT / "circuit_seeds.partial.json"
    report: dict[str, Any] = {
        "seeds": list(SEEDS),
        "variation": "MQT input-generation seed. Compiler search seeds remain fixed.",
        "commits": {
            "this_work": get_commit_id(ROOT.parent),
            "topols": get_commit_id(ROOT / "external" / "TopoLS"),
            "tqec": get_commit_id(ROOT / "external" / "tqec"),
        },
        "this_work_source_sha256": source_hash(),
        "configuration": {
            "experiments": [list(setting) for setting in EXPERIMENTS],
            "this_work": "one layer, SA seed 1, 1,000,000 iterations, MSF and outer ring removed before scheduling, Double look-ahead, CareKinkParity",
            "topols": SEARCH_SETTINGS,
        },
        "inputs": {},
        "rows": [],
    }
    previous = partial if partial.exists() else ROOT / "circuit_seeds.json"
    if previous.exists():
        old = json.loads(previous.read_text())
        # Seed ranges and repository commits may change without changing the
        # compiler. Check settings, C++ headers and upstream revisions instead.
        for key in ("configuration", "this_work_source_sha256"):
            if old.get(key) != report[key]:
                raise ValueError(f"Previous run differs in {key}: {previous}")
        if any(old["commits"][tool] != report["commits"][tool]
               for tool in ("topols", "tqec")):
            raise ValueError(f"Previous run has different upstream revisions: {previous}")
        report["rows"] = [
            row for row in old["rows"]
            if row["status"] == "passed" and row["seed"] in SEEDS
            and (outputs / f"{'ours' if row['tool'] == 'this_work' else 'topols'}-"
                 f"{row['benchmark']}-seed{row['seed']}.bgraph").is_file()
        ]
        report["inputs"] = {
            name: digest for name, digest in old["inputs"].items()
            if int(name.rsplit("-seed", 1)[1]) in SEEDS
        }

    executable = work / "ours_cnot"
    subprocess.run([
        "g++", "-std=c++17", "-O2", "-D_GLIBCXX_ASSERTIONS",
        str(ROOT / "scripts" / "ours_cnot.cpp"), "-o", str(executable),
    ], cwd=ROOT, check=True)
    cases = [
        (*setting, family, seed)
        for setting in EXPERIMENTS for family in FAMILIES for seed in SEEDS
    ]
    completed_cases = {
        (row["benchmark"], row["seed"], row["tool"]) for row in report["rows"]
    }
    # Workers only run TopoLS and write isolated case files. The main thread
    # alone updates the report, avoiding concurrent checkpoint writes.
    with ThreadPoolExecutor(max_workers=MAX_PARALLEL_CASES) as executor:
        futures = {}
        for qubit_count, cnot_count, qubits_per_row, family, seed in cases:
            benchmark = benchmark_name(family, qubit_count, cnot_count)
            name = f"{benchmark}-seed{seed}"
            qasm_path = ROOT / "benchmarks" / f"{name}.qasm"
            circuit = check_circuit(qasm_path, qubit_count, cnot_count)
            digest = hashlib.sha256(qasm_path.read_bytes()).hexdigest()
            if name in report["inputs"] and report["inputs"][name] != digest:
                raise ValueError(f"Input changed since partial run: {qasm_path}")
            report["inputs"][name] = digest
            metadata = {
                "benchmark": benchmark, "family": family, "seed": seed,
                "qubit_count": qubit_count, "cnot_count": cnot_count,
                "input_cnot_depth": circuit.depth(),
                "plane_size": 2 * qubits_per_row + 1,
                "status": "passed",
            }
            if (benchmark, seed, "topols") not in completed_cases:
                topols_output = outputs / "raw" / f"topols-{name}"
                future = executor.submit(
                    run_topols, qasm_path, topols_output,
                    outputs / f"topols-{name}.bgraph",
                    qubits_per_row=qubits_per_row,
                    log_path=topols_output / "topols.log",
                )
                futures[future] = (topols_output, metadata)

            if (benchmark, seed, "this_work") not in completed_cases:
                native_input = work / f"{name}.in"
                native_input.write_text(qasm2in(circuit))
                started = time.perf_counter()
                completed = subprocess.run(
                    [str(executable), str(native_input)], capture_output=True,
                    text=True, check=True, timeout=300)
                wall_seconds = time.perf_counter() - started
                ours = json.loads(completed.stdout)
                if (ours["width"], ours["height"]) != (metadata["plane_size"],) * 2:
                    raise ValueError(f"Compilers have different plane sizes: {name}")
                geometry = ours.pop("geometry")
                graph = build_ours_block_graph(circuit, {
                    "depth": ours["total_execution_time"], "geometry": geometry,
                })
                ours["tqec"] = export_verified_block_graph(
                    circuit, graph, outputs / f"ours-{name}.bgraph")
                report["rows"].append({
                    **ours, **metadata, "tool": "this_work",
                    "compilation_seconds": wall_seconds,
                })
                partial.write_text(json.dumps(report, indent=2) + "\n")

        # Checkpoint every successful case before propagating worker failures.
        failures = []
        for future in as_completed(futures):
            topols_output, metadata = futures[future]
            error = future.exception()
            if error is not None:
                failures.append(error)
                print(f"Failed TopoLS: {metadata['benchmark']}, seed {metadata['seed']}: {error}",
                      file=sys.stderr, flush=True)
                continue
            topols = json.loads((topols_output / "metrics.json").read_text())
            report["rows"].append({**topols, **metadata, "tool": "topols"})
            partial.write_text(json.dumps(report, indent=2) + "\n")
            print(f"Completed TopoLS: {metadata['benchmark']}, seed {metadata['seed']}", flush=True)
        if failures:
            raise failures[0]

    destination = ROOT / "circuit_seeds.json"
    destination.write_text(json.dumps(report, indent=2) + "\n")
    subprocess.run([sys.executable, str(ROOT / "scripts" / "analyze_circuit_seeds.py")],
                   cwd=ROOT, check=True)
    subprocess.run([sys.executable, str(ROOT / "scripts" / "render_figures.py")],
                   cwd=ROOT, check=True)
    partial.unlink(missing_ok=True)
    print(destination, flush=True)


if __name__ == "__main__":
    main()
