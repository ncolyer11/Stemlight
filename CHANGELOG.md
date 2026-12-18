# Changelog

## v1.0.0 (changes since v1.1.12-beta)

Stemlight's first full release. The version number starts again at 1.0.0.

### Highlights
- Everything now runs in one window, with a new main menu.
- Playerless Core Tools has been rebuilt: new maths, exact optimisers, a live view and a heatmap previewer.
- Bone meal efficiency works properly with the new models, is set as a minimum Net Bone Meal buffer (using the 3D wart block heatmap by default), and can be switched off.
- Much faster calculations and searches, using your CPU cores.
- Available in English, Spanish, Chinese, German and Swedish.
- A new Research Edition can search on an NVIDIA graphics card.
- A more realistic 3D model of the harvest (wart block occlusion, root popping, post-round growth and reset time), and a
  no-clear brush for blocks where a cleared dispenser may never go.

---

## Playerless Core Tools 

### Foliage models (new maths)
The old calculation treated dispensers as independent, which drifts when their areas overlap or when they fire
for several cycles. You can now choose how that's handled:

| Model | What it does |
|---|---|
| **Kirkwood** (recommended, default) | Tracks how pairs of blocks affect each other. Typically within a fraction of a percent of exact. |
| **Exact Tracking** | Tracks every combination exactly. Cost grows exponentially with overlapping dispensers. |
| **Light** | The fast, independent approximation. |

- Each model shows what it is and how long a calculation should take.
- All three models support blocked blocks.
- A dispenser can never stand on a blocked block. Importing a layout with one is refused with a message saying where.
- Bone meal used is tracked for each dispenser.
- Net Bone Meal now includes what composting gives back.
- Setting for how much of the foliage you actually collect, used by the outputs and every optimiser.
- Warped nylium has its own calculations and only uses the Light model for now. The model picker switches to Light
  on Warped and remembers your Crimson choice for when you switch back. Branch-and-Bound isn't available on Warped yet.

**Model options (Config menu)**
- **3D Wart Occlusion & Jamming (y+1)**: wart blocks right above the platform block, which jam cleared dispensers.
- **3D Air-Space Root Popping (y+1)**: roots in the air space above the platform thinning out the hat.
- **Overhead Core Occlusion**: None, Layer 2 (growth dispensers), or Layers 2 and 3 (with feeder hoppers).
- **Post-Round Growth** slider: extra 4 tick growth cycles after the foliage cycles before the reset (Unlim, or 0 to 10).
  Finite values lower the foliage figures to match.
- **Reset Duration (gt)** slider (4 to 30 game ticks) and a new **Stems/hr** output.
- They apply to all three Crimson models (Light, Kirkwood, Exact Tracking), the outputs, the heatmaps, the heatmap
  previewer and the custom heatmap export, and are saved with your layouts and tool state.
- All three optimisers support all of them. Branch-and-Bound stays exact but prunes less with wart occlusion and
  root popping on, so it is often only about as fast as Brute Force (clearly faster with 5+ dispensers on Light, or
  with cleared dispensers).
- Wart occlusion and root popping are on by default for full realism. Turn them off in the Config menu to trade
  accuracy for speed. With 1 cycle they change nothing but you can still toggle them. On Warped they aren't modelled,
  so they're greyed out with the reason instead of being silently ignored, and your pick is kept.
- The Research Edition's GPU search scores them too (and finite post-round growth), so it stays on the GPU while they're on.
- **Stems/hr** counts the bottom stem layer at 100% (its own blast chamber) and every layer above at the Blast Chamber
  Efficiency, like the wart blocks.

### Cleared dispensers
- Now emptied *between* cycles, so the last cycle's growth is no longer wiped.
- New Crimson model: inside the platform a cleared dispenser only produces foliage. On the edge it also grows
  fungi from a side growth dispenser, and a grown stem jams it for the rest of the harvest.
- All foliage broken off a cleared block counts towards composting.
- Include cleared works on all three models and every optimiser.
- **No-clear brush**: mark blocks where a cleared dispenser may never go (brush button under the grid, then click or
  drag, or Alt+click one block). Marked blocks show a washed-out tile with an amber "C". All three optimisers
  respect them, Branch-and-Bound included. Marks are saved in layouts and YAML.
- Explained in tooltips, help windows and the live view.
- Block Stats show whether a cleared dispenser is on the edge or inside, and whether its fungi grow.
- Right-click a tile and the Block Stats card (bottom of the right pane) scrolls into view and opens if it was folded.

