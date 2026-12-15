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
- Warped nylium has its own calculations (Branch-and-Bound optimises Warped with the Crimson maths).

### Cleared dispensers
- Now emptied *between* cycles, so the last cycle's growth is no longer wiped.
- New Crimson model: inside the platform a cleared dispenser only produces foliage. On the edge it also grows
  fungi from a side growth dispenser, and a grown stem jams it for the rest of the harvest.
- All foliage broken off a cleared block counts towards composting.
- Works with all three models and every optimiser.
- Explained in tooltips, help windows and the live view.
- Block Stats show whether a cleared dispenser is on the edge or inside, and whether its fungi grow.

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
| **Exact Branch-and-Bound** (new, default) | Finds the true best layout, skipping options that can't win. Supports blocked blocks and cleared dispensers. |
| **Simulated Annealing** (rebuilt) | Quick, flexible search for large platforms. |
| **Exact Brute Force** (new) | Checks every layout and firing order. Supports blocked blocks. |

- Optional search over cleared dispensers, in every optimiser.
- Time estimate before you start, which says when a search is too long to be worth it.
- Pause, resume and cancel, with time remaining. Cancel asks for a second click.
- Searches keep running in the background if you leave the tool.
- A message tells you when a model or optimiser can't handle your layout, and what to switch to.
- Branch-and-Bound skips parts of the search that can't meet the bone meal limit, and says straight away when
  no layout can.
- Time estimates for 8 and 9 dispensers are based on real runs, so they no longer promise minutes for searches
  that take days.

**Simulated Annealing**
- Results can be reproduced.
- Runs for the time you set on any computer. The old "Calibrate Run Time" step is gone.
- Runs several searches side by side and keeps the best.
- Changes one thing at a time and scales to your scores, so it searches far better.
- Suggests a run time for your layout and keeps one you've picked.

**Speed**
- Foliage calculations about 3x faster on Crimson and 2x on Warped.
- Mirrored and rotated layouts are only searched once.
- Branch-and-Bound and Brute Force are split across CPU cores.
- Kirkwood scores firing orders in batches, and the most promising positions are searched first.
- Large searches start much sooner.
- Simulated Annealing scores each step up to 2x faster.

### Live view (new)
- Watch the layouts being tried on the board.
- Graph of the score over the whole run, with every past best, an optional trendline and a rolling average.
- "Ball on a hill" view of the search.
- Bone meal limit markers, pause and cancel buttons, and every parallel search at once.
- Can open automatically when you press Optimise.

### Optimal layouts gallery (new)
- Shows distinct placements that tie for best, not just reordered firing orders.
- Firing order arrows: gold where order matters, green where it doesn't. Overlapping arrows curve.
- Grouped by position, with a sidebar, pages and a resizable grid.
- Reopen it any time from View -> Optimal Layouts.
- Also saved to a text file in the `outputs` folder.

### Heatmap previewer (new)
- Rotatable 3D view of the huge fungus canopy over your platform.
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
- 1 to 5 decimal places.

### Saving and exporting
- **Export your core as a `.litematic`**: filled dispensers, pistons, blocked block markers, growth dispensers
  and signs with its stats.
- Layouts save your settings, including include cleared and run time.
- Shift+click copies and pastes layouts as YAML.
- Useful default file names.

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
- Replaced the six flat 2D spatial heatmaps (Internal, External, Corners, Vines, and both Net and Raw VRM placement charts) with matching 3D visualised slice charts; added the missing Internal (Shroomlights), External (Wart Blocks), Corners (Wart Blocks), Weeping Vines, and Optimal Multi-Block VRM Layout 3D charts; fixed indexing bugs in the VRM charts so they now include floor layer Y=0 and exact Java Edition vines probabilities.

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
- Five languages, applied straight away.
- Windows and popups open on the monitor you're using and stay on screen.
- Text and window sizing improved on Windows and Linux.
- Settings are remembered between sessions.

**Updates**
- Prompts you when a newer release is available, with an option to skip that version.

**Tools added and removed**
- "Coming soon" cards for Dual Core Tools and Ncore VUNTF Tools.
- **Removed:** Trunk Distribution and Credits.

---

## Research Edition (new)
- Separate download that can use an NVIDIA GPU for Branch-and-Bound and Brute Force on Crimson with
  Kirkwood, 2 to 9 dispensers. Results match the CPU.
- Large searches can be many times faster. 8 and 9 dispenser searches can still take hours.

## Other bug fixes
- Fixed a crash when calculating Warped foliage.
- Fixed Warped counting all twisting vines as compostable.
- Fixed custom huge fungus heatmaps counting about 1% too few wart blocks (a fungus's own stem was blocking
  its own wart blocks).
- Fixed the optimiser returning positions off the platform, and freezing when a dispenser had no free spot.
- Fixed dispensers being unable to move along 1 wide platforms.
- Fixed the optimiser failing with no dispensers placed.
- Fixed the count of optimal designs being overwritten in the alternate placements output.
- Fixed images not being found when launched from another folder.

## Behind the scenes
- Automated tests on GitHub, on Python 3.12 and 3.13.
- Playerless Core Tools split into separate interface and calculation code.
- Smaller heatmap data (15 KB instead of 300 KB).
- Unused dependencies removed.
- Every formula in the maths code points to the paper result it comes from.
- Linux builds now use the system fonts properly.
- Source code reorganised into core, maths, optimiser and interface folders.

---

## v1.1.0 (planned)

Already built into v1.0.0 but switched off until this release.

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
