#!/usr/bin/env python3
"""Mirror an ASCII STL across the X axis (negate X coordinates).

A reflection flips handedness, so each facet's vertex order is reversed and
the X component of its normal negated; otherwise the mirrored mesh would be
inside-out (inward-facing normals, negative volume).

Usage: mirror_stl_x.py <input.stl> <output.stl>
       mirror_stl_x.py --self-check
"""
import sys


def _negate_x(line: str, index: int) -> str:
    parts = line.split()
    parts[index] = str(-float(parts[index]))
    return " ".join(parts) + "\n"


def mirror(lines: list[str]) -> list[str]:
    out, vertices = [], []
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("facet normal "):
            out.append(_negate_x(line, 2))
        elif stripped.startswith("vertex "):
            vertices.append(_negate_x(line, 1))
        else:
            if stripped.startswith("endloop"):
                out.extend(reversed(vertices))
                vertices = []
            out.append(line)
    return out


def self_check():
    facet = [
        "facet normal 1.0 0.0 0.0\n",
        "outer loop\n",
        "vertex 1.0 0.0 0.0\n",
        "vertex 1.0 2.0 0.0\n",
        "vertex 1.0 0.0 3.0\n",
        "endloop\n",
        "endfacet\n",
    ]
    assert mirror(facet) == [
        "facet normal -1.0 0.0 0.0\n",
        "outer loop\n",
        "vertex -1.0 0.0 3.0\n",
        "vertex -1.0 2.0 0.0\n",
        "vertex -1.0 0.0 0.0\n",
        "endloop\n",
        "endfacet\n",
    ], mirror(facet)
    assert mirror(mirror(facet)) == facet
    print("mirror_stl_x self-check ok")


def main():
    if sys.argv[1:] == ["--self-check"]:
        return self_check()
    if len(sys.argv) != 3:
        print(f"Usage: {sys.argv[0]} <input.stl> <output.stl> | --self-check", file=sys.stderr)
        sys.exit(1)

    with open(sys.argv[1]) as f:
        lines = f.readlines()

    with open(sys.argv[2], "w") as f:
        f.writelines(mirror(lines))

    print(f"mirrored {sys.argv[1]} -> {sys.argv[2]}")

if __name__ == "__main__":
    main()
