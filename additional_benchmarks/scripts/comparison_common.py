"""Shared configuration and validation for the TopoLS comparison."""
import hashlib
import subprocess
from pathlib import Path

from qiskit import qasm2  # type: ignore[import-untyped]

ROOT = Path(__file__).resolve().parents[1]
FAMILIES = ("mqt_max_parallel", "mqt_min_parallel")
SEEDS = tuple(range(41, 49))
FIGURE_SEED = 45
# (qubits, CNOTs, TopoLS qubits per row). Matched planes are 7, 9, 13 square.
EXPERIMENTS = ((8, 32, 3), (16, 64, 4), (32, 128, 6))
FIGURE_QUBITS = (8, 16)


def benchmark_name(family: str, qubit_count: int, cnot_count: int) -> str:
    # Preserve the names of the existing eight-qubit artifacts.
    return family if (qubit_count, cnot_count) == (8, 32) else (
        f"{family}-q{qubit_count}-g{cnot_count}")


def get_commit_id(path: Path) -> str:
    result = subprocess.run(
        ["git", "-C", str(path),
         "rev-parse", "HEAD"], capture_output=True, text=True, check=True)
    return result.stdout.strip()


def check_circuit(path: Path, qubit_count: int = 8, cnot_count: int = 32):
    circuit = qasm2.load(path)
    circuit.name = path.stem
    if (circuit.num_qubits != qubit_count or circuit.size() != cnot_count
            or set(circuit.count_ops()) != {"cx"}):
        raise ValueError(f"Expected {qubit_count} qubits and {cnot_count} CNOTs: {path}")
    used = {circuit.find_bit(qubit).index
            for instruction in circuit.data for qubit in instruction.qubits}
    if used != set(range(qubit_count)):
        raise ValueError(f"Expected all {qubit_count} qubits to be used: {path}")
    return circuit


def source_hash() -> str:
    digest = hashlib.sha256()
    for path in sorted((ROOT.parent / "src" / "cpp").rglob("*.hpp")):
        digest.update(path.relative_to(ROOT.parent).as_posix().encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()
