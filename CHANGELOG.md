# Changelog

## v1.0.0 (changes since v1.1.12-beta)

Stemlight's first full release. The version number starts again at 1.0.0.

### Highlights
- Everything now runs in one window, with a new main menu.
- Playerless Core Tools has been rebuilt, with exact optimisers, two new foliage models and a live view.
- Available in English, Spanish, Chinese, German and Swedish.
- A new Research Edition can search on an NVIDIA graphics card.

### Main menu and general
- New main menu with a banner, tool cards with descriptions, and footer links.
- Tools open in the same window. Middle-click or Ctrl+click opens a separate window.
- Number keys 1 to 6 open tools. Alt+Left / Alt+Right and the mouse back and forward buttons navigate.
- Tools keep what you entered when you return to the menu.
- Optimisations keep running in the background, with a progress bar on the main menu.
- Small, Medium and Large font sizes, applied straight away.
- Language menu, applied straight away.
- Dark menus and dropdowns that open on click.
- Windows and popups open on the monitor you're using and stay on screen.
- Settings are remembered between sessions.
- Prompts you when a newer release is available, with an option to skip that version.
- Tools renamed: Farm Rates & Efficiency is now **Playerful Core Tools**.
- "Coming soon" cards for Dual Core Tools and Ncore VUNTF Tools.
- **Removed:** Trunk Distribution and Credits.

### Playerless Core Tools

**Foliage models**
- New Kirkwood and Exact Tracking models, alongside Light. They account for overlapping dispensers.
- Setting for how much of the foliage you collect.
- New model for cleared dispensers on Crimson: inside the platform they only produce foliage. On the edge they
  also grow fungi from a side growth dispenser, and a grown stem jams them.
- Cleared dispensers are now emptied between cycles instead of after the last one.

**Optimisers**
- New Exact Branch-and-Bound and Exact Brute Force modes, which find the true best layout.
- Simulated annealing rebuilt: repeatable, follows the run time you set and runs several searches at once.
- Searches use multiple CPU cores and are much faster.
- Pause, resume, cancel and time remaining.
- Time estimates before you start, and a suggested annealing run time.
- Optional search over cleared dispensers (annealing and brute force).
- Brute force supports blocked blocks.

**Live view**
- Watch the layouts being tried, with a score graph, optional trendline and rolling average.
- Ball on a hill view, bone meal limit markers, and a view of every parallel search at once.

**Layouts and results**
- Gallery of equally optimal layouts with firing order arrows, grouped by position.
- Click a dispenser's number to change the firing order.
- Bone meal per fungus slider with a bar showing the range that changes the result. It can be switched off.
- Typeable bone meal and blast chamber values.
- Interactive 3D and 2D heatmap preview.
- Export your core as a `.litematic` with dispensers, pistons and stat signs.
- Copy and paste layouts as YAML.
- Outputs and block stats can be selected and copied.
- Grid zoom, platforms up to 11x11, and collapsible side panels.

### Playerful Core Tools
- Layer by layer preview of your encoded layout.
- Drag and drop a `.litematic` onto the tool (Windows).
- Invalid schematics are rejected with a reason instead of giving wrong numbers.
- The schematic picker starts in your `.minecraft/schematics` folder.
- Trunk harvest layers up to 26, defaulting to 13.
- Fixed rates over harvest periods, the schematic trunk column and input handling.

### VRM Decoder
- Renamed from the layout efficiency calculator.
- Invalid schematics are rejected with a reason.
- Fixed rounded heatmap values skewing efficiencies.

### Chart Viewer
- Rebuilt as a photo library with thumbnails, categories and search.
- Separate viewer with zoom, rotate, save and previous / next.

### Research Edition (new)
- Separate download that can use an NVIDIA GPU for Branch-and-Bound and Brute Force on Crimson with
  Kirkwood, 2 to 7 dispensers. Results match the CPU.

### Fixes
- Fixed a crash when calculating Warped foliage.
- Fixed Warped counting all twisting vines as compostable.
- Fixed the optimiser returning positions off the platform, and freezing when a dispenser had no free spot.
- Fixed dispensers being unable to move along 1 wide platforms.
- Fixed the count of optimal designs being overwritten in the alternate placements output.

### Behind the scenes
- Automated tests on GitHub.
- Playerless Core Tools split into separate interface and calculation code.
- Linux builds now use the system fonts properly.