### Bone meal efficiency
- The limit is now set as a minimum **Net Bone Meal** buffer per harvest (`-5` to `15`, default `1.0`) instead of wart blocks per fungus (20 to 120), with a subtle break-even line at `0`.
- Uses the exact 3D overlapping wart-block heatmap by default, with a **Config → Use Linear Wart Blocks for Net BM** option to switch to the linear approximation.
- Can be switched off completely.
- Type an exact value (including negative or out-of-range values), or use the slider.
- A coloured bar under the slider shows the range where changing the minimum actually changes the best layout.
- The optimisers apply the constraint with composted foliage and blast chamber efficiency taken into account.
- Blast chamber efficiency now starts at `75%` for platforms 2 wide or less and `65%` for larger ones, until you adjust it.

### Optimisers
| Mode | What it does |
|---|---|
| **Branch-and-Bound (Exact)** (new, default) | Finds the true best layout, skipping options that can't win. Supports blocked blocks, cleared dispensers and finite post-round growth. |
| **Simulated Annealing** (rebuilt) | Quick, flexible search for large platforms. |
| **Brute Force** (new) | Checks every layout and firing order. Supports blocked blocks. Its cost for your settings shows in the optimiser list. With Exact Tracking it scores every layout with Exact, as an independent check. |

- Optional search over cleared dispensers, in every optimiser, on all three models.
- Time estimate before you start, which says when a search is too long to be worth it.
- Pause, resume and cancel, with time remaining. Cancel asks for a second click.
- Searches keep running in the background if you leave the tool.
- A message tells you when a model or optimiser can't handle your layout, and what to switch to.
- Branch-and-Bound skips parts of the search that can't meet the bone meal limit, and says straight away when
  no layout can.
- Branch-and-Bound has no fixed limit on dispensers any more. Large platforms warn you instead of refusing.
- Cancelling Branch-and-Bound returns in about a second, even on huge searches.
- Starting another search while one is paused works. Resuming while another runs is refused with a message.
- The progress bar and live view name the optimiser as Branch-and-Bound (Exact) or Brute Force.
- Time estimates over 50 hours just say "too long".
- Time estimates for 8 and 9 dispensers are based on real runs, so they no longer promise minutes for searches
  that take days.

**Simulated Annealing**
- Results can be reproduced.
- Runs for the time you set on any computer (5 seconds by default). The old "Calibrate Run Time" step is gone.
- Runs several searches side by side and keeps the best.
- Changes one thing at a time and scales to your scores, so it searches far better.
- Suggests a run time for your layout and keeps one you've picked.

**Speed**
- Foliage calculations about 3x faster on Crimson and 2x on Warped.
- Exact Tracking is 2 to 3.7 times faster in plain Python, with identical results. With the native library it is
  12 to 39 times faster per layout and about 20 times faster in Simulated Annealing.
- Mirrored and rotated layouts are only searched once.
- Branch-and-Bound and Brute Force are split across CPU cores.
- Kirkwood scores firing orders in batches, and the most promising positions are searched first.
- With wart occlusion, root popping or post-round growth on, Branch-and-Bound and Brute Force score all the firing
  orders of a layout together (the y+1 scoring), 40 to 55x faster than scoring them one at a time. This covers up to 7
  dispensers, or 9 with the native library. Results are identical. Branch-and-Bound prunes little there, so it can
  take about as long as Brute Force on small platforms.
- With the native library, Light Branch-and-Bound skips firing orders that only swap dispensers too far apart to touch
  each other (55 to 80% fewer orders on a 9x4 platform with 6 to 8 dispensers, nothing on 5x5 or smaller). Results are identical.
- Light Branch-and-Bound has a tighter native set bound, so it rules out many more layout sets on 5x5 and larger
  (5x5 with 5 dispensers about 2.5x faster, 6x6 with 5 about 6.5x, 9x4 with 5 about 4.5x). Results are identical.
- Without the model options, Branch-and-Bound now scores a set's firing orders together with the native library
  (Kirkwood 5x5 with 5 dispensers 15 s to 2.7 s, Light 3.1 s to 0.2 s).
- Branch-and-Bound no longer wastes time on bounds that can't prune at 3 to 4 dispensers: cleared search is up to 2x
  faster there and now as quick as Brute Force or quicker.
- Without the native library, Branch-and-Bound also drops firing orders that can't reach the best score before the
  last cycle (about 1.4x on Kirkwood 4x4 with 5 dispensers).
