import os
import subprocess
import sys
import time
import itertools

import xlsxwriter
import numpy as np
import tkinter as tk
from tkinter import font

from litemapy import Schematic

from src.Assets import heatmap_loader
from src.Assets.constants import (
    AVG_SHROOMS, AVG_STEMS, AVG_TOP_WART, AVG_WARTS, BLOCK_TYPES, NT_MAX_HT, NT_MAX_RAD,
    NT_MAX_WD, RSF
)
from src.Assets.version import version
from src.Assets.data_classes import PlayerfulCoreOutput, Dimensions

try:
    from ctypes import windll
    windll.shcore.SetProcessDpiAwareness(1)
except (ImportError, AttributeError, OSError):
    pass

program_window_counter = 0
all_program_instances = {}

VALID_ENCODING_BLOCKS = {'minecraft:red_concrete', 'minecraft:blue_concrete',
                         'minecraft:cyan_concrete','minecraft:light_blue_concrete'}
STEMS_SHEET_IDX = 0
SHROOMS_SHEET_IDX = 1

class ToolTip:
    def __init__(self, widget, tooltip_text):
        self.widget = widget
        self.tooltip_text = tooltip_text
        self.tip_window = None
        self.timer = None
        self._bind_ids = [
            ("Enter", self.widget.bind("<Enter>", self.enter, add="+")),
            ("Leave", self.widget.bind("<Leave>", self.leave, add="+")),
            ("ButtonPress", self.widget.bind("<ButtonPress>", self.leave, add="+")),
            ("Destroy", self.widget.bind("<Destroy>", self._on_destroy, add="+")),
        ]

    def enter(self, event):
        if self.tip_window or not self.tooltip_text:
            return
        try:
            if not self.widget.winfo_exists():
                return
            self.timer = self.widget.after(500, self.show_tip, event.x_root, event.y_root)
        except Exception:
            self.timer = None

    def leave(self, event=None):
        if self.timer:
            try:
                self.widget.after_cancel(self.timer)
            except Exception:
                pass
            self.timer = None
        self.hide_tip()

    def _on_destroy(self, event=None):
        self.leave()

    def show_tip(self, x, y):
        """Display text in an opaque tooltip window without waiting on heavy work."""
        self.timer = None
        if self.tip_window or not self.tooltip_text:
            return
        try:
            if not self.widget.winfo_exists():
                return
        except Exception:
            return

        tw = None
        try:
            tw = tk.Toplevel(self.widget)
            self.tip_window = tw
            tw.withdraw()
            tw.configure(bg="#111111")
            tw.wm_overrideredirect(True)
            try:
                tw.attributes("-topmost", True)
            except Exception:
                pass

            try:
                main_font = font.Font(family="Segoe UI", size=int((RSF ** 1.765) * 8))
            except Exception:
                main_font = ("Segoe UI", max(8, int((RSF ** 1.765) * 8)))

            label = tk.Label(
                tw,
                text=self.tooltip_text,
                justify=tk.LEFT,
                bg="#ffffe0",
                fg="#111111",
                relief=tk.SOLID,
                borderwidth=1,
                wraplength=320,
                font=main_font,
            )
            label.pack(ipadx=3, ipady=1)
            tw.update_idletasks()

            if not self.widget.winfo_exists() or not tw.winfo_exists():
                self.hide_tip()
                return

            tip_w = max(1, int(tw.winfo_reqwidth()))
            tip_h = max(1, int(tw.winfo_reqheight()))
            sw = int(tw.winfo_screenwidth())
            sh = int(tw.winfo_screenheight())
            pos_x = max(0, min(int(x) + 14, max(0, sw - tip_w - 8)))
            pos_y = max(0, min(int(y) + 14, max(0, sh - tip_h - 8)))
            tw.wm_geometry(f"+{pos_x}+{pos_y}")
            tw.deiconify()
            tw.lift()
        except Exception:
            if tw is not None:
                try:
                    tw.destroy()
                except Exception:
                    pass
            self.tip_window = None

    def hide_tip(self):
        if self.tip_window:
            try:
                self.tip_window.destroy()
            except Exception:
                pass
            self.tip_window = None

