"""Render saved q8/q16 BlockGraphs with TopoLS's upstream Matplotlib renderer.

Run python scripts/render_figures.py in the comparison environment.
Writes figures/*.pdf directly. No browser or network connection is needed.
"""
import math
import json
import subprocess
import warnings
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")  # Save images without opening interactive windows.
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator
from matplotlib.transforms import Bbox
from tqec import BlockGraph
from topols.export.visualize import visualize
from comparison_common import FAMILIES, FIGURE_QUBITS, FIGURE_SEED

ROOT = Path(__file__).resolve().parents[1]

# Upstream renderer and its metadata format:
# https://github.com/tqec/TopoLS/blob/e564d350a596cfea3227e09698733210e2e14dcf/src/topols/export/visualize.py
# https://github.com/tqec/TopoLS/blob/e564d350a596cfea3227e09698733210e2e14dcf/src/topols/export/bgraph.py
# Only adapt the saved graph to its input dictionaries. Geometry, face colours,
# camera and cube size follow the upstream renderer's defaults for both methods.
def render_family(name: str, temporal_limits: tuple[int, int]) -> None:
    """Render one circuit family using the global temporal scale."""
    rendered = []
    for tool in ("ours", "topols"):
        stem = f"{tool}-{name}"
        graph = BlockGraph.from_bgraph(
            ROOT / "results" / f"{stem}-seed{FIGURE_SEED}.bgraph")
        graph.validate()
        nodes: dict[tuple[int, int, int], dict[str, Any]] = {}
        for cube in graph.cubes:
            p = cube.position
            position = (p.x, p.y, p.z)
            port = None
            if cube.is_port:
                port = {"type": "input" if cube.label.startswith("input_") else "output"}
            nodes[position] = {
                "position": position,
                "tqec": None if cube.is_port else str(cube.kind),
                "other": port,
            }
        edges = {}
        for pipe in graph.pipes:
            a, b = pipe.u.position, pipe.v.position
            first, second = (a.x, a.y, a.z), (b.x, b.y, b.z)
            edges[(first, second)] = (first, second)
        # visualize() always calls show(). Suppress only the expected warning
        # from our noninteractive backend; save its figure at the final path.
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", message="FigureCanvasAgg is non-interactive.*")
            visualize(nodes, edges, stem)
        figure = plt.gcf()
        coordinate_limits = tuple(
            (min(position[axis] for position in nodes),
             max(position[axis] for position in nodes))
            for axis in range(3)
        )
        rendered.append((stem, figure, figure.axes[0], coordinate_limits))

    for stem, figure, ax, coordinate_limits in rendered:
        x_limits, y_limits, _ = coordinate_limits
        displayed_limits = (
            (x_limits[0] - 0.5, x_limits[1] + 0.5),
            (y_limits[0] - 0.5, y_limits[1] + 0.5),
            (temporal_limits[0] - 0.5, temporal_limits[1] + 0.5),
        )
        ax.set_xlim3d(displayed_limits[0])
        ax.set_ylim3d(displayed_limits[1])
        ax.set_zlim3d(displayed_limits[2])
        displayed_spans = tuple(
            upper - lower for lower, upper in displayed_limits)
        # Matplotlib keeps a 3D axes inside the figure's original square box.
        # Match the canvas to the tall coordinate box so the vector PDF does
        # not retain large empty margins on its left and right sides.
        figure_width = 18
        spatial_span = max(displayed_spans[:2])
        figure.set_size_inches(
            figure_width, figure_width * displayed_spans[2] / spatial_span)
        ax.set_position((0, 0, 1, 1))
        ax.set_box_aspect(displayed_spans)

        # Thin vector strokes are promoted to visible hairlines by PDF viewers
        # at small zoom levels and make dense diagrams appear nearly black.
        for collection in ax.collections:
            collection.set_edgecolor("none")
        max_span = max(upper - lower for lower, upper in displayed_limits)
        temporal_locator = MaxNLocator(
            nbins=5 if max_span <= 14 else 7, integer=True)
        spatial_ticks = []
        for lower, upper in coordinate_limits[:2]:
            step = max(1, math.ceil((upper - lower) / 3))
            spatial_ticks.append(list(range(lower, upper + 1, step)))
        lower, upper = displayed_limits[2]
        temporal_ticks = [
            tick for tick in temporal_locator.tick_values(lower, upper)
            if lower <= tick <= upper
        ]
        # The x-maximum and y-minimum labels share the lower-right 3D corner.
        ax.set_xticks(spatial_ticks[0][:-1])
        ax.set_yticks(spatial_ticks[1])
        ax.set_zticks(temporal_ticks)
        z_labels = ax.get_zticklabels()
        for label in (*ax.get_xticklabels(), *ax.get_yticklabels(), *z_labels):
            label.set_fontsize(3.3 * label.get_fontsize())
            label.set_clip_on(False)
        # Keep the larger z labels clear of the vertical axis line.
        ax.tick_params(axis="z", pad=18)
        for label in z_labels:
            label.set_horizontalalignment("left")
        destination = ROOT / "figures" / f"{stem}.pdf"
        uncropped = ROOT / "figures" / f".{stem}-uncropped.pdf"
        try:
            # Freeze the projected bounds after drawing: Axes3D's automatic
            # tight crop can omit the left pane in these tall projections.
            # https://matplotlib.org/stable/api/_as_gen/matplotlib.figure.Figure.savefig.html
            figure.canvas.draw()
            bounds = Bbox.union([
                ax.get_tightbbox(figure.canvas.get_renderer()),
                *(axis.pane.get_window_extent()
                  for axis in (ax.xaxis, ax.yaxis, ax.zaxis)),
            ]).transformed(figure.dpi_scale_trans.inverted()).padded(0.08)
            figure.savefig(
                uncropped,
                bbox_inches=bounds,
            )
            subprocess.run(
                [
                    "pdfcrop",
                    "--hires",
                    "--margins",
                    "12 12 8 3",  # Keep the slanted left pane clear of the PDF edge.
                    uncropped,
                    destination,
                ],
                check=True,
                stdout=subprocess.DEVNULL,
            )
        finally:
            uncropped.unlink(missing_ok=True)
        plt.close(figure)
        print(destination, flush=True)


def main() -> None:
    """Render the four representative geometries for each selected size."""
    # TopoLS defines each renderer node by position, tqec and other, which are
    # reconstructed from the corresponding BlockGraph fields. Node IDs are
    # opaque lookup keys, so coordinates are valid IDs when edge keys match.
    report = json.loads((ROOT / "circuit_seeds.json").read_text())
    for qubit_count in FIGURE_QUBITS:
        names = list(dict.fromkeys(
            row["benchmark"] for row in report["rows"]
            if row.get("qubit_count", 8) == qubit_count
            and row["seed"] == FIGURE_SEED and row["status"] == "passed"))
        if not names:
            continue
        if len(names) != len(FAMILIES):
            raise ValueError(f"Incomplete figure families for {qubit_count} qubits")
        temporal_extents = []
        for name in names:
            for tool in ("ours", "topols"):
                graph = BlockGraph.from_bgraph(
                    ROOT / "results" / f"{tool}-{name}-seed{FIGURE_SEED}.bgraph")
                z_coordinates = [cube.position.z for cube in graph.cubes]
                temporal_extents.append((min(z_coordinates), max(z_coordinates)))
        temporal_limits = (
            min(lower for lower, _ in temporal_extents),
            max(upper for _, upper in temporal_extents),
        )
        for name in names:
            render_family(name, temporal_limits)


if __name__ == "__main__":
    main()