- The 3D wart block check is about 2.2x faster. With a minimum Net Bone Meal set, layouts that can't beat the best
  one are no longer checked against the 3D heatmap at all (2 to 2.5 times faster on Exact and Warped Brute Force).
- Simulated Annealing is about 2x faster from caching, and about 3x more steps per second with a Net Bone Meal minimum.
- Large searches start much sooner.
- An optional small native library (written in C, no extra software needed, bundled with the app) scores batches of
  firing orders 8 to 34x faster than the NumPy code (more on Kirkwood and larger platforms) and runs Simulated
  Annealing steps 9 to 40x faster (the high end without a Net Bone Meal minimum). Kirkwood scoring got about a third
  faster again from vectorising its main update, and Kirkwood Branch-and-Bound skips the last cycle of firing orders
  that can't reach the best score (about 17 to 21% faster on 5x5 with 6 dispensers).
  It is skipped automatically if it can't load, or with the environment variable `STEMLIGHT_NO_NATIVE=1`, and then
  the NumPy code is used. Results are the same to rounding error.

### Live view (new)
- Watch the layouts being tried on the board. It runs searches in a separate process so drawing slows them less.
- Graph of the score over the whole run, with every past best, an optional trendline and a rolling average.
- "Ball on a hill" view of the search.
- Bone meal limit markers, pause and cancel buttons, and every parallel search at once.
- Can open automatically when you press Optimise.

### Optimal layouts gallery (new)
- Shows distinct placements that tie for best (within 0.01% for Simulated Annealing), not just reordered firing
  orders. Mirrored or rotated copies across blocked blocks are not shown, as they score differently.
- Firing order arrows: gold where order matters, green where it doesn't. Overlapping arrows curve.
- Grouped by position, with a sidebar, pages and a resizable grid.
- Reopen it any time from View -> Optimal Layouts.
- Nothing is written to a file by itself. Use **Save Alternate Placements...** in the results dialog or the Optimal
  Layouts window to save them as a text file.
- **Alternate Layout Tolerance** (Config menu: 0.01%, 0.05%, 0.1%, 0.5% or 1%) sets how close to the best a Simulated
  Annealing layout must score to be listed.
- Opens fast on thousands of layouts (paginated).
- Optimal Layouts and Live View windows that were open reopen when you return to the tool.

### Heatmap previewer (new)
- Rotatable 3D view of the huge fungus canopy over your platform, zoomed with the mouse wheel or - / + / Fit buttons.
- Exactly symmetric: rotated or mirrored layouts now give identical Net Bone Meal (fungi are treated as growing in
  random order, which moved values by about 0.05 to 0.2%).
- **Copy Image** copies the view as you see it (Windows, and Linux with wl-clipboard or xclip, and WSL via Windows PowerShell). Save Image saves
  the current view too.
- Figure text is translated, and the window stays on screen. No longer cut off or laggy.
- Top-down footprint, slice by slice inspection and a layer by layer profile.
- Choose the block type, save the image or export to Excel.
- Custom heatmap export is still available.

### Platform and controls
- Rebuilt layout with clearer panels that can be collapsed.
- Grid zoom (buttons or Ctrl+scroll), platforms up to 11x11 and up to 20 cycles.
- +/- buttons and text boxes for size and cycles.
- Sliders for blast chamber efficiency and run time, replacing the old menus.
- Click a dispenser's number to change the firing order.
- Redrawn Crimson / Warped switch.
- Warped notice that can be dismissed for good.

### Outputs
- Grouped into totals and bone meal sections.
- Bone meal figures show the equivalent wart blocks in brackets (can be hidden).
- Outputs and block stats can be selected and copied.
- 1 to 5 decimal places, one shared setting across the tools (under Config).
- New Stems/hr output (see Model options).
- Buttons and the size and cycles boxes wrap onto more lines instead of being cut off. Dropdown fonts follow the
  font size, and the right pane widens for long text.
- The run time slider greys out while a search is running.
- Legend lists Alt+click for no-clear marks.
- Export Schematic button on the left pane.
- Research Edition: a line under the progress bar shows whether the GPU is in use and how busy it is.

### Saving and exporting
- **Export your core as a `.litematic`**: filled dispensers, pistons, blocked block markers, growth dispensers
  and signs with its stats.
- Layouts save your settings, including include cleared and run time.
- Shift+click copies and pastes layouts as YAML.
- Useful default file names.
- Importing a layout or pasting YAML checks it first and gives a plain reason if it is wrong. Your current layout is
  kept if the import fails, and you're told how many dispensers or no-clear marks were skipped.
