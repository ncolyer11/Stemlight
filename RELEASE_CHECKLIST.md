# 1.0.0 manual test checklist

Tick with `[x]`. Write bugs after **Note:**. Nothing here is ticked just because automated tests pass.
**(W)** = worth checking on Windows. **(G)** = from Gemini's list, rechecked against today's code.

## Main menu and windows
- [ ] All 4 tools open and close; the two "coming soon" cards show a popup. Note:
- [ ] Middle-click and Ctrl+click open a separate window. Note:
- [ ] Number keys 1-6, Ctrl+number, Alt+Left / Right, mouse back / forward. (W) Note:
- [ ] Inputs are still there after going back to the menu. Note:
- [ ] Footer links open (YouTube, releases, version). Note:
- [ ] Update prompt: Download, Skip this version, File -> Update Now (needs a newer release to test). Note:
- [ ] Windows open on the monitor in use and don't creep or drift when switching screens. (W)(G) Note:
- [ ] Dropdowns are dark and readable. (W)(G) Note:
- [ ] An open menu closes when you click another app, minimise, or click blank menu bar space. (W)(G) Note:

## Fonts and languages
- [ ] Small / Medium / Large from the main menu and from Playerless Core Tools, applied to all open windows. (W)(G) Note:
- [ ] Size looks right on each preset. (W)(G) Note:
- [ ] Each language, in every tool and help window; nothing clipped. (W) Note:
- [ ] Built app (not just from source) shows translations in every language. (W) Note:

## Playerless Core Tools: basics
- [ ] Place, remove, cleared and blocked tiles; right-click shows block stats. Note:
- [ ] Swap firing order from the dispenser's number. Note:
- [ ] Crimson / Warped switch; Warped notice, "Don't show again" and Config -> Show Warped Notice. Note:
- [ ] Length / width / cycles buttons and typing; limits 11x11 and 20 cycles. Note:
- [ ] Zoom buttons and Ctrl+scroll; collapsible right-hand cards. Note:
- [ ] Reset Grid and Shift+click reset. Note:
- [ ] Import / export YAML, including Shift+click clipboard and include cleared being saved. Note:
- [ ] Config -> Decimal Places and Foliage Collected. Note:
- [ ] Wart blocks show in brackets by default; Config -> Hide Wart Blocks in Output stays after restart and syncs between windows. (G) Note:
- [ ] Output text can be selected and copied. Note:

## Playerless Core Tools: bone meal controls
- [ ] Slider runs -5.00 to 15.00 in 0.05 steps, starts at 1.00 with the check enabled. (G) Note:
- [ ] "Disable BM efficiency check" shows "Off". (G) Note:
- [ ] Typing a value + Enter / numpad Enter works for bone meal and blast chamber boxes. (G) Note:
- [ ] Double-click a slider resets it. Note:
- [ ] Green-orange-red range bar under the slider, clickable to jump. (G) Note:
- [ ] Range stays sensible with "Include cleared" on (e.g. 6x2, 7 dispensers, 5 then 6 cycles). The cleared model has changed since Gemini wrote this. (G) Note:

## Optimisers
- [ ] Branch-and-Bound, Annealing and Brute Force each finish on a small Crimson layout. (W) Note:
- [ ] Simulated Annealing and Brute Force on Warped; Branch-and-Bound is greyed out there with a reason. Note:
- [ ] Pause, Resume, Cancel (two clicks; Shift+click skips). Note:
- [ ] Estimates look reasonable; very long ones say too long. Note:
- [ ] Label reads "Annealing Run Time"; suggested value follows settings; a value you picked is kept. (G) Note:
- [ ] Second progress bar after annealing while it looks for other layouts. (G) Note:
- [ ] Finish messages make sense for 0 extra, 1 and many layouts; no "(s)". Ties are within 0.01% (Gemini said 0.1%). (G) Note:
- [ ] Back to menu while running: progress card with Pause, Cancel, View Results. Only one search at a time. Note:
- [ ] Exact Tracking runs on large overlapping clusters with no switch to Kirkwood. Only limit: too many edge cleared dispensers. (G) Note:
- [ ] Brute force with blocked blocks. Note:
- [ ] Branch-and-Bound and Brute Force give the same best layout with wart occlusion / root popping on (the default) and off, on a small layout. Note:
- [ ] Branch-and-Bound is greyed out with a reason when blocks are marked no-clear. Note:

## Model options and new 1.0.0 features
- [ ] Config: 3D Wart Occlusion and 3D Root Popping are on by default and can be toggled at 1 cycle; greyed out with a reason only on Warped. Note:
- [ ] Overhead Core Occlusion, Post-Round Growth and Reset Duration sliders change the outputs; Stems/hr changes with Reset Duration and with Blast Chamber Efficiency (bottom stem layer counts at 100%). Note:
- [ ] The options are saved with layouts / YAML and restored when you reopen the tool. Note:
- [ ] No-clear brush button and Alt+click; marked blocks never get a cleared dispenser; badge shows. Note:
- [ ] Legend is one line; hover it for the Middle/Ctrl-click and Alt-click tips. Note:
- [ ] Right-click a tile: the Block Stats card (bottom of the right pane) shows its coordinates and stats. Note:
- [ ] Heatmap preview: mouse-wheel zoom, +/-/Fit, Copy Image (Windows clipboard) and Save Image. (W) Note:
- [ ] "Save Alternate Placements..." appears after a search and only writes a file when you use it. Note:

