# Additional benchmarks

This directory compares Double-slice and TopoLS on max-parallel and min-parallel
circuit families over generation seeds 41--48 at 8 qubits / 32 CNOTs,
16 qubits / 64 CNOTs, and 32 qubits / 128 CNOTs.
Seed 45 is the MQT QECC generators' default and supplies the representative figures.
We restrict the seeds to 41--48 because adding seed 49 exposes a minor input-generation
issue: the 32-qubit min-parallel generator produces 150 CNOTs instead of 128
while ensuring that every qubit is used.

## Reproduction

Use Linux/WSL, Git, Python 3.13, uv, `g++` with C++17 support, and
`pdfcrop` (with TeX and Ghostscript) for figures. Initialize the TopoLS and
TQEC submodules, then run from this directory:

```bash
uv sync --frozen
uv sync --project benchmarks --frozen
.venv/bin/python scripts/run_circuit_seeds.py
.venv/bin/python -m unittest discover -s tests -v
```

Environment synchronization installs the locked dependencies and removes packages
not included in each project. The experiment generates all inputs, compiles both
methods, verifies and
saves their TQEC BlockGraphs, writes `circuit_seeds.json`, regenerates the aggregate
LaTeX table, and renders the eight seed-45 geometry figures for 8 and 16 qubits.

Versioned experiment data are organized as follows:

- `benchmarks/`: all generated QASM inputs.
- `results/`: every successful BGRAPH output.
- `circuit_seeds.json`: configuration, input hashes, failures, metrics, and summaries.
- `figures/`: the aggregate table and seed-45 manuscript figures.

Experiment sizes are in `scripts/comparison_common.py`; TopoLS search settings
are in `scripts/run_topols.py`. TopoLS runs up to four cases concurrently,
with raw outputs and logs saved under `results/raw/`.

The comparison and generator environments remain visible at `.venv/` and
`benchmarks/.venv/`.
