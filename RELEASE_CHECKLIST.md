# 1.0.0 manual test checklist

Tick with `[x]`. Write bugs after **Note:**. Nothing here is ticked just because automated tests pass.

* **(W)** = worth checking on Windows. **(G)** = from the old Gemini list, rechecked against today's code.
* Each item is: what to do, then **Expect:** what you should see. Anything marked **check** is something I couldn't
  confirm from the code, so decide what the right answer is when you see it.
* Items marked **[PENDING]** depend on work still being finished (speed-ups, the GPU path); the figures there are
  placeholders to confirm once those land.
* The v1.1.0 features (locked dispensers, dispenser range) are switched off in 1.0.0. They must not show anywhere
  (see "v1.1.0 features stay hidden" below).

## What to expect: the short version

Default state of Playerless Core Tools on a fresh start (no saved preferences):
- Crimson, Kirkwood, Branch-and-Bound (Exact) (Recommended). Grid size and cycles are whatever the default layout is.
- Min. Net Bone Meal `1.00` with the check on. Slider `-5.00` to `15.00` in `0.05` steps. Type `Off` to disable it.
- Annealing Run Time `5 s` (slider 1 to 60 s). Blast Chamber Eff. starts at `75%` (platform 2 wide or less) or `65%`
  (wider). Decimal places: check the default. Include cleared in search is off.
- Model options: 3D Wart Occlusion on, 3D Root Popping on, Overhead Core Occlusion None, Post-Round Growth `Unlim`,
  Reset Duration `8 gt` (4 to 30).
- Limits: platform up to 11x11, up to 20 cycles. Time estimates of 50 hours or more read "too long".

Speeds you should see (full list in CHANGELOG, "Speed"; re-time these on a quiet machine, see "Speed" below):
- Native kernel loaded: batched scoring and Simulated Annealing steps 10 to 40x faster than the NumPy fallback.
- 3D wart block check about 2.3x faster; Simulated Annealing with a Net Bone Meal minimum about 2x more steps per second.
- Exact Tracking 2 to 3.7x faster than before (about 3x on a 12 dispenser run).
- Branch-and-Bound with wart occlusion / root popping on prunes little, so it can take about as long as Brute Force on
  small platforms. That is expected, not a bug.
- Cancelling Branch-and-Bound returns in about a second, even on huge searches.

---

## 0. Before you start (setup)
- [ ] Use a throwaway profile for the first pass so you see true first-run behaviour: delete or rename the Stemlight
  preferences file, or set APPDATA / HOME to an empty folder. Note:
- [ ] Source run works: `poetry run python stemlight.py`. Expect: main menu opens, no console errors. Note:
- [ ] Automated tests pass on this exact commit: `poetry run pytest -q` (about a minute). Expect: all pass. Note:
- [ ] Native kernel loads from source: `poetry run python -c "from src.model import native; print(native.available())"`.
  Expect: `True` (the library `src/model/native/stemlight_kernel.so` or `.dll` must already be built with
  `python -m src.model.native.build`). `STEMLIGHT_NO_NATIVE=1` makes it print `False`. Note:

## 1. Main menu and windows
- [ ] Open each tool card: Playerful Core Tools, Chart Viewer, Playerless Core Tools, VRM Decoder; go back with
  File -> Back to Main Menu. Expect: each opens inside the same window and closes cleanly. Note:
- [ ] The two "coming soon" cards: Dual Core Tools ("Coming soon!") and Ncore VUNTF Tools ("Coming soon" with a
  trademark sign). Expect: a popup, no tool opens. Note:
- [ ] Middle-click and Ctrl+click on a card. Expect: the tool opens in a separate window and the main menu stays. Note:
- [ ] Keyboard: number keys 1 to 6 (1 Playerful, 2 Chart Viewer, 3 Playerless, 4 VRM, 5 Ncore, 6 Dual), Ctrl+number,
  Alt+Left / Alt+Right, mouse back / forward buttons. (W) Expect: the matching tool opens, or back / forward moves
  through the tools. Note:
- [ ] Type something in a tool, go back to the menu, reopen it. Expect: inputs are still there. Note:
- [ ] Footer links: YouTube, releases, version. Expect: each opens the right page in the browser. Note:
- [ ] Update prompt (needs a release newer than the installed version to test, or temporarily lower the version).
  Expect: a window you must answer, with Download, Skip this version; File -> Update Now also works; skipping stops
  the prompt for that version. Note:
- [ ] Windows open on the monitor in use and don't creep or drift when switching screens or opening / closing
  tools. (W)(G) Note:
- [ ] Dropdowns are dark and readable. (W)(G) Note:
- [ ] An open menu closes when you click another app, minimise, or click blank menu bar space. (W)(G) Note:
- [ ] Back to the main menu while a search runs. Expect: a progress card with Pause, Cancel, View Results. Only one
  search runs at a time. Note:

## 2. Window sizing and minimum sizes
- [ ] Drag each tool smaller until it stops. Expect: the window stops at its minimum size with nothing cut off
  (Playerless Core Tools minimum is about 880x580 at 100% scale; the window starts at about 1080x835). (W) Note:
- [ ] Repeat at Small, Medium and Large font. Expect: controls wrap onto more lines instead of being clipped. (W) Note:
- [ ] Popups and help windows on a small screen. Expect: long text scrolls; nothing off-screen. (W) Note:
- [ ] Maximise and restore Playerless Core Tools. Expect: the platform ends up centred. Note:
- [ ] Banner on the main menu on a short screen. Expect: the cards still all fit (banner is trimmed). Note:

## 3. Fonts and languages
- [ ] Small / Medium / Large from the main menu and from Playerless Core Tools Config -> Font Size. Expect: applied to
  all open windows at once; Windows presets are 0.94 / 1.1 / 1.3, Linux 0.85 / 1.0 / 1.18. (W)(G) Note:
- [ ] Language: English, Chinese (Simplified), Spanish, German, Swedish, from both menus. Expect: applied straight
  away in every open window; the language popup has a Restart Now button. Nothing clipped in any tool or help window. (W) Note:
- [ ] Terms that stay English in every language: Foliage, Blast Chamber, Branch-and-Bound, Brute Force, Simulated
  Annealing, Kirkwood, Light, Exact Tracking. Swedish says "automat" for dispenser. Note:
- [ ] The built app (not just source) shows translations in every language. (W) Note:
- [ ] Switch language while a status message shows. Expect: the message is kept. Note:

## 4. Playerless Core Tools: platform and grid
- [ ] Left-click an empty tile places a dispenser; the number in its bottom-right is the firing order; click it to
  swap order (only with 2+ dispensers). Note:
- [ ] Remove a dispenser (left-click it). Note:
- [ ] Middle-click or Ctrl+click: on a dispenser toggles cleared; on nylium toggles a blocked block. Expect: the tile
  changes appearance; a dispenser can't be put on a blocked block. Note:
- [ ] Right-click a tile. Expect: the Block Stats card (bottom of the right pane) opens if folded, scrolls fully into
  view and shows the tile's coordinates and stats. For a cleared dispenser it says whether it is on the edge or
  inside and whether its fungi grow. Note:
- [ ] Crimson / Warped switch. Expect: on Warped a notice appears ("Warped Nylium Optimisation Note") with Hide and
  "Don't show again"; Config -> Show Warped Notice brings it back. Foliage Model switches to Light; Kirkwood and Exact
  Tracking rows are greyed; Branch-and-Bound is greyed (the effective optimiser becomes Simulated Annealing and your
  pick is kept). Switching back to Crimson restores your earlier model. Note:
- [ ] Length / width / cycles: the +/- buttons and typing. Expect: platform limit 11x11 and 20 cycles, values clamp. Note:
- [ ] Zoom: buttons and Ctrl+scroll. Collapse and expand the right-hand cards. Note:
- [ ] Reset Grid. Expect: clears dispensers, blocked blocks and no-clear marks. Shift+click Reset Grid and Reset All
  restore the Crimson defaults. Note:
- [ ] Legend under the grid is one line ("Left-click: Dispenser, Right-click: Inspect Block"). Hover it. Expect: a
  tooltip with the Middle/Ctrl-click and Alt-click tips and nothing about locking or ranges. Note:
- [ ] Hover each control (Foliage Model, Optimiser, sliders, Include cleared, No-clear brush). Expect: tooltips. Note:
- [ ] Help menu: What's this Tool For?, How to Use this Tool, Advanced Features, What Does the GPU Do? Expect: each
  opens a scrolling window. Advanced Features covers middle-click, cleared dispensers, the No-clear brush ("All three
  optimisers then never clear a dispenser there"), right-click, order badge, Shift+click Reset Grid, Shift+click
  YAML, double-click sliders. It must not mention locking dispensers or a dispenser range. Note:

## 5. v1.1.0 features stay hidden
- [ ] Shift+click a placed dispenser. Expect: it behaves like a plain click (no padlock icon appears, no lock cycle);
  nothing ever shows a padlock. Note:
- [ ] Look under "Include cleared in search". Expect: no "Dispenser range" row. Note:
- [ ] File menu items: Import Layout..., Export Layout..., Export Schematic..., Preview Heatmap..., Export Custom
  Heatmaps..., then Exit (embedded) / Close Window. Expect: **no** "Enable v1.1.0 Features (testing)" item. **At the
  time of writing this item is still in the File menu and must be removed before release** (see the note in
  `src/ui/playerless/menu.py`; `FEATURES_V1_1` is False in `src/core/constants.py`). Note:
- [ ] Import a YAML that contains `pin:` or `min_disps` / `max_disps` keys (hand-edit one). Expect: the layout loads,
  no locks or range are applied, and a search ignores them. Note:
- [ ] Research Edition help ("What Does the GPU Do?") and the CHANGELOG say nothing about locked dispensers or ranges. Note:

## 6. Outputs and Config
- [ ] Config -> Decimal Places 1 to 5. Expect: one shared setting across Playerless, Rates and VRM. Note:
- [ ] Outputs card: Foliage, Stems / hr, Wart Blocks, bone meal sections (for Growth, for Production, Net Bone Meal).
  Bone meal figures show the equivalent wart blocks in brackets. Note:
- [ ] Config -> Hide Wart Blocks in Output. Expect: brackets disappear, stays after restart, syncs between windows. (G) Note:
- [ ] Select and copy text from Outputs and Block Stats. Note:
- [ ] Config -> Foliage Collected... Expect: a collection efficiency (default 82.5%) used by the outputs and all
  optimisers. Note:
- [ ] Config -> Use Linear Wart Blocks for Net BM. Expect: Net Bone Meal changes slightly (linear approximation
  instead of the 3D heatmap). Note:
- [ ] Config -> Use NVIDIA GPU. Expect: greyed out and labelled "(needs the Research Edition)" in the normal
  edition. Note:
- [ ] Config -> Open Live View When Optimising. Note:
- [ ] Config -> Alternate Layout Tolerance: 0.01%, 0.05%, 0.1%, 0.5%, 1%. Expect: applies to Simulated Annealing only. Note:

## 7. Bone meal controls
- [ ] Min. Net Bone Meal slider: `-5.00` to `15.00` in `0.05` steps, starts at `1.00` with the check on. (G) Note:
- [ ] Tick "Disable Net BM check". Expect: the value shows "Off" and the range line greys out. (G) Note:
- [ ] Type a value then Enter (or numpad Enter) in the Net BM box and the Blast Chamber box. Expect: accepted,
  including negative and out-of-range values; "off" / "none" / "disabled" turn the check off. Typed values round
  half-up. (G) Note:
- [ ] Double-click either slider. Expect: it resets to its default. Note:
- [ ] The coloured bar under the Net BM slider (green / orange / red). Expect: shows the range where changing the
  minimum changes the best layout; clickable to jump; needs 1+ dispenser ("Place >=1 dispenser to highlight active
  Net BM range"). (G) Note:
- [ ] The bar stays sensible with Include cleared on (e.g. 6x2, 7 dispensers, 5 then 6 cycles). (G) Note:
- [ ] Blast Chamber Eff.: starts 75% for width 2 or less, 65% otherwise, until you move it. Note:
- [ ] Net Bone Meal is higher than in v1.1.12-beta on Crimson and Warped (now counts composting). Note:

## 8. Model options (Config menu and Parameters & Model card)
- [ ] 3D Wart Occlusion & Jamming (y+1) and 3D Air-Space Root Popping (y+1): both on by default; toggling changes the
  outputs with 2+ cycles; with 1 cycle they change nothing but can still be toggled. Expect on Warped: both greyed
  with "(not modelled on Warped)" and your choice kept. Note:
- [ ] Overhead Core Occlusion: None (0 layers), Layer 2 (Growth Dispensers), Layers 2 & 3 (+ Feeder Hoppers). Expect:
  outputs change. Note:
- [ ] Post-Round Growth slider: `Unlim`, then 0 to 10. Expect: finite values lower the foliage figures. Note:
- [ ] Reset Duration (gt) slider: 4 to 30, default 8. Expect: Stems / hr changes; typed or loaded values outside 4..30
  clamp to 4..30. Note:
- [ ] Stems / hr also changes with Blast Chamber Efficiency (the bottom stem layer counts at 100%). Note:
- [ ] Options apply to Light, Kirkwood and Exact Tracking, to the outputs, heatmaps, the heatmap previewer and Export
  Custom Heatmaps. Note:
- [ ] Options are saved with layouts / YAML and restored when you reopen the tool. Note:

## 9. Foliage models
- [ ] Switch Kirkwood / Light / Exact Tracking on a layout with overlapping dispensers. Expect: Kirkwood within a
  fraction of a percent of Exact; Light drifts more; each model shows a description and a time estimate. Note:
- [ ] Exact Tracking on large overlapping clusters. Expect: no silent switch to Kirkwood; the only refusal is a
  message when too many edge cleared dispensers (or any cleared one with wart occlusion on) overlap, "limit" is 20
  state bits. (G) Note:
- [ ] A blocked block under a dispenser: import a layout that has one. Expect: refused with a message saying where. Note:
- [ ] All three models with blocked blocks give sensible outputs. Note:

## 10. Optimisers
General:
- [ ] Optimiser dropdown lists "Branch-and-Bound (Exact) (Recommended)", "Simulated Annealing (Versatile)",
  "Brute Force (C·P(B,N))"; with Include cleared on Brute Force reads "Brute Force (C·2^N·P(B,N))"; hover for the
  legend of C, B, N. Note:
- [ ] Estimate under the optimiser: sensible; 50+ hours reads "≥ 50 hours (too long!!)"; 8 and 9 dispensers show
  hours or days, not minutes. Note:
- [ ] Pause, Resume, Cancel. Expect: Cancel asks for a second click (Shift+click skips); Branch-and-Bound cancel
  returns in about a second. Note:
- [ ] Start a second search while one is paused. Expect: allowed. Resume while another runs: refused with a message. Note:
- [ ] Progress text names the optimiser (Branch-and-Bound (Exact) or Brute Force). Note:
- [ ] The Optimise button with 0 dispensers. Expect: a clear message, no crash. Note:

Each optimiser on each model (Crimson), on a small layout, e.g. 4x4 with 3 or 4 dispensers, 2 to 3 cycles:
- [ ] Branch-and-Bound x Light. Note:
- [ ] Branch-and-Bound x Kirkwood. Note:
- [ ] Branch-and-Bound x Exact Tracking. Note:
- [ ] Simulated Annealing x Light. Note:
- [ ] Simulated Annealing x Kirkwood. Note:
- [ ] Simulated Annealing x Exact Tracking. Note:
- [ ] Brute Force x Light. Note:
- [ ] Brute Force x Kirkwood. Note:
- [ ] Brute Force x Exact Tracking (scores every layout with Exact as an independent check). Note:
- [ ] Expect for all: Branch-and-Bound and Brute Force give the same best score; Simulated Annealing matches or is
  within a hair on small layouts. A finish message with the best score and layout count. Note:

Warped:
- [ ] Simulated Annealing and Brute Force on Warped finish; Branch-and-Bound is greyed with a reason. Warped Brute
  Force uses all CPU cores. Note:

Branch-and-Bound extras:
- [ ] Wart occlusion / root popping on (default) and off: Branch-and-Bound and Brute Force agree on a small layout. Note:
- [ ] With wart occlusion / root popping on, Branch-and-Bound is about as slow as Brute Force on small platforms.
  That is expected. Note:
- [ ] Net Bone Meal minimum set so that no layout can meet it. Expect: Branch-and-Bound says so straight away. Note:
- [ ] Large platform: warns instead of refusing (no fixed dispenser limit). Note:
- [ ] Blocked blocks: Brute Force, Branch-and-Bound and Simulated Annealing all avoid them. Note:
- [ ] No-clear marks: Branch-and-Bound is NOT greyed out; with Include cleared on it never puts a cleared dispenser
  on a marked block. (The old checklist said it was greyed out; the code and CHANGELOG say it is supported.) Note:
- [ ] Cleared search: Include cleared in search is only available with 2+ cycles (otherwise greyed with "Cycles must
  be 2 or more."); works with all three optimisers and all three models. Note:

Simulated Annealing:
- [ ] "Annealing Run Time" slider: default 5 s, a suggested value follows your layout and settings, a value you
  picked is kept; it greys out while a search runs; no "Calibrate Run Time" step. (G) Note:
- [ ] Run the same small search twice. Expect: the same best score (results can be reproduced). Note:
- [ ] After annealing, a second progress bar while it looks for other layouts. (G) Note:
- [ ] Finish messages for 0 extra, 1 and many alternate layouts, with no "(s)". Ties are within 0.01% by default (G). Note:
- [ ] With a Net Bone Meal minimum set, and wart occlusion / root popping on, SA respects them. Note:

Speed (re-time on a quiet machine, then update the CHANGELOG figures):
- [ ] Kirkwood Branch-and-Bound on a 4x4 with 5 dispensers; Light on 5x5 with 6; time them with the native kernel on
  and with `STEMLIGHT_NO_NATIVE=1`. Expect: native is clearly faster, same best score. **[PENDING]** record the
  numbers here: ____. Note:
- [ ] Simulated Annealing steps per second with a Net BM minimum set, native on vs off. **[PENDING]** Note:
- [ ] 3D wart block check (Net BM minimum set, Exact or Warped Brute Force). **[PENDING]** Note:

## 11. Cleared dispensers and no-clear marks
- [ ] Interior cleared dispenser: never jams; its fungi never grow. Note:
- [ ] Edge cleared dispenser: results change over several cycles (40% growth chance, a grown stem jams it for the
  rest of the harvest). Note:
- [ ] Tooltip on Include cleared, Help -> Information ("Cleared dispensers" note) and the live view caption explain
  it, in each language. Note:
- [ ] No-clear brush button (under the grid; needs 2+ cycles): click or drag over blocks, click a marked block to
  unmark; Alt+click marks one block. Expect: marked tiles show a washed-out tile with an amber "C"; blocked blocks
  and blocks with a cleared dispenser can't be marked (a message says so); a marked block can't hold a cleared
  dispenser (message), but an uncleared one can stand there. Reset Grid clears marks. Note:
- [ ] Layouts / YAML save and restore the marks. Importing tells you how many marks or dispensers were skipped. Note:
- [ ] Branch-and-Bound with Include cleared and blocked blocks, on each model, matches Brute Force on a small layout. Note:
- [ ] Exported schematic has the growth dispenser beside edge cleared dispensers; paste it in game. Note:

## 12. Layouts, YAML and clipboard
- [ ] File -> Export Layout... Expect: a useful default file name; saved under outputs/layouts by default. Note:
- [ ] File -> Import Layout... Expect: the layout, run time, include cleared, model options and marks restored. Note:
- [ ] Export YAML / Import YAML buttons; Shift+click copies / pastes YAML via the clipboard. Note:
- [ ] Broken YAML, non-Stemlight YAML, wrong types, a dispenser on a blocked block, off-grid dispensers. Expect: a
  plain reason, no raw error text; your current layout is kept; off-grid dispensers or marks are counted in the message. Note:
- [ ] Layouts saved in 1.0.0 open in the final build. Note:

## 13. Live view, Optimal Layouts gallery, heatmaps, schematics
- [ ] Live View button opens a window beside the main window (and auto-opens if Config says so). Expect: the layouts
  being tried on the board, a score graph with every past best, optional trendline and rolling average, a "ball on a
  hill" view, Net BM limit markers, pause / cancel, every parallel search at once. Closes on cancel. (W) Note:
- [ ] Optimal Layouts (View -> Optimal Layouts..., greyed until a search has finished): opens in front; reopening
  after visiting the menu works; grouped under collapsible "Position N" headers with a clickable sidebar and pages;
  large result sets (2,000+) don't freeze. (W)(G) Note:
- [ ] Arrows: gold = order matters, green = order doesn't; overlapping arrows curve; blocked blocks aren't mirrored. (G) Note:
- [ ] "Save Alternate Placements..." appears after a search and only writes a file when you use it. Note:
- [ ] Heatmap preview (button or File -> Preview Heatmap...): rotate; mouse-wheel zoom, -/+/Fit; Copy Image (Windows,
  Linux with wl-clipboard or xclip, WSL via PowerShell) and Save Image; top-down footprint, slices, layer profile;
  block type chooser; Excel export. Expect: window stays on screen; figure text is translated. (W) Note:
- [ ] A layout and its rotated / mirrored copy give identical Net Bone Meal. Note:
- [ ] Export Heatmap / File -> Export Custom Heatmaps... writes the files you chose. Note:
- [ ] Export Schematic: dispensers filled, pistons, growth dispensers, readable stat signs (6 significant figures),
  blocked blocks as white stained glass over nylium. Paste in game. Note:
- [ ] Optimal Layouts and Live View windows that were open reopen when you return to the tool. Note:

## 14. Playerful Core Tools (rates calculator)
- [ ] Rates for a few harvest periods match what you expect; a full layout reads 100% efficiency at any period. Note:
- [ ] Trunk top layer defaults to 13, max 26 (typing above 26 shows "Limited to layers 1-26"); +/- steppers. (G) Note:
- [ ] Load a .litematic by picker and (Windows) drag and drop; picker starts in .minecraft/schematics. (W)(G) Note:
- [ ] Bad schematics rejected with a reason and the previous file is kept: wrong size, no centre nylium, nylium inside
  the volume, no concrete. (G) Note:
- [ ] Both 7x27x7 and 7x28x7 (nylium below) are accepted. (G) Note:
- [ ] Layer preview. Note:
- [ ] Invalid settings or non-whole numbers give a message. Corrupt `.litematic` gives "not a valid schematic". Note:
- [ ] Decimal Places and File / Help menus. Nothing clipped at the bottom. (W)(G) Note:

## 15. VRM Decoder and Chart Viewer
- [ ] VRM Decoder: good and bad schematics (rejected with a reason). (G) Note:
- [ ] Chart Viewer: thumbnails, categories, search, draggable pane, notes for each chart, state kept after leaving.
  Expect: three thumbnail columns even when narrow; Chinese captions show. Note:
- [ ] Chart popout: zoom (instant), fit, rotate, save with rotation (no extension saves a PNG), previous / next,
  double-click opens maximised. Note:
- [ ] The 3D sliced charts (Internal (Shroomlights), External (Wart Blocks), Corners (Wart Blocks), Weeping Vines,
  Optimal Multi-Block VRM Layout) are present. Note:

## 16. Research Edition (GPU)
- [ ] Normal edition: Config -> Use NVIDIA GPU is greyed, labelled "(needs the Research Edition)"; no GPU line under the
  progress bar; no CuPy in the bundle. Note:
- [ ] Research edition on a machine WITHOUT an NVIDIA GPU. Expect: the GPU line says "GPU unavailable (<reason>)"
  where the reason is "no NVIDIA GPU", "no NVIDIA driver", "driver too old" or "CuPy not installed"; searches carry on
  on the CPU and still finish. Note:
- [ ] Research edition WITH a GPU. Expect: the GPU line reads "GPU ready (<name>)" before a search; during a large
  search "GPU in use (<name>) • N% busy"; for a search that stays on the CPU "GPU not in use (this search runs on the
  CPU)"; with Config -> Use NVIDIA GPU off "GPU off in Config (<name>)". (W) Note:
- [ ] GPU on / off give the same best score, on Light and Kirkwood, with wart occlusion and root popping on and off,
  blocked blocks, cleared dispensers searched, finite post-round growth, and Brute Force on Warped. (W) Note:
- [ ] Exact Tracking and Simulated Annealing stay on the CPU. Note:
- [ ] 8 and 9 dispensers run on the GPU; the estimate warns before long ones; pause and cancel respond within a
  couple of seconds; first GPU warm-up doesn't block Cancel. (W) **[PENDING]** confirm with the final GPU path. Note:
- [ ] "What Does the GPU Do?" help text matches what the GPU actually takes on. **[PENDING]** the text in
  `src/ui/playerless/help.py` still says "Kirkwood foliage model ... no blocked blocks and no cleared dispensers
  being searched", which is older than the CHANGELOG. Note:

## 17. Builds and release artifacts
- [ ] `poetry check` passes and `poetry check --lock` says the lock file is consistent. nbtlib is declared in
  `pyproject.toml` (`^2.0.4`) and locked at 2.0.4. Note:
- [ ] Linux: `./build.sh` then `./build.sh --gpu`. Expect: the log shows `built .../stemlight_kernel.so with gcc`
  (or cc / clang) near the start, and NOT "WARNING: building WITHOUT the native kernel". Zips:
  `Stemlight_for_Linux.zip` and `Stemlight_Research_GPU_for_Linux.zip`. Note:
- [ ] Windows: `build.bat` (and the GPU variant). Expect: `built ...\stemlight_kernel.dll with gcc` in the log (MinGW
  gcc needed), no "WARNING: building WITHOUT the native kernel". (W) Note:
- [ ] The unzipped app contains the kernel: look for `stemlight_kernel.so` / `.dll` inside `_internal/src/model/native/`
  (or the app folder). Expect: present in all four builds. (W) Note:
- [ ] Prove the bundled app uses it. There is no in-app indicator, so time a Kirkwood search from the built app against
  the same search with `STEMLIGHT_NO_NATIVE=1` set in the environment. Expect: roughly 10x+ faster with the kernel.
  Note:
- [ ] Unzip, launch and open every tool in each of: Windows normal, Windows Research, Linux normal, Linux Research. (W) Note:
- [ ] Translations are bundled in both builds (switch language in the built app). Note:
- [ ] Normal edition has no GPU parts; Research is about 700 MB unpacked, 300 MB zipped. Note:
- [ ] Version number shows 1.0.0 in the footer and in the title / update check. Note:
- [ ] CHANGELOG top section and the GitHub release notes match what shipped (nothing about locked dispensers or ranges
  outside the "v1.1.0 (planned)" section). Note:

## Gemini items that no longer apply
- Trunk Distribution changes (the tool was removed).
- "Hide Wart Blocks" on the main menu (removed; it's only in Playerless Core Tools).
- Font presets of 0.85 / 1.0 / 1.18 on Windows: now Windows 0.94 / 1.1 / 1.3, Linux 0.85 / 1.0 / 1.18.

---

# Later (not blocking 1.0.0 unless you say so)
- [x] Split `src/assets/helpers.py` (about 2,500 lines).
- [x] Folder reshuffle and snake_case file names.
- [x] Declare `nbtlib` in `pyproject.toml` and refresh `poetry.lock`.
- [ ] Remove the File-menu "Enable v1.1.0 Features (testing)" switch before shipping (or before 1.1.0), and
  `_toggle_features_v1_1` with it.
- [ ] v1.1.0: unlock locked dispensers and the dispenser range (see CHANGELOG "v1.1.0 (planned)").
- [ ] v1.2.0: Warped compatibility (Kirkwood / Exact / Branch-and-Bound / model options on Warped).
- [ ] Split the very long `mount()` functions and `MainMenuApp`.
- [ ] Warped rules for cleared dispensers.
- [ ] v1.x: bone meal pruner for Kirkwood with 7 or fewer dispensers (P2 Thm. 9.1(2)). Those sets are scored in one
  batch (`score_all_orders`), so the box pruner rarely runs and gives no speed-up there (0.92x-1.00x on 5x5 ranges,
  against 3x-5x for Light and 6.6x+ for Kirkwood 7-9 ranges). Add the same bone meal check inside the batch scorer.
- [ ] v1.x: the y+1 wart occlusion / root popping model is a mean-field approximation (like PBLOCK), and Warped isn't
  modelled for it yet (the options are greyed out there).
- [ ] Later v1.x: 3D wart-block replacement from fungi grown during the harvest (P1 §12.3 eq:dyn_block): their
  wart / stem footprint replaces foliage and blocks later cycles, and can disable or jam other dispensers. Not
  modelled in 1.0.0.
- [ ] README: update screenshots and the line count (see `docs/README_GUIDE.md`).
