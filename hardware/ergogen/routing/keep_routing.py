#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = [
#     "typer>=0.12",
#     "rich>=13",
# ]
# ///
"""Keep PCB routing across Ergogen rebuilds.

Ergogen regenerates the whole .kicad_pcb, so tracks drawn in KiCad are lost on
every build. This tool saves the tracks, arcs and vias of a routed board to a
small JSON file (nets stored by name) and re-applies them to a freshly
generated board.

Examples:
  ./keep_routing.py save manual/shield-pcb.kicad_pcb \
      --baseline output/pcbs/shield-pcb.kicad_pcb --out routing/shield-pcb.routes.json
  ./keep_routing.py apply routing/shield-pcb.routes.json output/pcbs/shield-pcb.kicad_pcb \
      --out manual/shield-pcb.kicad_pcb
"""

from __future__ import annotations

import json
import logging
import math
import re
import uuid
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from typing import Annotated, Any

import typer
from rich.logging import RichHandler

log = logging.getLogger("keep-routing")
app = typer.Typer(add_completion=False, help=__doc__, no_args_is_help=True)

TRACK_KINDS = ("segment", "arc", "via")
ROUTES_VERSION = 1
# Stable namespace so re-applying the same routes yields the same uuids.
UUID_NS = uuid.UUID("6f0a4c1e-5d0b-4d2e-9a53-6b1f6f2d7c11")

_TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|\(|\)|[^\s()"]+')
_NET_DECL = re.compile(r'\(net\s+(\d+)\s+"((?:\\.|[^"\\])*)"\s*\)')


class Quoted(str):
    """A quoted S-expression string, to tell `(net "5")` from `(net 5)`."""


# ---------------------------------------------------------------------------
# S-expression helpers
# ---------------------------------------------------------------------------
def top_level_spans(text: str) -> Iterator[tuple[int, int]]:
    """Yield (start, end) of each direct child list of the root expression."""
    depth = 0
    start = 0
    for m in _TOKEN.finditer(text):
        tok = m.group()
        if tok == "(":
            depth += 1
            if depth == 2:
                start = m.start()
        elif tok == ")":
            if depth == 2:
                yield start, m.end()
            depth -= 1


def parse(text: str) -> list[Any]:
    """Parse one S-expression into nested lists of str / Quoted atoms."""
    stack: list[list[Any]] = [[]]
    for m in _TOKEN.finditer(text):
        tok = m.group()
        if tok == "(":
            stack.append([])
        elif tok == ")":
            done = stack.pop()
            stack[-1].append(done)
        elif tok[0] == '"':
            stack[-1].append(Quoted(json.loads(tok)))
        else:
            stack[-1].append(tok)
    return stack[0][0]


def child(node: list[Any], name: str) -> list[Any] | None:
    for item in node[1:]:
        if isinstance(item, list) and item and item[0] == name:
            return item
    return None


def flag(node: list[Any], name: str) -> bool:
    """True for a bare `name` atom or a `(name yes)` child."""
    if name in [i for i in node[1:] if isinstance(i, str)]:
        return True
    sub = child(node, name)
    return sub is not None and (len(sub) == 1 or sub[1] in ("yes", "true"))


def xy(node: list[Any] | None) -> list[float]:
    assert node is not None
    return [float(node[1]), float(node[2])]


# ---------------------------------------------------------------------------
# Board reading
# ---------------------------------------------------------------------------
def net_table(text: str) -> dict[int, str]:
    """Net number -> name, from `(net N "name")` (KiCad <= 9 / ergogen)."""
    return {int(n): json.loads(f'"{name}"') for n, name in _NET_DECL.findall(text)}


def net_names(text: str) -> set[str]:
    """Every net name used in a board, whichever format it is in."""
    names = set(net_table(text).values())
    names.update(json.loads(f'"{n}"') for n in re.findall(r'\(net\s+"((?:\\.|[^"\\])*)"\s*\)', text))
    return names


def read_tracks(text: str) -> list[dict[str, Any]]:
    """Extract top-level segments, arcs and vias as plain dicts."""
    nets = net_table(text)
    tracks: list[dict[str, Any]] = []
    for start, end in top_level_spans(text):
        head = text[start + 1 : start + 9].split(None, 1)[0].rstrip("(")
        if head not in TRACK_KINDS:
            continue
        node = parse(text[start:end])
        net_node = child(node, "net")
        if net_node is None:
            net = ""
        elif isinstance(net_node[1], Quoted):
            net = str(net_node[1])
        else:
            net = nets.get(int(net_node[1]), "")
        track: dict[str, Any] = {"type": head, "net": net}
        if flag(node, "locked"):
            track["locked"] = True
        if head == "via":
            track["at"] = xy(child(node, "at"))
            track["size"] = float(child(node, "size")[1])  # type: ignore[index]
            track["drill"] = float(child(node, "drill")[1])  # type: ignore[index]
            track["layers"] = [str(layer) for layer in child(node, "layers")[1:]]  # type: ignore[index]
            via_type = child(node, "type")
            kinds = [i for i in node[1:] if i in ("blind", "micro")]
            if via_type is not None:
                kinds.append(via_type[1])
            if kinds:
                track["via_type"] = kinds[0]
            if flag(node, "free"):
                track["free"] = True
        else:
            track["start"] = xy(child(node, "start"))
            track["end"] = xy(child(node, "end"))
            if head == "arc":
                track["mid"] = xy(child(node, "mid"))
            track["width"] = float(child(node, "width")[1])  # type: ignore[index]
            track["layer"] = str(child(node, "layer")[1])  # type: ignore[index]
        tracks.append(track)
    return tracks


def _pt(p: list[float]) -> tuple[float, float]:
    # 1 um grid: ergogen prints floats like 108.15749999999998.
    return (round(p[0], 3) + 0.0, round(p[1], 3) + 0.0)


def geometry_key(t: dict[str, Any]) -> tuple[Any, ...]:
    """Identity of a track by where it is, ignoring net, width and direction."""
    if t["type"] == "via":
        return ("via", _pt(t["at"]), tuple(sorted(t["layers"])))
    ends = tuple(sorted((_pt(t["start"]), _pt(t["end"]))))
    mid = _pt(t["mid"]) if t["type"] == "arc" else None
    return (t["type"], t["layer"], ends, mid)


def _dist(p: tuple[float, float], a: list[float], b: list[float]) -> float:
    """Distance from point p to the segment a-b."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    length2 = dx * dx + dy * dy
    u = 0.0 if length2 == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / length2))
    return math.hypot(p[0] - (a[0] + u * dx), p[1] - (a[1] + u * dy))


def lies_on(t: dict[str, Any], baseline: list[dict[str, Any]], tolerance: float) -> bool:
    """True if segment t runs along baseline segments of the same layer.

    KiCad and Freerouting merge, split and nudge the tracks a footprint draws,
    so an exact geometry match misses most of them.
    """
    if t["type"] != "segment":
        return False
    same_layer = [b for b in baseline if b["type"] == "segment" and b["layer"] == t["layer"]]
    (x0, y0), (x1, y1) = t["start"], t["end"]
    samples = [(x0 + (x1 - x0) * i / 4, y0 + (y1 - y0) * i / 4) for i in range(5)]
    return all(any(_dist(p, b["start"], b["end"]) <= tolerance for b in same_layer) for p in samples)


def sort_key(t: dict[str, Any]) -> tuple[Any, ...]:
    return (t["net"], t["type"], t.get("layer", ""), json.dumps(geometry_key(t)))


# ---------------------------------------------------------------------------
# Routes file
# ---------------------------------------------------------------------------
def write_routes(path: Path, tracks: list[dict[str, Any]], source: str) -> None:
    """One track per line, sorted, so routing changes diff cleanly in git."""
    lines = ",\n".join("    " + json.dumps(t, sort_keys=True) for t in sorted(tracks, key=sort_key))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "{\n"
        f'  "version": {ROUTES_VERSION},\n'
        f'  "source": {json.dumps(source)},\n'
        '  "tracks": [\n'
        f"{lines}\n"
        "  ]\n"
        "}\n"
    )


def load_routes(path: Path) -> list[dict[str, Any]]:
    """Read routes from a routes JSON file, or straight from a routed board."""
    if path.suffix == ".kicad_pcb":
        return read_tracks(path.read_text())
    data = json.loads(path.read_text())
    if data.get("version") != ROUTES_VERSION:
        raise typer.BadParameter(f"{path}: unsupported routes version {data.get('version')!r}")
    return data["tracks"]


# ---------------------------------------------------------------------------
# Board writing
# ---------------------------------------------------------------------------
def num(v: float) -> str:
    return f"{v:.6f}".rstrip("0").rstrip(".") or "0"


def q(s: str) -> str:
    return json.dumps(s, ensure_ascii=False)


def emit(t: dict[str, Any], net_ref: str) -> str:
    """Render a track in the syntax shared by KiCad 8, 9 and 10."""
    uid = uuid.uuid5(UUID_NS, json.dumps([geometry_key(t), t["net"]]))
    tail = f"(net {net_ref}){' (locked yes)' if t.get('locked') else ''} (uuid {q(str(uid))}))"
    if t["type"] == "via":
        kind = f" {t['via_type']}" if t.get("via_type") else ""
        layers = " ".join(q(layer) for layer in t["layers"])
        free = " (free yes)" if t.get("free") else ""
        return (
            f"  (via{kind} (at {num(t['at'][0])} {num(t['at'][1])}) (size {num(t['size'])}) "
            f"(drill {num(t['drill'])}) (layers {layers}){free} {tail}"
        )
    mid = f" (mid {num(t['mid'][0])} {num(t['mid'][1])})" if t["type"] == "arc" else ""
    return (
        f"  ({t['type']} (start {num(t['start'][0])} {num(t['start'][1])}){mid} "
        f"(end {num(t['end'][0])} {num(t['end'][1])}) (width {num(t['width'])}) "
        f"(layer {q(t['layer'])}) {tail}"
    )


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------
def setup_logging(verbose: bool) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(message)s",
        handlers=[RichHandler(show_time=False, show_path=False, markup=False)],
    )


def describe(tracks: list[dict[str, Any]]) -> str:
    kinds = Counter(t["type"] for t in tracks)
    return ", ".join(f"{kinds.get(k, 0)} {k}s" for k in TRACK_KINDS)


@app.command()
def save(
    board: Annotated[Path, typer.Argument(help="Routed .kicad_pcb to read tracks from.")],
    out: Annotated[Path, typer.Option(help="Routes JSON file to write.")],
    baseline: Annotated[
        Path | None,
        typer.Option(
            help="Unrouted Ergogen board the routed one was made from. Tracks already in it "
            "(drawn by footprints) are left out, since Ergogen regenerates them.",
        ),
    ] = None,
    tolerance: Annotated[
        float,
        typer.Option(help="How far (mm) a track may stray from a baseline track and still count as it."),
    ] = 0.2,
    verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False,
) -> None:
    """Save the tracks, arcs and vias of a routed board to a routes file."""
    setup_logging(verbose)
    tracks = read_tracks(board.read_text())
    log.info("%s: %s", board, describe(tracks))
    if baseline is not None and baseline.exists():
        base = read_tracks(baseline.read_text())
        generated = {geometry_key(t) for t in base}
        kept = [t for t in tracks if geometry_key(t) not in generated and not lies_on(t, base, tolerance)]
        log.info("left out %d tracks that %s already generates", len(tracks) - len(kept), baseline)
        tracks = kept
    elif baseline is not None:
        log.warning("baseline %s not found; footprint-drawn tracks are saved too", baseline)
    if not tracks:
        log.error("no tracks to save; %s left untouched", out)
        raise typer.Exit(1)
    write_routes(out, tracks, board.name)
    log.info("saved %s to %s", describe(tracks), out)


@app.command()
def apply(
    routes: Annotated[Path, typer.Argument(help="Routes JSON file (or a routed .kicad_pcb).")],
    board: Annotated[Path, typer.Argument(help="Freshly generated, unrouted .kicad_pcb.")],
    out: Annotated[Path, typer.Option(help="Where to write the routed board.")],
    strict: Annotated[bool, typer.Option("--strict", help="Exit 1 if any track had to be dropped.")] = False,
    verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False,
) -> None:
    """Re-apply saved routes to a freshly generated board."""
    setup_logging(verbose)
    tracks = load_routes(routes)
    text = board.read_text()
    table = {name: n for n, name in net_table(text).items()}
    known = net_names(text) | {""}
    by_number = bool(table)  # ergogen / KiCad <= 9 reference nets by number
    present = {geometry_key(t) for t in read_tracks(text)}

    lines: list[str] = []
    dropped: Counter[str] = Counter()
    duplicates = 0
    for t in sorted(tracks, key=sort_key):
        key = geometry_key(t)
        if key in present:
            duplicates += 1
            continue
        if t["net"] not in known:
            dropped[t["net"]] += 1
            continue
        present.add(key)
        net_ref = str(table.get(t["net"], 0)) if by_number else q(t["net"])
        lines.append(emit(t, net_ref))

    body = text.rstrip()
    if not body.endswith(")"):
        raise typer.BadParameter(f"{board} does not look like a .kicad_pcb file")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(body[:-1].rstrip() + "\n\n" + "\n".join(lines) + "\n)\n")

    log.info("applied %d of %d tracks to %s", len(lines), len(tracks), out)
    if duplicates:
        log.info("skipped %d tracks the board already has", duplicates)
    for net, count in sorted(dropped.items()):
        log.warning("dropped %d tracks: net %r no longer exists", count, net)
    log.info("tracks keep their saved coordinates: run DRC and fix whatever moved in KiCad")
    if strict and dropped:
        raise typer.Exit(1)


if __name__ == "__main__":
    app()
