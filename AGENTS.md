# AGENTS.md

Notes for coding agents working on this repository. Read this before changing a patch.

## What this repository is

A patch series for [bloodborne-runtime](https://github.com/bloodborne-native/bloodborne-runtime)
at commit `c61d264` (the runtime bloodborne-mac v0.10.3 ships). Nothing here is runnable on its
own: `scripts/setup.sh` clones the runtime into `runtime/` (git-ignored), applies every patch in
`patches/` in order and runs the runtime's `build.sh`. It records applied patches in
`runtime/.git/bb-mac-rt-patches`, so a second run applies only new ones.

- `0001-metal-ray-tracing.patch` is the upstream ray tracing patch (kairess). It adds most of the
  code, mainly `gpu/shim/bbnr_rt.mm`.
- `0002`–`0017` are this fork's fixes and additions. They touch only five files:
  `gpu/shim/bbnr_rt.mm`, `gpu/shim/bbnr_rt.h`,
  `gpu/shadps4/video_core/renderer_vulkan/vk_rasterizer.cpp`,
  `gpu/shadps4/video_core/renderer_metal/mtl_vk_layer.mm`,
  `gpu/shadps4/video_core/renderer_vulkan/vk_temporal_upscaler.cpp`.
- `tools/rt_light_table.py` finds the game's light shaders (the light layouts in
  `bbnr_rt_lights.inc`).

## Conventions

- Patch numbers have no gaps and give the apply order. A new patch takes the next number. A
  patch that is no longer wanted is removed and the later ones are renumbered.
- One patch per topic (changes tested together go together, e.g. the BLAS cache rules ported from
  bloodborne-pc-path-tracing), each behaviour behind its own `BB_RT_*` switch so it can be turned
  off without dropping the patch. A patch still unreleased may be amended while its topic is
  open.
- One commit per patch, with Conventional Commits: `feat(rt): …`, `fix(rt): …`,
  `perf(rt): …`, `fix(upscaler): …`, `build(setup): …`, `docs(readme): …`. The body says what
  was wrong or what the patch adds, in a few sentences.
- Every new setting goes into the README's settings table with its default.
- Keep `README.md` short: lists of fixes and additions, and the settings table.

## Making or changing a patch

Write patches in a scratch clone, so `runtime/` stays exactly the applied series:

```bash
REPO=$PWD                                 # this repository
git clone -q --shared runtime "$TMPDIR/rt"
cd "$TMPDIR/rt" && git checkout -q c61d264
for p in "$REPO"/patches/*.patch; do git apply "$p" || echo "FAIL $p"; done
git add -A && git commit -qm series      # the base for a new patch
# edit, then:
git diff > "$REPO"/patches/00NN-name.patch
```

To change an existing patch in the middle of the series, apply the patches before it, commit,
apply it, edit, take the diff, then check that every later patch still applies on top.

Build and install from the repository root. `scripts/setup.sh` applies new patches to
`runtime/` and builds. After a patch earlier in the series changed, reset `runtime/` first
(`git -C runtime checkout -- . && git -C runtime clean -fd && rm runtime/.git/bb-mac-rt-patches`;
ignored files such as the build output and `bbport.ini` stay).

```bash
scripts/setup.sh
cp runtime/out/gpu/libbbgpu.dylib /Applications/Bloodborne-RT.app/Contents/Frameworks/
codesign --force --deep --sign - /Applications/Bloodborne-RT.app
```

The user's shell is fish: commands for the user to run go in fish syntax.

## How the ray tracing is structured (`bbnr_rt.mm`)

- **Two entry points.** `EndLights` hooks the game's light pass, at any resolution and preset:
  light culling, lamp shadows, moon shadows, reflections, and the composite (`rt_lcomp`).
  `Encode` (from `RunRayTracing`, the upscaler) runs GI, fog shafts, auto exposure, the denoiser
  inputs and the 300-frame stats, but **only** on the native path: 1920×1080 output, Native AA,
  MetalFX. `BuildScene` (BLAS/TLAS) runs from whichever comes first in the frame.
- **`BB_RT_LOOK`.** 1 (default): the patch draws the lights itself (direct mode, inverse
  square, fills removed, `BB_RT_DL_*` settings, reach `BB_RT_DL_RANGE` = 3× the game's range).
  0: the game's own lighting with RT shadows on top. The patch only darkens the game's light by
  its shadow, and adds or removes a light's extra share through `GpuLight::lamp.x` (raise ×
  flicker).
- **Light classes** (`LightKind`): 0 a real source, 1 a fill (no shadow rays in direct mode),
  2 the light following the hunter. Game light models: 0 smooth, 1 inverse square (the game's
  lamps and candles), 2 range/spot.