- Exported stat signs show 6 significant figures; blocked blocks are marked with white stained glass over nylium.

---

## Playerful Core Tools
Formerly Farm Rates & Efficiency.

**Fixed**
- Rates are now correct when the trunk and hat harvest periods don't line up with each other or with the
  dispenser period. This accounts for stems blocking replanting and hat blocks staying until harvested.
- A full layout now reads as 100% efficiency at any harvest period.
- A layer 2 dispenser now costs its stem once per tree, and manual input no longer subtracts it twice.
- Fixed the wrong column being read for the trunk in schematics.
- Invalid settings and non-whole numbers give a message instead of wrong numbers.
- Typing a trunk layer above 26 shows a "Limited to layers 1-26" note instead of silently changing it.

**New**
- Layer by layer preview of your encoded layout.
- Drag and drop a `.litematic` onto the tool (Windows).
- Invalid schematics are rejected with a reason, and your previous one is kept.
- The schematic picker starts in `.minecraft/schematics`.
- +/- buttons for the layers.
- Trunk harvest layers up to 26, defaulting to 13.

## VRM Decoder
- Renamed from the layout efficiency calculator.
- Fixed rounded heatmap values skewing efficiencies.
- Invalid schematics are rejected with a reason.

## Chart Viewer
- Rebuilt as a photo library with thumbnails, categories, search and notes for each chart.
- Separate viewer with zoom, fit, rotate, save and previous / next, sized to your monitor.
- Remembers where you were.
- Replaced the six flat 2D heatmap charts (Internal, External, Corners, Vines, and both Net and Raw VRM placement
  charts) with 3D sliced charts, and added new ones: Internal (Shroomlights), External (Wart Blocks), Corners (Wart
  Blocks), Weeping Vines and Optimal Multi-Block VRM Layout.
- Fixed the VRM charts missing the floor layer and using the wrong Java Edition vines chances.
- Zooming is instant (it used to take up to 21 seconds and 2.3 GB on big charts), and the window opens faster with
  thumbnails loading in the background.
- Double-click a chart to open it maximised. Charts can be saved with your rotation applied, and saving without a
  file extension gives a PNG.
- Draggable divider between the list and the chart. Thumbnails shrink to keep three columns in narrow windows.
- Chinese captions show correctly.

---

## Main menu and everywhere else

**Navigation**
- New main menu with a banner, tool cards with descriptions, and footer links.
- Tools open in the same window. Middle-click or Ctrl+click opens a separate window.
- Number keys 1 to 6 open tools. Alt+Left / Alt+Right and mouse back / forward navigate.
- Tools keep what you entered when you return to the menu.
- Progress bar for background searches, with pause, cancel and view results.

**Menus and help**
- Dark menus that open on click.
- New and rewritten help windows: controls and navigation, how to use the tools, advanced features, what the
  GPU does and Chart Viewer shortcuts.
- Tooltips across the controls.

**Display and settings**
- Small, Medium and Large font sizes, applied straight away.
- Five languages, applied straight away, in every open window. The language popup has a Restart Now button.
- Foliage and Blast Chamber stay in English in every language, and so do the model and optimiser names.
- Windows and popups open on the monitor you're using and stay on screen.
- Text and window sizing improved on Windows and Linux.
- Settings are remembered between sessions.

**Updates**
- Prompts you in a window you must answer when a newer release is available, with Download, Skip this version and an
  "Update now" menu item.

**Tools added and removed**
- "Coming soon" cards for Dual Core Tools and Ncore VUNTF Tools.
- **Removed:** Trunk Distribution and Credits.

---

## Research Edition (new)
- Separate download that can use an NVIDIA GPU for Branch-and-Bound and Brute Force, 2 to 10 dispensers, with the
  same features as the normal edition: the Light and Kirkwood models, blocked blocks, cleared dispensers
  (searched too), wart occlusion, root popping, post-round growth and Brute Force on Warped. Results match the CPU. Exact Tracking stays on the CPU.
- Large searches can be many times faster. 9 dispenser searches are about 5x faster than before and 10 dispensers
  take a few seconds per layout set. Very large searches can still take hours.

## Other bug fixes
- Fixed a crash when calculating Warped foliage.
- Fixed Warped counting all twisting vines as compostable.
- Fixed Warped composting the twisting vines that drop at 65% instead of 50%. Totals move by about 0.006%.
- Fixed Warped twisting vines spreading over the whole platform and onto blocked blocks: they now stay within 3 blocks of the dispenser (the 7x7 area around it). Warped totals move up by up to about 1%.
- Calculating no longer reorders your dispenser list behind your back.
- Fixed custom huge fungus heatmaps counting about 1% too few wart blocks (a fungus's own stem was blocking
  its own wart blocks).
