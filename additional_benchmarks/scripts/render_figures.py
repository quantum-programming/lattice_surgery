"""Render the four saved BlockGraphs with TopoLS's upstream Matplotlib renderer.

Run python scripts/render_figures.py in the comparison environment.
Writes figures/*.pdf directly. No browser or network connection is needed.
"""
from pathlib import Path
from typing import Any
import warnings

import matplotlib
matplotlib.use("Agg")  # Save images without opening interactive windows.
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator
from tqec import BlockGraph
from topols.export.visualize import visualize

ROOT = Path(__file__).resolve().parents[1]
FIGURE_SEED = 45

# Upstream renderer and its metadata format:
# https://github.com/tqec/TopoLS/blob/e564d350a596cfea3227e09698733210e2e14dcf/src/topols/export/visualize.py
# https://github.com/tqec/TopoLS/blob/e564d350a596cfea3227e09698733210e2e14dcf/src/topols/export/bgraph.py
# Only adapt the saved graph to its input dictionaries. Geometry, face colours,
# camera and cube size follow the upstream renderer's defaults for both methods.
# TopoLS defines each renderer node by position, tqec and other, which are
# reconstructed below from the corresponding BlockGraph fields. Node IDs are
# opaque lookup keys, so coordinates are valid IDs when the edge keys match.
for name in ("mqt_max_parallel", "mqt_min_parallel"):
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
        ax = plt.gcf().axes[0]
        # Thin vector strokes are promoted to visible hairlines by PDF viewers
        # at small zoom levels and make dense diagrams appear nearly black.
        for collection in ax.collections:
            collection.set_edgecolor("none")
        axis_limits = (ax.get_xlim3d(), ax.get_ylim3d(), ax.get_zlim3d())
        max_span = max(upper - lower for lower, upper in axis_limits)
        locator = MaxNLocator(nbins=5 if max_span <= 14 else 7, integer=True)
        axis_ticks = []
        for lower, upper in axis_limits:
            axis_ticks.append([
                tick for tick in locator.tick_values(lower, upper)
                if lower <= tick <= upper
            ])
        # The x-maximum and y-minimum labels share the lower-right 3D corner.
        ax.set_xticks(axis_ticks[0][:-1])
        ax.set_yticks(axis_ticks[1])
        ax.set_zticks(axis_ticks[2])
        for label in (*ax.get_xticklabels(), *ax.get_yticklabels(), *ax.get_zticklabels()):
            label.set_fontsize(3 * label.get_fontsize())
        ax.tick_params(axis="z", pad=10)
        destination = ROOT / "figures" / f"{stem}.pdf"
        plt.gcf().savefig(destination, bbox_inches="tight", pad_inches=0.02)
        plt.close("all")
        print(destination, flush=True)