## Cleared dispensers (newest, least tested)
- [ ] Interior cleared dispenser: never jams. Note:
- [ ] Edge cleared dispenser: results change over several cycles. Note:
- [ ] Kirkwood and Exact Tracking accept cleared dispensers (decide if you're happy shipping this). Note:
- [ ] Tooltip, Help text and live view caption explain it, in each language (translations unreviewed). Note:
- [ ] Branch-and-Bound with "Include cleared" and with blocked blocks, on each model; results match Brute Force on a small layout. Note:
- [ ] Kirkwood and Exact Tracking outputs with blocked blocks look sensible; importing a layout with a dispenser on a blocked block is refused with a message. Note:
- [ ] Net Bone Meal is higher than before on Crimson and Warped (now counts composting). Note:
- [ ] Exported schematic has the growth dispenser beside edge cleared dispensers; paste it in game. Note:

## Optimal layouts gallery
- [ ] Opens in front; View -> Optimal Layouts... reopens it, even after visiting the menu. (W)(G) Note:
- [ ] Grouped under collapsible "Position N" headers with a clickable sidebar and pages. (G) Note:
- [ ] Arrows: **gold = order matters, green = order doesn't** (Gemini had the colours wrong). (G) Note:
- [ ] Overlapping arrows curve and numbers stay readable; blocked blocks aren't mirrored. Note:
- [ ] Resizes sensibly; large result sets don't freeze. Note:

## Live view, heatmaps, schematics
- [ ] Live view opens (and auto-opens if set); graph, trendline, rolling average, all searches, ball on a hill. (W) Note:
- [ ] Heatmap preview: rotate, slice, save image; Export Custom Heatmaps. (W) Note:
- [ ] Export Schematic: dispensers filled, pistons, readable stat signs, blocked blocks. Check in game. Note:

## Playerful Core Tools
- [ ] Rates for a few harvest periods match what you expect. Note:
- [ ] Trunk top layer defaults to 13, maximum 26; +/- steppers. (G) Note:
- [ ] Load a .litematic by picker and (Windows) drag-and-drop; picker starts in .minecraft/schematics. (W)(G) Note:
- [ ] Bad schematics rejected (wrong size, no centre nylium, nylium inside the volume, no concrete) and the selected file reverts. (G) Note:
- [ ] Both 7x27x7 and 7x28x7 (nylium below) are accepted. (G) Note:
- [ ] Layer preview. Note:
- [ ] Nothing clipped at the bottom. (W)(G) Note:

## VRM Decoder and Chart Viewer
- [ ] VRM Decoder: good and bad schematics. (G) Note:
- [ ] Chart Viewer: thumbnails, categories, search, draggable pane, state kept. Note:
- [ ] Chart popout: zoom, fit, rotate, save, previous / next. Note:

## Research Edition
- [ ] GPU on / off (Config -> Use NVIDIA GPU) gives the same answer, with wart occlusion and root popping on and off, with blocked blocks, with cleared dispensers searched and locked, with a range of dispenser counts, on Light, and Brute Force on Warped. (W) Note:
- [ ] Clear message when the GPU can't be used. Note:
- [ ] Normal edition has no GPU parts. Note:
- [ ] 8 and 9 dispensers run on the GPU; the estimate warns before long ones; pause and cancel respond within a couple of seconds. (W) Note:

## Builds
- [ ] Windows and Linux, normal and Research: build, unzip, launch, open every tool. (W) Note:
- [ ] Run `poetry lock` once after the dependency removal, then check `poetry install` works. Note:

## Gemini items that no longer apply
- Trunk Distribution changes (the tool was removed).
- Font presets of 0.85 / 1.0 / 1.18 on Windows: now Windows 0.94 / 1.1 / 1.3, Linux 0.85 / 1.0 / 1.18.
- "Hide Wart Blocks" on the main menu (removed; it's only in Playerless Core Tools).

# Later (not blocking 1.0.0 unless you say so)
- [x] Split `src/assets/helpers.py` (about 2,500 lines).
- [x] Folder reshuffle and snake_case file names.
- [ ] Split the very long `mount()` functions and `MainMenuApp`.
- [ ] Declare `nbtlib` in `pyproject.toml` (used directly, only installed because `litemapy` needs it).
- [ ] Warped rules for cleared dispensers.
- [ ] v1.x: bone meal pruner for Kirkwood with 7 or fewer dispensers (P2 Thm. 9.1(2)). Those sets are scored in one
  batch (`score_all_orders`), so the box pruner rarely runs and gives no speed-up there (0.92x-1.00x on 5x5 ranges,
  against 3x-5x for Light and 6.6x+ for Kirkwood 7-9 ranges). Add the same bone meal check inside the batch scorer.
- [ ] v1.x: the y+1 wart occlusion / root popping model is a mean-field approximation (like PBLOCK), and Warped isn't
  modelled for it yet (the options are greyed out there).
- [ ] README: update screenshots and the line count.
