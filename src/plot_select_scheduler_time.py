import csv
import subprocess
from itertools import product
from pathlib import Path
from statistics import mean, stdev
from tempfile import TemporaryDirectory

REPEATS = 2
SELECTS = [0]

# REPEATS = 10
# SELECTS = list(range(7))

LAYOUTS = (("outer", 0), ("inner", 2))
BODIES = (("two", ""), ("multi", "_multi"))
ROOT = Path(__file__).resolve().parents[1]


def main():
    output = ROOT / "out/table/select_wall_clock.csv"
    output.parent.mkdir(parents=True, exist_ok=True)
    samples = []

    with TemporaryDirectory(dir=output.parent) as directory:
        executable = Path(directory) / "measure_select_scheduler"
        subprocess.run(
            [
                "g++",
                "-std=c++17",
                "-O3",
                "-march=native",
                "-mtune=native",
                str(ROOT / "src/cpp/measure_select_scheduler.cpp"),
                "-o",
                str(executable),
            ],
            check=True,
        )

        for select, (factory, tau) in product(SELECTS, LAYOUTS):
            circuit = f"result_SELECT_10_Heisenberg2D_cylinder_0.5_0.5_{select}"
            label = f"SELECT {select} {factory}"
            times = {"two": [], "multi": []}
            for repeat in range(1, REPEATS + 1):
                # Alternate which body is measured first.
                order = BODIES if repeat % 2 else BODIES[::-1]
                for body, suffix in order:
                    path = ROOT / "data/circuit" / f"{circuit}{suffix}.in"
                    result = subprocess.check_output(
                        [str(executable), str(path), factory, str(tau)],
                        text=True,
                    )
                    seconds = float(result)
                    times[body].append(seconds)
                    samples.append(
                        dict(
                            circuit=circuit,
                            select=select,
                            factory=factory,
                            msf_prep_time=tau,
                            routing_option="Yes_Kink",
                            body=body,
                            repeat=repeat,
                            jobs=1,
                            sweep_seconds=seconds,
                        )
                    )

            averages = {body: mean(values) for body, values in times.items()}
            for body, values in times.items():
                sd = f"{stdev(values):.4f}" if len(values) > 1 else "-"
                print(f"{label} {body}  mean {averages[body]:.4f} s  sample SD {sd} s")
            print(
                f"{label} multi/two  {averages['multi'] / averages['two']:.4f}",
                flush=True,
            )

        pending_csv = Path(directory) / output.name
        with pending_csv.open("w", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=list(samples[0]))
            writer.writeheader()
            writer.writerows(samples)
        pending_csv.replace(output)


if __name__ == "__main__":
    main()
