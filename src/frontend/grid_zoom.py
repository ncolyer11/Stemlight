class GridZoomMixin:
    def _on_grid_content_configure(self, _event=None):
        self._center_grid_in_canvas()

    def _center_grid_in_canvas(self, event=None):
        try:
            cw = event.width if event else self.grid_canvas.winfo_width()
            ch = event.height if event else self.grid_canvas.winfo_height()
            rw = self.grid_holder.winfo_reqwidth()
            rh = self.grid_holder.winfo_reqheight()
            x = max(0, (cw - rw) // 2)
            y = max(0, (ch - rh) // 2)
            self.grid_canvas.coords(self.grid_window_id, x, y)
            # The region always covers the whole canvas: a smaller one leaves the view stuck off
            # centre after the window is maximised and restored
            self.grid_canvas.configure(scrollregion=(0, 0, max(cw, rw), max(ch, rh)))
            if rw <= cw:
                self.grid_canvas.xview_moveto(0)
            if rh <= ch:
                self.grid_canvas.yview_moveto(0)
        except Exception:
            pass

    def set_grid_zoom(self, zoom: float):
        """Set grid tile zoom factor (0.5x..2.0x) and rebuild crisp MC tiles."""
        clamped = round(max(0.5, min(2.0, float(zoom))), 2)
        self._grid_zoom = clamped
        self.grid_zoom_var.set(f"{int(round(clamped * 100))}%")
        self._refresh_grid_tile_images()
        self._center_grid_in_canvas()

    def _adjust_grid_zoom(self, delta: float):
        self.set_grid_zoom(self._grid_zoom + delta)

    def _on_grid_ctrl_wheel(self, event=None):
        if event is None:
            return "break"
        num = getattr(event, "num", None)
        delta = getattr(event, "delta", 0)
        if num == 4 or delta > 0:
            self._adjust_grid_zoom(0.1)
        elif num == 5 or delta < 0:
            self._adjust_grid_zoom(-0.1)
        return "break"

    def _bind_grid_zoom_wheel(self, scope_widget):
        try:
            toplevel = scope_widget.winfo_toplevel()
        except Exception:
            return None
        scope_prefix = str(scope_widget)

        def _handler(event):
            try:
                if not scope_widget.winfo_exists() or not scope_widget.winfo_ismapped():
                    return
                widget_path = str(getattr(event, "widget", ""))
                if widget_path and scope_prefix and not (
                    widget_path == scope_prefix or widget_path.startswith(scope_prefix + ".")
                ):
                    return
            except Exception:
                pass
            return self._on_grid_ctrl_wheel(event)

        bindings = []
        for seq in ("<Control-MouseWheel>", "<Control-Button-4>", "<Control-Button-5>"):
            try:
                fid = toplevel.bind(seq, _handler, add="+")
                bindings.append((seq, fid))
            except Exception:
                pass

        def _unbind():
            for seq, fid in bindings:
                try:
                    if toplevel.winfo_exists():
                        toplevel.unbind(seq, fid)
                except Exception:
                    pass

        return _unbind