def get_ui_scale(widget=None) -> float:
    """Return physical-pixel UI scale relative to 96 DPI without scaling point fonts."""
    if widget is None:
        return 1.0
    try:
        dpi = float(widget.winfo_fpixels("1i"))
        if dpi <= 0:
            return 1.0
        return max(1.0, min(2.0, dpi / 96.0))
    except Exception:
        return 1.0

def swap_window_menu(window, new_menu=None, prev_menu=None):
    """Attach new_menu (or empty Menu) to host window before destroying prev_menu."""
    try:
        window.config(menu=new_menu if new_menu is not None else "")
    except Exception:
        pass
    if prev_menu is not None and prev_menu is not new_menu:
        try:
            prev_menu.destroy()
        except Exception:
            pass
    return new_menu

def bind_canvas_mousewheel(scope_widget, canvas):
    """Bind cross-platform vertical mousewheel scrolling scoped to scope_widget; returns unbind()."""
    toplevel = scope_widget.winfo_toplevel()
    scope_prefix = str(scope_widget)

    def _scroll(event):
        try:
            if not canvas.winfo_exists() or not canvas.winfo_ismapped():
                return
            widget_path = str(getattr(event, "widget", ""))
            if not (widget_path == scope_prefix or widget_path.startswith(scope_prefix + ".")):
                return
            first, last = canvas.yview()
            if last - first >= 1.0:
                return
            num = getattr(event, "num", None)
            delta = getattr(event, "delta", 0)
            if num == 4 or delta > 0:
                step = -3 if num == 4 else -max(1, abs(int(delta)) // 120)
            elif num == 5 or delta < 0:
                step = 3 if num == 5 else max(1, abs(int(delta)) // 120)
            else:
                return
            canvas.yview_scroll(step, "units")
        except Exception:
            pass

    bindings = []
    for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
        funcid = toplevel.bind(seq, _scroll, add="+")
        bindings.append((seq, funcid))

    def _unbind():
        for seq, funcid in bindings:
            try:
                if toplevel.winfo_exists():
                    toplevel.unbind(seq, funcid)
            except Exception:
                pass

    return _unbind

def create_view_header(parent, title, on_back=None, bg="#191919", bar_bg="#1c1c1c",
                       border_bg="#323231", fg="#F0F0F0", btn_bg="#323231"):
    """Create a dark header strip with an optional 'Back to Menu' button when embedded."""
    bar = tk.Frame(parent, bg=bar_bg, highlightbackground=border_bg, highlightthickness=1)
    if on_back is not None:
        back_btn = tk.Button(
            bar,
            text="\u2190 Back to Menu",
            command=on_back,
            bg=btn_bg,
            fg=fg,
            activebackground="#444443",
            activeforeground=fg,
            relief=tk.RAISED,
            bd=2,
            highlightthickness=0,
            padx=int(RSF * 10),
            pady=int(RSF * 3),
            font=("Segoe UI Semibold", int((RSF ** 1.2) * 10)),
            cursor="hand2",
        )
        back_btn.pack(side=tk.LEFT, padx=(int(RSF * 8), int(RSF * 10)), pady=int(RSF * 6))
    title_lbl = tk.Label(
        bar,
        text=title,
        bg=bar_bg,
        fg=fg,
        font=("Segoe UI Semibold", int((RSF ** 1.2) * 12)),
    )
    title_lbl.pack(side=tk.LEFT, padx=int(RSF * 6), pady=int(RSF * 6))
    return bar

def place_window_safely(window, parent=None, offset_x=24, offset_y=24):
    """Position a child Toplevel window without placing it off-screen or over the taskbar."""
    try:
        window.update_idletasks()
        sw = window.winfo_screenwidth()
        sh = window.winfo_screenheight()
        cur_w = window.winfo_width() if window.winfo_width() > 1 else 0
        cur_h = window.winfo_height() if window.winfo_height() > 1 else 0
        req_w = max(window.winfo_reqwidth(), cur_w, 200)
        req_h = max(window.winfo_reqheight(), cur_h, 150)
        if parent is not None and parent.winfo_exists():
            px = parent.winfo_x() + offset_x
            py = parent.winfo_y() + offset_y
        else:
            px = (sw - req_w) // 2
            py = (sh - req_h) // 2
        px = max(0, min(px, max(0, sw - req_w - 20)))
        py = max(0, min(py, max(0, sh - req_h - 56)))
        window.geometry(f"+{px}+{py}")
    except Exception:
        pass

def resource_path(relative_path):
    """Get absolute path to resource, works for dev (any CWD) and PyInstaller bundles."""
    bundle_dir = getattr(sys, "_MEIPASS", None)
    if bundle_dir is not None:
        return os.path.join(bundle_dir, relative_path)

    cwd_candidate = os.path.abspath(relative_path)
    if os.path.exists(cwd_candidate):
        return cwd_candidate

    repo_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(repo_root, relative_path)

def set_title_and_icon(root, program_name, skip_prg_name=False):
    """Set the title and icon of the tkinter window"""
    version_string = f"Stemlight{version}: "
    root.title(f"{'' if skip_prg_name else version_string}"
               f"{program_name}")
    try:
        # Try to use the .ico file
        icon_path = resource_path('src/Assets/icon.ico')
        root.iconbitmap(icon_path)
    except Exception:
        # If that fails, try to use the .xbm file
        try:
            icon_path = resource_path('src/Assets/icon.xbm')
            root.iconbitmap('@' + icon_path)
        except Exception:
            pass  # If that also fails, don't bother setting an icon

def open_file(path):
    """Open a file with the default program for the current platform"""
    if sys.platform.startswith("win"):
        os.startfile(path)
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])