- Fixed the optimiser returning positions off the platform, and freezing when a dispenser had no free spot.
- Fixed dispensers being unable to move along 1 wide platforms.
- Fixed the optimiser failing with no dispensers placed.
- Fixed the count of optimal designs being overwritten in the alternate placements output.
- Fixed images not being found when launched from another folder.

### Bugs fixed since v1.1.12-beta (by area)

**Optimisers and searches**
- Paused searches no longer block starting another one.
- Branch-and-Bound cancel used to take ages on big searches.
- Simulated Annealing ignored the wart occlusion, root popping and post-round growth options when a minimum Net Bone
  Meal was set, and searched cleared dispensers even with "include cleared" unticked. Its suggested run time now
  follows the model and settings.
- Simulated Annealing now handles layouts over the bone meal limit by scoring them down.
- Alternate layouts only list true ties, no longer move dispensers onto blocked blocks, and blocked dispensers no
  longer fire.
- Brute Force's finish message said "positions" instead of layouts.
- Brute Force and Branch-and-Bound estimates were 2 to 4 times too high on larger and cleared runs.
- Warped Brute Force now uses all CPU cores.
- Finding optimal layouts for the gallery stops after a few seconds on big searches instead of hanging.
- Dropdowns (model, optimiser) no longer reset each other after changing language.

**Layouts and importing**
- Loading a layout drops a blocked block under a dispenser, as placing one does.
- Broken or non-Stemlight YAML used to show raw error text or load bad values.
- Imported layouts now keep their run time.
- Bad or corrupted `.litematic` files give a friendly "not a valid schematic" message (Rates and VRM Decoder).
- Typed Bone Meal values now round half-up.

**Windows and display**
- Windows: result dialogs hid behind other windows, or opened off-screen when the main window was minimised. Long
  messages scroll instead of running off the screen. Popups opened on the wrong monitor and text was too small.
- Windows spread across all monitors on Linux; they now open on the current one.
- The main window drifted when switching screens or opening and closing tools.
- The platform was left off-centre after maximising and restoring.
- The last status message was lost when changing language.
- Help and tooltip popups were broken on Linux. Help dialogs flickered, were off-centre or had blank tooltips, and
  now scroll on small screens.
- Dropdown lists cut off their longest entry at large fonts or with long translations. The main menu banner cut off
  cards on short screens.
- Live view: closes on cancel, keeps every past best, no longer jitters when resized, and the legend lines up.
- "Best:" progress text no longer wraps oddly.
- The gallery froze on 2,000+ layouts, the corner firing-order popup misbehaved, and the Blast Chamber slider lagged
  while dragging.
- Tied layouts with different firing orders were drawn in different board orientations in the gallery.
- A tool that failed to open from a saved state used to take the main menu down. It now opens fresh.
- The Warped / Crimson switch no longer crashes if its image fails to load.
- Chinese main menu descriptions showed in English.
- The Warped optimiser choice was reset.

## Behind the scenes
- Automated tests on GitHub, on Python 3.12 and 3.13.
- Playerless Core Tools split into separate interface and calculation code.
- Smaller heatmap data (15 KB instead of 300 KB).
- Unused dependencies removed.
- Every formula in the maths code points to the paper result it comes from.
- Linux builds now use the system fonts properly.
- Source code reorganised into core, model, optimiser and interface folders.
- Translations are bundled in both the Windows and Linux builds.

---

## v1.1.0 (planned)

Built already, but switched off in v1.0.0 and unlocked in this release.

### Locked dispensers
- Shift+click a placed dispenser to lock it: Unlocked, then Position Locked (outline padlock), then Fully Locked
  (solid padlock), then back.
- A Position Locked dispenser stays on its block, but its firing order can change, and so can its cleared state
  when cleared dispensers are searched.
- A Fully Locked dispenser keeps its block and its cleared state. Only its firing order can change.
- Branch-and-Bound, Brute Force and Simulated Annealing all keep locked dispensers where they are.
- Locks are saved in layouts and shown in the live view.

### Dispenser range
- Search every number of dispensers between two values and get the one best layout, within the bone meal limit.
- Branch-and-Bound shares its best result across every count, so each count gets harder to beat.
- Simulated Annealing adds and removes dispensers as it searches.
- The range is saved in layouts, and the time estimate covers every count.
