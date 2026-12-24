# bloodborne-mac-rt

Real-time ray tracing for [bloodborne-mac](https://github.com/bloodborne-native/bloodborne-mac),
the native macOS port of Bloodborne, on Apple Silicon's Metal ray tracing.

![Ray tracing off and on in Forsaken Castle Cainhurst](docs/rt-off-on.jpg)

*A hall of Forsaken Castle Cainhurst, same camera, ray tracing off (left) and on (right). With it on, the moonlight
through the window lights the hunter, shafts of light hang in the air, and the window's frame
throws its shadow on the floor.*

**Video:** [Bloodborne Real-Time Ray Tracing + DLSS 5 Neural Rendering (Mac Studio M5 Max)](https://www.youtube.com/watch?v=sspk2KfWaSQ)
compares the original, ray tracing, and ray tracing with neural rendering at several places. The
neural rendering in it is offline post-processing with
[MLX-DLSS](https://github.com/iamwavecut/MLX-DLSS) and is not part of this patch.

This repository is a patch, not a port. It changes the renderer of
[bloodborne-runtime](https://github.com/bloodborne-native/bloodborne-runtime) (the runtime that
bloodborne-mac v0.10.3 ships, commit `c61d264`), and you build the patched runtime yourself
from source. Everything else (the game's loading, the save format, the launcher's settings)
stays as bloodborne-runtime makes it. Its design follows
[bloodborne-pc-path-tracing](https://github.com/Joaovitor404silva/bloodborne-pc-path-tracing)
by Joaovitor404silva (Vulkan ray tracing for the Windows port), whose first slices and alpha test
were ported to Metal here.

[한국어 설명](README.ko.md)

## This fork

Fixes and additions on top of the ray tracing patch (`0001`), as patches `0002` to `0020`.
`scripts/setup.sh` applies all of them.

**Fixes**

- Black screen at exactly 1920×1080 with Native AA, also in stock bloodborne-mac.
- Hangs with `BB_RT_SHADOWS=0` and where the game draws a water mirror.
- GPU resources freed or overwritten while the GPU still used them.
- A torch held still could cast its shadows the wrong way.

**Additions**

- Dim lamps, lanterns and fires become real light sources with shadows, as with
  bloodborne-pc-path-tracing's `LampFloor`.
- Flames flicker and sway, big fires are brighter and fire pits lift their light out of the
  pile, as in bloodborne-pc-path-tracing.
- Separate brightness for lanterns and for the checkpoint lamp.
- Distant animated models are refitted less often (about 1 ms less BLAS time).
- The log times GI, fog, reflections and the rest separately, reports frame pacing every 300
  frames, and writes a `slow at` line for each stretch under 20 FPS. Log lines are written in
  one piece (no more hitch at each stats print).
- bloodborne-pc-path-tracing's BLAS cache rules: one BLAS per copy of a repeated draw (animated
  models drawn twice a frame were rebuilt in full every frame), staggered rebuilds, a rebuild
  budget per frame and a memory cap.
- Cheaper `BB_RT_LOOK=1`, with bloodborne-pc-path-tracing's measured defaults: traced reflections
  from gloss 0.6 up (`BB_RT_REFLECT_MIN_GLOSS`, was 0.45) and 4 steps per fog march
  (`BB_RT_FOG_STEPS`, `BB_RT_FOG_LAMP_STEPS`, `BB_RT_MOON_HAZE_STEPS`, `BB_RT_WINDOW_HAZE_STEPS`,
  were 12, 6, 12, 8).

**Settings**

| Variable | Default | Effect |
|---|---|---|
| `BB_RT_FILL_LAMP_MIN` | 2 | Colour sum dim lamps are raised to. 0: off |
| `BB_RT_LANTERN_GAIN` | 1 | Extra factor for raised wall and street lanterns |
| `BB_RT_CHECKPOINT_GAIN` | 1 | Factor for the checkpoint lamp, on top of the floor |
| `BB_RT_CHECKPOINT_FADE` | 60 | Frames over which that factor fades in |
| `BB_RT_RAISE_CARRIED` | 1 | Raise carried torches too. 0: fixtures only |
| `BB_RT_FLAME_FX` | 1 | Flicker, sway, big-fire gain and fire lift. 0: off |
| `BB_RT_EMITTER_FLICKER` | 2.5 | Gain on the game's own flame flicker |
| `BB_RT_EMITTER_STEADY_FLICKER` | 0.35 | Flicker added to flames the game keeps steady |
| `BB_RT_EMITTER_SWAY` | 0.15 | Sway of carried flames and big fires (m) |
| `BB_RT_FIXED_SWAY` | 0.015 | Sway of fixed flames (m) |
| `BB_RT_EMITTER_BIG_GAIN` | 1.5 | Brightness of big fires |
| `BB_RT_FIRE_LIFT` | 0.5 | How far fire pits lift their light (m) |
| `BB_RT_FIRE_LIFT_RMIN` | 10 | Smallest range of a fire that counts as a fire pit (m) |
| `BB_RT_DYN_NEAR` / `BB_RT_DYN_FAR` | 10 / 25 | Distances (m) beyond which animated models refit every 2nd / 4th frame. 0: off |
| `BB_RT_OCCURRENCE_KEY` | 1 | A draw repeated in a frame gets its own BLAS per copy. 0: copies share one |
| `BB_RT_REFIT_STAGGER` | 1 | Spread animated models' periodic rebuilds over `BB_RT_DYN_REBUILD` frames. 0: off |
| `BB_RT_REBUILD_BUDGET` | 1048576 | Triangles of full BLAS builds a frame; the rest wait a frame. 0: no limit |
| `BB_RT_BLAS_MB` | 4096 | BLAS cache size (MiB); over it the least recently drawn entries go. 0: no cap |
| `BB_METAL_QUEUE_DEPTH` | 1024 | Command buffers Metal's queue may hold |

The flicker and sway defaults come from bloodborne-pc-path-tracing, whose soft light sources and
GI hide much of them. With small light sources and `BB_RT_LOOK=0`, smaller values look better:
`BB_RT_EMITTER_FLICKER=1 BB_RT_EMITTER_STEADY_FLICKER=0.15 BB_RT_EMITTER_SWAY=0.03 BB_RT_FIXED_SWAY=0.005`.

## What it adds

All of it runs inside the frame, before MetalFX, at 60 FPS on an M5 Max at 1080p.

- **Shadows from the game's own lights.** The game's local lights are read from its light pass:
  candles, lanterns, street lamps, fires and the pyre. Each one gets ray-traced soft shadows, with
  its light shaded as a real source (inverse square, the source's size). The game has shadow maps
  for only about 22 of them.
- **Moon shadows** traced per pixel on top of the game's moon shadow map. Ray tracing only ever
  darkens the game's moonlight, never brightens it.
- **One bounce of light (GI)** at half resolution, including from geometry off screen that is
  still in the scene.
- **Reflections** on glossy surfaces (wet stone, metal) in place of the game's image-based
  specular.
- **Volumetric light:** moon shafts and the haze around fire-coloured lamps, with shadow rays.
- **Auto exposure,** since the scene gets darker without the game's flat ambient.
- Alpha-tested foliage, fences and cloth in shadow rays. A per-draw acceleration structure cache
  is refitted for skinned characters (about 2.4 ms of build and refit a frame).

`BB_RT_LOOK=0` (or `rt_look=0`) keeps the shadows and the game's own lighting balance and drops
the darker "real light" look.

## Requirements

- A Mac with Apple Silicon and macOS 15 or newer. It has been tested on an M5 Max only.
  Hardware ray tracing starts with M3. On M1 and M2, Metal runs rays on the shader cores, so
  expect a much lower frame rate (untested).
- Your own dump of Bloodborne (CUSA03173) with update 1.09, prepared as in bloodborne-mac's
  [Game files](https://github.com/bloodborne-native/bloodborne-mac/blob/main/docs/guide/game-files.md)
  guide. No game files are in this repository.
- What bloodborne-runtime needs to build: Xcode's command line tools and
  `brew install bash pkgconf glslang nasm cmake ninja spirv-tools clang-format`.

## Build

```bash
git clone https://github.com/BitFlock/bloodborne-mac-rt.git
cd bloodborne-mac-rt
bash scripts/setup.sh
```

`scripts/setup.sh` clones bloodborne-runtime into `runtime/` at `c61d264`, applies the patches in
`patches/` in order and runs the runtime's `build.sh`. Run it again after pulling new patches: it
applies only the ones not applied yet. The first build also
builds the runtime's dependencies (`runtime/deps/`), which takes about an hour on smaller Macs.

## Run

```bash
echo "ray_tracing=1" >> runtime/bbport.ini
BB_GAME_DIR=/path/to/CUSA03173 bash runtime/run.sh
```

- `run.sh` is bloodborne-runtime's own. It keeps its saves in `runtime/user/` and its settings
  in `runtime/bbport.ini`, apart from the bloodborne-mac app's. To play your app saves, copy the
  app's `~/Library/Application Support/bloodborne_mac/user/savedata` into `runtime/user/`. Keep
  a backup, and don't run the app and this build on the same folder at once.
- `ray_tracing=1` (or `BB_RT=1` in the environment) switches ray tracing on at start. It also
  turns on MetalFX and object motion for every draw, which ray tracing builds its scene from.
- **F9** switches ray tracing off and on while playing, for comparing.
- The in-game menu (**F1**) has a **Ray tracing** switch under Graphics, applied on restart.
- The first start after building recompiles the game's shaders, so expect stutter for the first
  minutes of each area.

Using this build inside the bloodborne-mac app (replacing its `libbbgpu.dylib` and `bb-probe`) is
not supported or tested.

## Settings

Every ray tracing setting can be given in `bbport.ini` as `rt_<name>=<value>`, which becomes the
environment variable `BB_RT_<NAME>`. A variable already set in the environment wins.

| `bbport.ini` | Default | What it does |
| --- | --- | --- |
| `ray_tracing` | 0 | Ray tracing on (1) at start |
| `rt_look` | 1 | The "real light" look: direct light, GI, reflections, fog and auto exposure on, the game's ambient lowered. 0: shadows only, the game's balance |
| `rt_direct` | 1 | The game's local lights shaded as real sources with ray-traced shadows |
| `rt_shadow_rays` | 32 | Shadow rays per pixel (at half resolution) |
| `rt_gi` | 1 | One bounce of light |
| `rt_gi_strength` | 0.7 | Its strength |
| `rt_reflect` | 1 | Reflections on glossy surfaces |
| `rt_fog` | 1 | Moon shafts and lamp haze |
| `rt_auto_exposure` | 1 | Auto exposure |
| `rt_ambient` | 0.05 | The game's flat ambient light that is kept (1: all of it) |
| `rt_drama` | 1 | The darker variant of the look (ambient 0.05 rather than 0.15) |
| `rt_player_light` | 0.15 | The hunter's own fill light that is kept |
| `rt_moon_max` | 1 | How much ray tracing may brighten the game's moon light (1: it only darkens) |
| `rt_debug` | 0 | Debug views (hit distance, light terms, ...; see the source) |

The source has about 120 more settings, read by `bbnr_rt.mm`, `bbport_metalfx.mm` and the
rasterizer. Search the patch for `BB_RT_`.

## Known limits

- **What the scene holds:** the ray-traced scene is the frame's own draws, plus static
  geometry kept for 10 s after it leaves the screen. A shadow or bounce from something the game
  never drew (a roof far behind the camera) is missing.
- **Rare GPU hang:** a GPU hang was seen twice in a menu that renders a small character
  preview. It has not been reproduced.
- **Tested setup:** the MoltenVK renderer (`BB_METAL_FRAME=0`) and upscalers other than MetalFX
  don't run ray tracing. It has been tested only at MetalFX's Native AA preset.
- **Light table:** `gpu/shim/bbnr_rt_lights.inc` lists where the game's 80 light shaders keep
  their lights. `tools/rt_light_table.py` rebuilds it from a run with `BBNR_DUMP_SPIRV=<dir>`.

## How it works, briefly

The runtime already records every draw's vertex positions for object motion vectors. After the
G-buffer pass, each draw becomes a Metal primitive acceleration structure, cached by its index
buffer and refitted when it is skinned, under one instance structure per frame. The game's
light pass is snapshotted to read its lights per draw. Then, before MetalFX, a compute pass
traces shadows, GI, reflections and fog from the depth buffer and composites them into the
HDR scene colour, with temporal accumulation along the motion vectors. The F9 switch and the
settings go through the runtime's own `bbport.ini` and menu.

## Credits

- [bloodborne-runtime](https://github.com/bloodborne-native/bloodborne-runtime),
  [bloodborne-mac](https://github.com/bloodborne-native/bloodborne-mac) and
  [bloodborne-launcher](https://github.com/bloodborne-native/bloodborne-launcher) by
  bloodborne-native: the runtime this patches, its Metal renderer, object motion and MetalFX
  path. Their own credits (shadPS4 and others) are in the runtime's `docs/CREDITS.md`.
- [bloodborne-pc-path-tracing](https://github.com/Joaovitor404silva/bloodborne-pc-path-tracing)
  by Joaovitor404silva: the path tracing design and look guide this follows, its slices 1 and 2,
  and its alpha test, ported to Metal.
- Written with Claude (Anthropic).

## License

GPL-2.0-or-later, as bloodborne-runtime and bloodborne-pc-path-tracing (`LICENSE`).

This is an unofficial fan project, not affiliated with Sony Interactive Entertainment,
FromSoftware or Apple. *Bloodborne* is a trademark of Sony Interactive Entertainment.