def _center_dialog_over_parent(dialog, width, height, parent=None):
    """Centre `dialog` over `parent` (or screen when `parent` is None), clamped to safe bounds."""
    sw = int(dialog.winfo_screenwidth())
    sh = int(dialog.winfo_screenheight())
    w = min(int(width), max(200, sw - 16))
    h = min(int(height), max(150, sh - 48))

    use_parent = False
    if parent is not None:
        try:
            if parent.winfo_exists():
                pw = parent.winfo_width()
                ph = parent.winfo_height()
                px = parent.winfo_rootx()
                py = parent.winfo_rooty()
                if (
                    isinstance(pw, (int, float))
                    and isinstance(ph, (int, float))
                    and isinstance(px, (int, float))
                    and isinstance(py, (int, float))
                    and pw > 1
                    and ph > 1
                ):
                    x = int(px) + (int(pw) - w) // 2
                    y = int(py) + (int(ph) - h) // 2
                    use_parent = True
        except Exception:
            use_parent = False

    if not use_parent:
        x = (sw // 2) - (w // 2)
        y = (sh // 2) - (h // 2)

    x = max(0, min(x, max(0, sw - w - 16)))
    y = max(0, min(y, max(0, sh - h - 48)))
    dialog.geometry(f"{w}x{h}+{x}+{y}")


def show_custom_message(
    title,
    message,
    file_path,
    open_button_colour,
    close_button_colour,
    bg_colour,
    fg_colour,
    fg_button_colour,
    parent=None,
    extra_button_text=None,
    extra_button_command=None,
    extra_button_colour=None,
):
    """Show a custom dark-themed file export dialog with Open File, optional 3rd action, and Close."""
    def open_and_close():
        open_file(file_path)
        dialog.destroy()

    def extra_and_close():
        dialog.destroy()
        if extra_button_command is not None:
            extra_button_command()

    dialog = tk.Toplevel(parent) if parent is not None else tk.Toplevel()
    dialog.withdraw()
    dialog.title(title)
    set_title_and_icon(dialog, title, skip_prg_name=True)
    dialog.configure(bg=bg_colour)

    label = tk.Label(
        dialog,
        text=message,
        wraplength=380,
        bg=bg_colour,
        fg=fg_colour,
        font=("Segoe UI", 10),
        justify=tk.LEFT,
    )
    label.pack(padx=14, pady=12)

    button_frame = tk.Frame(dialog, bg=bg_colour)
    button_frame.pack(pady=(0, 12))

    open_fg = fg_button_colour if fg_button_colour is not None else "#111111"
    close_fg = fg_button_colour if fg_button_colour is not None else "#111111"

    open_button = tk.Button(
        button_frame,
        text="Open File",
        command=open_and_close,
        bg=open_button_colour,
        fg=open_fg,
        font=("Segoe UI Semibold", 10),
        relief=tk.RAISED,
        bd=2,
        highlightthickness=0,
        padx=12,
        pady=4,
        cursor="hand2",
    )
    open_button.pack(side=tk.LEFT, padx=6)

    if extra_button_text:
        extra_bg = extra_button_colour if extra_button_colour is not None else "#323231"
        if fg_button_colour is not None:
            extra_fg = fg_button_colour
        elif isinstance(extra_bg, str) and extra_bg.lower() in {
            "#323231", "#1c1c1c", "#191919", "#1f3b4d", "#123524"
        }:
            extra_fg = "#F0F0F0"
        else:
            extra_fg = "#111111"
        extra_button = tk.Button(
            button_frame,
            text=extra_button_text,
            command=extra_and_close,
            bg=extra_bg,
            fg=extra_fg,
            font=("Segoe UI Semibold", 10),
            relief=tk.RAISED,
            bd=2,
            highlightthickness=0,
            padx=12,
            pady=4,
            cursor="hand2",
        )
        extra_button.pack(side=tk.LEFT, padx=6)

    close_button = tk.Button(
        button_frame,
        text="Close",
        command=dialog.destroy,
        bg=close_button_colour,
        fg=close_fg,
        font=("Segoe UI Semibold", 10),
        relief=tk.RAISED,
        bd=2,
        highlightthickness=0,
        padx=12,
        pady=4,
        cursor="hand2",
    )
    close_button.pack(side=tk.LEFT, padx=6)

    dialog.update_idletasks()
    width = max(420, int(label.winfo_reqwidth()) + 28, int(button_frame.winfo_reqwidth()) + 28)
    height = max(180, int(label.winfo_reqheight()) + 90)
    _center_dialog_over_parent(dialog, width, height, parent=parent)

    dialog.bind("<Escape>", lambda _e: dialog.destroy(), add="+")
    if parent is not None:
        dialog.transient(parent)
    else:
        dialog.transient()
    dialog.deiconify()
    dialog.grab_set()
    dialog.wait_window(dialog)


def show_help_dialog(title, message, parent=None, width=580):
    """Display a dark-themed modal help dialog with wide wrapping and safe placement."""
    dialog = tk.Toplevel(parent) if parent is not None else tk.Toplevel()
    dialog.withdraw()
    dialog.title(title)
    set_title_and_icon(dialog, title, skip_prg_name=True)
    dialog.configure(bg="#191919")

    scale = get_ui_scale(parent if parent is not None else dialog)
    pad_x = max(14, int(round(20 * scale)))
    wrap_len = int(round((width - 56) * scale))

    body = tk.Frame(dialog, bg="#191919")
    body.pack(fill=tk.BOTH, expand=True, padx=pad_x, pady=(max(12, int(round(16 * scale))), max(8, int(round(12 * scale)))))

    msg_label = tk.Label(
        body,
        text=message,
        bg="#191919",
        fg="#F0F0F0",
        font=("Segoe UI", 10),
        justify=tk.LEFT,
        anchor="nw",
        wraplength=wrap_len,
    )
    msg_label.pack(fill=tk.BOTH, expand=True)

    button_frame = tk.Frame(dialog, bg="#191919")
    button_frame.pack(fill=tk.X, padx=pad_x, pady=(0, max(10, int(round(14 * scale)))))

    close_button = tk.Button(
        button_frame,
        text="Close",
        command=dialog.destroy,
        bg="#323231",
        fg="#F0F0F0",
        activebackground="#444443",
        activeforeground="#F0F0F0",
        font=("Segoe UI Semibold", 10),
        relief=tk.RAISED,
        bd=2,
        highlightthickness=0,
        padx=14,
        pady=4,
        cursor="hand2",
    )
    close_button.pack(side=tk.RIGHT)

    dialog.update_idletasks()
    dialog_w = max(int(round(width * scale)), int(dialog.winfo_reqwidth()))
    dialog_h = max(180, int(dialog.winfo_reqheight()))
    _center_dialog_over_parent(dialog, dialog_w, dialog_h, parent=parent)

    dialog.bind("<Escape>", lambda _e: dialog.destroy(), add="+")
    dialog.resizable(False, False)
    if parent is not None:
        dialog.transient(parent)
        dialog.grab_set()
    dialog.deiconify()
    try:
        close_button.focus_set()
    except Exception:
        pass
    dialog.wait_window(dialog)
    return dialog

def export_custom_heatmaps(p: Dimensions, des_fungi_grid, output_path: str = r"weighted_fungi_heatmap.xlsx"):
    """
    Export the custom nether tree heatmap data, generated\n 
    from the dispenser placements, to an Excel file.
    Params:
    - p: Dimensions object containing the dimensions of the platform
    - des_fungi_grid: 2D array of the des fungi grid
    """
    try:
        outSheet = []
        outWorkbook = xlsxwriter.Workbook(output_path)
        start_time = time.time()
        
        hf = Dimensions(
            NT_MAX_RAD + p.length + NT_MAX_RAD,
            NT_MAX_RAD + p.width + NT_MAX_RAD
        )
        hf_grids = np.zeros((
            len(BLOCK_TYPES) + 1, 
            hf.length,
            hf.width,
            NT_MAX_HT
        ))
    
        # Iterate through each x,z coord in the nylium grid/platform
        for nylium_x, nylium_z in itertools.product(range(p.length), range(p.width)):
            # Generation order is Stems -> Shrooms -> Warts
            for b in range(len(BLOCK_TYPES)):
                fungus_chance = des_fungi_grid[nylium_x][nylium_z]
                # Iterate through each x,y,z coord relative to the fungi
                y_range, z_range, x_range = range(NT_MAX_HT), range(NT_MAX_WD), range(NT_MAX_WD)
                for y, z, x in itertools.product(y_range, z_range, x_range):
                    col = x + (NT_MAX_WD * z)
                    row = NT_MAX_HT - 1 - y
                    
                    weighted_chance = fungus_chance * get_cell_value(b, row, col)
                    curr = hf_grids[3][nylium_x + x][nylium_z + z][y]

                    gen_chance = (1 - curr) * weighted_chance
                    hf_grids[b][nylium_x + x][nylium_z + z][y] += gen_chance
                    hf_grids[3][nylium_x + x][nylium_z + z][y] += gen_chance

        # Write data to Excel file for each block type
        y_range, z_range, x_range = range(NT_MAX_HT), range(hf.width), range(hf.length)
        for b, block_type in enumerate(BLOCK_TYPES):   # 0 = stems, 1 = shrooms, 2 = vrm0/warts
            outSheet.append(outWorkbook.add_worksheet(block_type))
            for y, z, x in itertools.product(y_range, z_range, x_range):
                col = z + (hf.width * x)
                row = NT_MAX_HT - 1 - y
                heatmap_data_point = hf_grids[b][x][z][y]
                outSheet[b].write(row, col, heatmap_data_point)
                        
        end_time = time.time()
        elapsed_time = end_time - start_time
        print(f"Heatmap data calculated and output to excel file in {elapsed_time} seconds")
        outWorkbook.close()
        return 0
    except Exception as e:
        print(f"Error occurred whilst exporting heatmaps: {e}")
        return e

def comp_probability(success_chance, attempts):
    """
    Calculate the probability of an event not happening after a given number of attempts."""
    return 1 - (1 - success_chance) ** attempts

def stems_and_shrooms(average_stems, average_shroomlights, 
                        row2, col2, hat_cycles2, trunk_cycles2):
    """
    Computes the instantaneous value of the average stems and shroomlights of the layout
    """
    average_stems += comp_probability(
        get_cell_value(0, row2, col2), trunk_cycles2) / trunk_cycles2  # 0: stem heatmap
    
    average_shroomlights += comp_probability(
        get_cell_value(1, row2, col2), hat_cycles2) / hat_cycles2 # 1: shroomlight heatmap
    
    return average_stems, average_shroomlights

def schem_layout_to_rates_data(path, hat_cycles, trunk_cycles):
    """A helper function that takes an input of a 7x27x7 (XYZ) schematic in the .litematic format, representing the blocks a
    given nether tree farm layout harvests per cycle, and decodes the 3D data inside that file to compare it to
    pre-calculated heatmaps in a .xlsx file to work out the average stems, shroomlights and wart blocks harvested per cycle
    for that nether tree farm layout"""
    
    # To fix empty input bug
    if path == '':
        path = resource_path('src/Assets/empty_layout.litematic')

    schem = Schematic.load(path)
    reg = list(schem.regions.values())[0]

    start_time = time.time()
    # Skipping unnecessary calculations if layout schematic is empty
    if schem == 'empty_layout.litematic':
        end_time = time.time()
        elapsed_time = end_time - start_time
        print("\nElapsed time:", elapsed_time, "seconds")
        return 0, 0, 0, 0, 0, 0

    Xrange, Yrange, Zrange = reg.xrange(), reg.yrange(), reg.zrange()
    avg_shroomlights, avg_wart_blocks, avg_stems = 0, 0, 0
    valid_encoding_blocks = {'minecraft:red_concrete', 'minecraft:blue_concrete',
                             'minecraft:cyan_concrete', 'minecraft:light_blue_concrete'}
    for y in Yrange:
        for x in Xrange:
            for z in Zrange:
                block = reg.getblock(x, y, z)
                X, Y, Z = x, y, z
                if min(Xrange) < 0:
                    X += NT_MAX_WD - 1
                if min(Yrange) < 0:
                    Y += NT_MAX_HT - 1
                if min(Zrange) < 0:
                    Z += NT_MAX_WD - 1

                # 3D data is stored in 'slices' on a 2D spreadsheet, hence some math is needed to convert between them
                col = X + (NT_MAX_WD * Z)
                row = NT_MAX_HT - 1 - Y

                # Setting vrm value
                if block.blockid not in valid_encoding_blocks:
                    continue
                elif block.blockid == "minecraft:red_concrete":
                    vrm = 0
                elif block.blockid == "minecraft:blue_concrete":
                    vrm = 1
                elif block.blockid == "minecraft:cyan_concrete":
                    vrm = 2
                elif block.blockid == "minecraft:light_blue_concrete":
                    vrm = 3

                # Calculating stems and shroomlight values
                avg_stems, avg_shroomlights = stems_and_shrooms(
                    avg_stems, avg_shroomlights, row, col, hat_cycles, trunk_cycles)
                # Calculating wart block values
                if X == 0 and Z == 0:
                    avg_wart_blocks += comp_probability(
                        get_cell_value(vrm + 2, row, col), trunk_cycles) / trunk_cycles
                else:
                    avg_wart_blocks += comp_probability(
                        get_cell_value(vrm + 2, row, col), hat_cycles) / hat_cycles

    # Finding the efficiencies of the layout factoring in the varying cycles
    stem_E = (avg_stems / AVG_STEMS) / trunk_cycles
    shroomlight_E = (avg_shroomlights / AVG_SHROOMS) / hat_cycles
    wart_block_E = ((avg_wart_blocks / AVG_WARTS ** 2) * 
                    ((AVG_WARTS - AVG_TOP_WART) / hat_cycles + 
                    AVG_TOP_WART / trunk_cycles))

    print("Elapsed time:", time.time() - start_time, "seconds")

    return avg_stems, avg_shroomlights, avg_wart_blocks, stem_E, shroomlight_E, wart_block_E

def get_cell_value(sheet_name: int, row_number: int, column_number: int) -> float:
    """
    Return the value of the cell at the given row and column in the given sheet.
    """
    return heatmap_loader.heatmap_array[sheet_name][row_number][column_number]

def schem_layout_to_efficiency_and_vrms(path: str | None) -> PlayerfulCoreOutput:
    """
    A helper function that takes an input of a 7x27x7 (XYZ) schematic in the .litematic format, representing the blocks a
    given nether tree farm layout harvests per cycle, and decodes the 3D data inside that file to compare it to
    pre-calculated heatmaps in a python array to work out the average stems, shroomlights and wart blocks harvested per
    cycle for that nether tree farm layout.
    For more info on how this & the heatmaps were made visit the huge fungi huggers discord: https://discord.gg/EKKkyfcPPV
    """
    
    # To fix empty input bug
    if path == '':
        path = resource_path('src/Assets/empty_layout.litematic')
    schem = Schematic.load(path)
    reg = list(schem.regions.values())[0]

    # start tracking time
    start_time = time.time()

    # initialising values
    Xrange, Yrange, Zrange = reg.xrange(), reg.yrange(), reg.zrange()
    out = PlayerfulCoreOutput(0, 0, 0, 0, 0, 0, 0, 0, 0, 0)

    for y in Yrange:
        for x in Xrange:
            for z in Zrange:
                block = reg.getblock(x, y, z)

                X, Y, Z = x, y, z
                if min(Xrange) < 0:
                    X += NT_MAX_WD - 1
                if min(Yrange) < 0:
                    Y += NT_MAX_HT - 1
                if min(Zrange) < 0:
                    Z += NT_MAX_WD - 1

                if block.blockid != "minecraft:air":
                    # 3D data is stored in a excel spreadsheet format in a 3D array,
                    # hence some math is needed to convert between them
                    col = X + (NT_MAX_WD * Z)
                    row = NT_MAX_HT - 1 - Y
                    if block.blockid not in VALID_ENCODING_BLOCKS:
                        continue
                    elif block.blockid == "minecraft:red_concrete":  # vrm 0
                        vrm = 2
                        if get_cell_value(vrm, row, col) > 0:
                            out.vrm0s += 1
                    elif block.blockid == "minecraft:blue_concrete":  # vrm 1
                        vrm = 3
                        if get_cell_value(vrm, row, col) > 0:
                            out.vrm1s += 1
                    elif block.blockid == "minecraft:cyan_concrete":  # vrm 2
                        vrm = 4
                        if get_cell_value(vrm, row, col) > 0:
                            out.vrm2s += 1
                    elif block.blockid == "minecraft:light_blue_concrete":  # vrm 3
                        vrm = 5
                        if get_cell_value(vrm, row, col) > 0:
                            out.vrm3s += 1
                    # calculating average stem, shroomlight and wart block values
                    out.avg_stems += get_cell_value(STEMS_SHEET_IDX, row, col)
                    out.avg_shrooms += get_cell_value(SHROOMS_SHEET_IDX, row, col)
                    out.avg_warts += get_cell_value(vrm, row, col)

    out.stems_effic = out.avg_stems / AVG_STEMS
    out.shrooms_effic = out.avg_shrooms / AVG_SHROOMS
    out.wb_per_fungus = out.avg_warts / AVG_WARTS
    # wart blocks max doesn't take into account vrm and the actual max warts including VRM is around 82 but that's infeasible in reality

    print(f"Elapsed time: {time.time() - start_time} seconds")
    return out

def create_dispenser_distribution(size):
    """Create the dispenser distribution matrix for foliage generated after bone-mealing nylium.
    \n Note that the matrix is padded with 0's surrounding the centred distribution for sizes > 5"""
    # Selection probabilities for blocks offset around a centred dispenser on a 5x5 grid of nylium
    sp = [
        0.10577931226910778, 0.20149313967509574,
        0.28798973593014715, 0.3660553272880777,
        0.4997510328685407, 0.6535605838853813
    ]
    
    dist_5x5 = np.array([
        [sp[0], sp[1], sp[2], sp[1], sp[0]],
        [sp[1], sp[3], sp[4], sp[3], sp[1]],
        [sp[2], sp[4], sp[5], sp[4], sp[2]],
        [sp[1], sp[3], sp[4], sp[3], sp[1]],
        [sp[0], sp[1], sp[2], sp[1], sp[0]],
    ])
    
    padded_dist = np.zeros((size, size))
    # Find the start indices for centering the 5x5 matrix within the SIZE x SIZE matrix
    offset = (size - 5) // 2
    # Insert the 5x5 matrix into the SIZE x SIZE matrix
    padded_dist[offset:offset+5, offset:offset+5] = dist_5x5
    
    return padded_dist