- **Lamps** (`LanternScale`): flame-coloured lights are tracked across frames (match within 1 m
  and 25 % colour sum). A warm hue, the lamp model or a latched flicker makes an emitter. Lights
  within 2 m of a still emitter belong to its fixture. A light that moved over 0.5 m (or is
  within 1 m of such a track, seen in the last 2 s) is carried. The floor
  (`BB_RT_FILL_LAMP_MIN`) raises emitters and fixture lights. `FlameEffects` adds flicker, sway,
  big-fire gain and fire lift, once per track per frame.
- **Checkpoint lamp**: a lamp-model light (3–8 m) with a small cool glow light (≤ 3 m, bluer
  than red) within 0.8 m, or a blue-white lamp-model light. Once found, it is remembered by
  world position for the session and its gain fades in. Lamp colours differ by area; the glow
  enters the light lists only near the lamp.

## GPU lifetime rules (the hangs were all here)

- The runtime's command buffers use **unretained references**: Metal does not keep a resource
  alive for queued work. Never drop a GPU object that queued work may use. Replace through
  `Bury(s, old)` (kept `KeepFrames` = 16 frames), or keep it.
- Textures sized by the light run go through `Sized(...)`, one set per size. A frame can have
  light runs of different sizes (a water mirror's second scene pass runs at half size).
- Ring slots are rewritten `Ring` (8) frames later without waiting for the GPU. The CPU may run
  up to 4 frames ahead (`ObjectMotion::FrameSlots`), so `Ring` must stay above that.
- Metal's command queue holds `BB_METAL_QUEUE_DEPTH` (1024) command buffers. Every
  `scheduler.CommandBuffer()` in direct mode takes one, and none is freed until the frame is
  submitted, so do not open one per draw.

## Debugging

- Log: `~/Library/Application Support/bloodborne_mac/logs/last.log`, read it there (older runs
  sit next to it, named by date). The user runs the game. Settings go in the launcher's "Extra
  environment variables" field (`NAME=value` separated by spaces). The launcher drops `rt_*`
  keys from `bbport.ini`.
- `BB_RT_LIGHT_DUMP=<s> BB_RT_LIGHT_DUMP_GAP=<s> BB_RT_LIGHT_DUMP_COUNT=<n>
  BB_RT_LIGHT_DUMP_NEAR=<m>` lists the lights near the **camera** (it hangs behind the hunter:
  use 10 m, not 4), from `<s>` seconds after a level loads. World coordinates are not stable
  across loads, so positions cannot identify a lamp between sessions.
- `BB_RT_DEBUG=7` draws a disc at every light, `6` the visible share, `14` local lights, `18`
  light classes.
- A hang: the log has a `GPU watchdog` line ("threads are waiting for each other": CPU side;
  "the GPU is stuck": GPU side). Sample the game process with
  `sample $(pgrep -x bb-probe) 10 -file "$TMPDIR/bb-sample.txt"` while it hangs (the launcher
  is a separate process).
- `MTL_DEBUG_LAYER=1 MTL_DEBUG_LAYER_ERROR_MODE=nslog MTL_DEBUG_LAYER_WARNING_MODE=ignore`
  reports invalid Metal use, including "being destroyed while still required" for lifetime
  bugs. `MTL_SHADER_VALIDATION=1` changes the timing enough to hide races.
- Bisect with existing switches before writing code: `BB_RT_LOOK=0`, `BB_RT_SHADOWS=0`,
  `BB_RT_MOON=0`, `BB_RT_SKIN_MASK=0`, `BB_RT_DYN_MASK=0`, `BB_RT_BLAS_CACHE=0`,
  `BB_RT_FILL_LAMP_MIN=0`, `BB_RT_DYN_NEAR=0 BB_RT_DYN_FAR=0`, `BB_RT_FLAME_FX=0`, and
  `BB_RT_LIGHT_CLEAR=100000` (no shadow rays at all with `LOOK=0`).
- Base a fix on what the log shows, not on a guess. Several wrong guesses cost a patch each.

## Reference: bloodborne-pc-path-tracing

The Windows path tracer (`Joaovitor404silva/bloodborne-pc-path-tracing`,
`source/gpu/shadps4/video_core/renderer_vulkan/rt/`) is the reference for lamps and flames
(`LampFloor`, `FlickerScale`, `FlameNoise`, `FlameSway`, the emitter pass in
`vk_ray_tracing.cpp`). Its defaults are tuned for soft emitters (source 0.2 × range) and GI that
flattens flicker. With small light sources and `LOOK=0`, much smaller flicker and sway look
right.

Not ported: its enclosure measure (lamps and fire pits are told apart by range and brightness
here), the held-torch test by the fire effect, ReSTIR DI, opacity micromaps, and GI for the
scaled (non-native) upscaler path.
