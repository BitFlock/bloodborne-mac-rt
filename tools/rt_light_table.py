#!/usr/bin/env python3
"""Finds the game's light shaders and where each keeps its lights, for ray-traced shadows
(runtime/gpu/shim/bbnr_rt_lights.inc).

The deferred local lights rebuild the view position of the pixel
from a camera buffer (rows 0..15, applied to the quad's NDC and the depth) and subtract it from a
light position in a light buffer:

    d.x = (-view.x) * (1/w) + light[b + 0]       (and y, z with b + 1, b + 2)

This decompiles each fragment shader (spirv-cross), finds every such term, follows view.* back to
the camera row it came from (row 0 x, row 4 y, row 8 z; through the shaders' bit casts and
branch assignments) and groups three consecutive indices x, y, z into a light at b. A light
record is: position b..b+2, a range value at b+3, colour b+4..b+6 (both must be read). The range
value's use gives the falloff:

    0  smooth:         (1 - sqrt(clamp(k * d², 0, 1)))²     k = 1/R²
    1  inverse square: max(0, 1/d² - k)                      k = 1/R²
    2  range:          k = R (spot lights: 1/k and 1/k² appear)

and a spot light has its 4x4 light projection at b + 16 (rows x, y, front, w applied to the view
position). Buffer N in the shader (ssbo_N) is the stage's buffer N - 1.

    python3 tools/rt_light_table.py SPV_DIR [SPV_DIR...] \
        --out runtime/gpu/shim/bbnr_rt_lights.inc [--json light-shaders.json]

SPV files are named <hash>.spv or 0x<hash>_<n>.spv: a run with BBNR_DUMP_SPIRV=<dir> writes each
fragment program it translates there.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SPIRV_CROSS = Path(__file__).resolve().parents[1] / "runtime/deps/macos-arm64/bin/spirv-cross"

ASSIGN = re.compile(r"^\s*(?:(?:float|uint|int|bool|u?vec[234]|ivec[234])\s+)?(_\d+)\s*=\s*(.*);\s*$")
DATA = r"uintBitsToFloat\(ssbo_(\d+)_1\.data\[(\d+)u\]\)"
ROW = re.compile(r"^\(" + DATA + r" \* fs_in_attr0\.x\)")
TERM = re.compile(r"\(\(-(?:uintBitsToFloat\()?(_\d+)\)?\) \* _\d+\) \+ " + DATA)
WRAP = re.compile(r"^(?:floatBitsToUint|uintBitsToFloat)\((_\d+)\)$")


def decompile(path: Path) -> str | None:
    # Shaders that discard (demote to helper) decompile only as Vulkan GLSL.
    for extra in ([], ["--vulkan-semantics"]):
        try:
            out = subprocess.run([str(SPIRV_CROSS), "--version", "450", "--no-es", *extra, str(path)],
                                 capture_output=True, text=True, timeout=120)
        except subprocess.TimeoutExpired:
            return None
        if out.returncode == 0:
            return out.stdout
    return None


def program_hash(path: Path) -> int:
    name = path.stem
    if name.startswith("0x"):
        name = name[2:].split("_")[0]
    return int(name, 16)


def analyse(text: str) -> dict | None:
    if "frag_color" not in text or "fs_in_attr0.x" not in text:
        return None
    assigns = defaultdict(list)
    for line in text.splitlines():
        m = ASSIGN.match(line)
        if m:
            assigns[m.group(1)].append(m.group(2))

    rows: dict[str, tuple[int, int] | None] = {}

    def row_of(var: str, depth: int = 0):
        if var in rows:
            return rows[var]
        rows[var] = None
        if depth > 8:
            return None
        found = None
        for expr in assigns.get(var, []):
            m = ROW.match(expr)
            if m and int(m.group(2)) in (0, 4, 8):
                found = (int(m.group(1)), int(m.group(2)) // 4)
                break
            w = WRAP.match(expr)
            if w:
                r = row_of(w.group(1), depth + 1)
                if r:
                    found = r
                    break
        rows[var] = found
        return found

    comps = defaultdict(dict)  # buffer -> index -> (axis, camera buffer)
    for exprs in assigns.values():
        for expr in exprs:
            for m in TERM.finditer(expr):
                r = row_of(m.group(1))
                if r:
                    comps[int(m.group(2))][int(m.group(3))] = (r[1], r[0])
    lights, cameras = [], set()
    for buf, idx in comps.items():
        for b in sorted(idx):
            if idx.get(b, (None,))[0] != 0 or idx.get(b + 1, (None,))[0] != 1 or \
                    idx.get(b + 2, (None,))[0] != 2:
                continue
            ref = lambda i: f"ssbo_{buf}_1.data[{i}u]"
            if ref(b + 3) not in text or not all(ref(b + i) in text for i in (4, 5, 6)):
                continue
            k = f"uintBitsToFloat({ref(b + 3)})"
            names = [k] + [v for v, es in assigns.items() if k in es]
            uses = [e for es in assigns.values() for e in es if any(n in e for n in names)]
            joined = "\n".join(uses)
            if any(re.search(r"1\.0 / " + re.escape(n) + r"\b", joined) or
                   re.search(re.escape(n) + r" \* " + re.escape(n), joined) for n in names):
                model = 2
            elif any(re.search(r"max\(0\.0, \(1\.0 / _\d+\) - " + re.escape(n), joined) for n in names):
                model = 1
            else:
                model = 0
            spot = b + 16 if all(f"{ref(b + 16 + i)}) * " in text for i in (0, 4, 12)) and \
                model == 2 else -1
            cameras.add(idx[b][1])
            lights.append({"buffer": buf - 1, "base": b, "model": model, "spot": spot})
    if not lights or len(cameras) != 1:
        return None
    lights.sort(key=lambda l: (l["buffer"], l["base"]))
    # Shadow-map centres repeat the position pattern without a range and colour: dropped above.
    shadowed = "max(0.001" in text
    return {"camera": cameras.pop() - 1, "lights": lights, "shadow_map": shadowed}


SET_ID = re.compile(r"^uint\(int\(255\.0 \* _\d+\.w\)\)$")
SET_BASE = re.compile(r"^(_\d+) \* 72u$")


def analyse_directional(text: str) -> dict | None:
    """A directional light shader (the moon or sun): a per-pixel light-set id (255 * a G-buffer
    alpha) times 72 floats indexes the light-set buffer; light 1's direction is float4 0 of the
    set, its colour 4, the shadow-mask factors 17."""
    if "frag_color" not in text or "* 72u" not in text:
        return None
    assigns = defaultdict(list)
    for line in text.splitlines():
        m = ASSIGN.match(line)
        if m:
            assigns[m.group(1)].append(m.group(2))
    for var, exprs in assigns.items():
        for e in exprs:
            m = SET_BASE.match(e)
            if not m or not any(SET_ID.match(x) for x in assigns.get(m.group(1), [])):
                continue
            b = re.search(r"ssbo_(\d+)_\d+\.data\[" + var + r"\]", text)
            if b:
                return {"sets": int(b.group(1)) - 1}
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("dirs", nargs="+", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--json", type=Path)
    args = parser.parse_args()
    files = {}
    for d in args.dirs:
        for p in sorted(d.glob("*.spv")):
            files.setdefault(program_hash(p), p)
    print(f"{len(files)} programs", file=sys.stderr)

    def work(item):
        h, p = item
        text = decompile(p)
        return h, (analyse(text) if text else None), (analyse_directional(text) if text else None), \
            text is not None

    table, directional, decompiled = {}, {}, 0
    with ThreadPoolExecutor(12) as pool:
        for h, result, dresult, ok in pool.map(work, files.items()):
            decompiled += ok
            if result:
                table[h] = result
            if dresult:
                directional[h] = dresult
    print(f"{len(directional)} directional light shaders (light-set buffer: "
          f"{sorted(set(d['sets'] for d in directional.values()))})", file=sys.stderr)
    per = defaultdict(int)
    models = defaultdict(int)
    for r in table.values():
        per[len(r["lights"])] += 1
        for l in r["lights"]:
            models[("smooth", "inverse square", "range")[l["model"]] + (" spot" if l["spot"] >= 0 else "")] += 1
    print(f"{decompiled} decompiled; {len(table)} light shaders; lights per shader "
          f"{dict(sorted(per.items()))}; light kinds {dict(models)}; "
          f"{sum(r['shadow_map'] for r in table.values())} with a shadow map", file=sys.stderr)
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps({f"{h:016x}": r for h, r in sorted(table.items())}, indent=1))
        args.json.with_name(args.json.stem + "-directional.json").write_text(
            json.dumps({f"{h:016x}": r for h, r in sorted(directional.items())}, indent=1))
    if args.out:
        lines = ["// Generated by tools/rt_light_table.py from the game's fragment shaders: per light",
                 "// shader (pixel shader program hash), the stage buffer of the camera rows, then each",
                 "// light's stage buffer, float index of its record (position, range value, colour),",
                 "// falloff model (0 smooth, 1 inverse square, 2 range) and spot matrix index (-1: none),",
                 "// after the light count and whether the shader samples a shadow map.",
                 "// clang-format off"]
        for h, r in sorted(table.items()):
            if len(r["lights"]) > 16:
                raise SystemExit(f"{h:016x}: {len(r['lights'])} lights (the runtime keeps 16 per shader)")
            ls = ", ".join("{%d, %d, %d, %d}" % (l["buffer"], l["base"], l["model"], l["spot"])
                           for l in r["lights"])
            lines.append("{0x%016xull, %d, %d, %d, {%s}}," % (h, r["camera"], len(r["lights"]),
                                                         int(r["shadow_map"]), ls))
        lines.append("// clang-format on")
        args.out.write_text("\n".join(lines) + "\n")
        dirs = ["// Generated by tools/rt_light_table.py: the game's directional light shaders (pixel",
                "// shader program hash) and the stage buffer of their light sets (72 floats a set).",
                "// clang-format off"]
        dirs += ["{0x%016xull, %d}," % (h, d["sets"]) for h, d in sorted(directional.items())]
        dirs.append("// clang-format on")
        args.out.with_name("bbnr_rt_dirlights.inc").write_text("\n".join(dirs) + "\n")
        print(f"wrote {args.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
