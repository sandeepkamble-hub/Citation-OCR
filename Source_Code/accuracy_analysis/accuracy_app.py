"""Prodocs Citation Quality Analysis - three sections: Quality Analysis (accuracy), Speed Analysis, Volume Analysis.

Quality Analysis compares the OCR CSV with the QC Over CSV of a batch.

Shows the accuracy of every field (field level and character level), the average over all fields, and the images, either
all of them or only the images where something was changed. Both CSVs and the images are only read.
Everything stays on this PC.
"""
import sys
import traceback
from datetime import datetime
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
import accuracy_core as ac  # noqa: E402  (also puts the core and review_application folders on the path)
import app_config as cfg  # noqa: E402
import phases  # noqa: E402
import qc_core as qc  # noqa: E402
import speed_core as sp  # noqa: E402
import volume_core as vc  # noqa: E402
from qc_app import Viewer  # noqa: E402

INK, MUTED, LINE, BG, WHITE, PANEL = "#1f2328", "#6b7480", "#c4cddc", "#e3e8f1", "#ffffff", "#f5f3ec"
DARK_BLUE, GREEN, ORANGE, RED = "#0b2e6f", "#16a34a", "#c2410c", "#d0342c"
PAGE_BORDER = "#5c6f96"   # the border round every analysis page
BORDER = "#aab4c8"      # the visible border of a chart panel
BAR_BLUE = "#2563eb"   # the bars of the accuracy chart
FONT = "Segoe UI"
CHART_TITLE_FONT = (FONT, 12, "bold")
ORANGE_BAR = "#f59e0b"   # the marker of the chosen section in the side menu
TARGET = 90.0   # the formal acceptance target for every field (percent)
HELP_TEXT = (
    "How the accuracy is worked out\n\n"
    "Option 2 (OCR QC'd data): the QC person's value (QC Over file) is taken as the correct value.\n"
    "Option 1 (Final output): the value in the Final output text file is taken as the correct value. The file is read "
    "by the column positions of the Output Layout sheet. Values are compared in upper case, cut to the width of the "
    "Final output field (for example Make 7, Model 3), and 'no value' forms are treated as equal (date 999999 = blank, "
    "height / weight 000 = blank). Traffic and NonTraffic have no field to compare in the Final output and are left "
    "out of the figures. The batch header record (00000000) is not counted.\n\n"
    "Field level: a field is correct when the OCR value is exactly the QC value (blank and blank is correct). "
    "Field accuracy = correct images / compared images. 'Where a value exists' leaves out the images where the field "
    "is blank in both files.\n\n"
    "Character level: the number of single characters that must be inserted, deleted or changed to turn the OCR value "
    "into the QC value. Character accuracy = 1 - changes / characters, where the characters of a value are counted as "
    "the longer of the two values.\n\n"
    "Average = the mean of the 21 field accuracies. Fields below 90% (the target) are shown in red.\n\n"
    "The batch header image (00000000) has no data and is not counted. The accuracy always uses all the compared "
    "images; the 'Only images with a change' choice only filters the image list."
)


def write_crash_log(text):
    try:
        path = cfg.APP_DIR / "accuracy_crash_log.txt"
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(f"--- {datetime.now():%Y-%m-%d %H:%M:%S} ---\n{text}\n")
        return path
    except OSError:
        return None


def resource(name):
    base = Path(getattr(sys, "_MEIPASS", HERE))
    return base / "assets" / name


# ---------------------------------------------------------------- style B: glossy gradients and rounded corners
_GLOSS = {}


def _hex(colour):
    colour = colour.lstrip("#")
    return tuple(int(colour[i:i + 2], 16) for i in (0, 2, 4))


def gloss_image(width, height, top, bottom, border=None, radius=10, shadow=0):
    """A rounded card or button picture with a top-to-bottom gradient, a white shine line and (optionally) a soft shadow.
    Returns a PhotoImage, or None when Pillow is not available (the callers then use flat widgets)."""
    key = (width, height, top, bottom, border, radius, shadow)
    if key in _GLOSS:
        return _GLOSS[key]
    try:
        from PIL import Image, ImageDraw, ImageFilter, ImageTk
    except Exception:
        return None
    scale = 3
    w, h = max(8, width), max(8, height)
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    body_h = h - shadow
    if shadow:
        mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(mask).rounded_rectangle((2, shadow, w - 3, h - 1), radius=radius, fill=110)
        shade = Image.new("RGBA", (w, h), (15, 35, 80, 255))
        shade.putalpha(mask.filter(ImageFilter.GaussianBlur(2)))
        out.alpha_composite(shade)
    grad = Image.new("RGBA", (w, body_h))
    draw = ImageDraw.Draw(grad)
    (r1, g1, b1), (r2, g2, b2) = _hex(top), _hex(bottom)
    for y in range(body_h):
        t = y / max(1, body_h - 1)
        draw.line((0, y, w, y), fill=(round(r1 + (r2 - r1) * t), round(g1 + (g2 - g1) * t), round(b1 + (b2 - b1) * t), 255))
    big = Image.new("L", (w * scale, body_h * scale), 0)
    ImageDraw.Draw(big).rounded_rectangle((0, 0, w * scale - 1, body_h * scale - 1), radius=radius * scale, fill=255)
    mask = big.resize((w, body_h), Image.LANCZOS)
    card = Image.new("RGBA", (w, body_h), (0, 0, 0, 0))
    card.paste(grad, (0, 0), mask)
    line = ImageDraw.Draw(card)
    line.line((radius, 1, w - radius, 1), fill=(255, 255, 255, 190))          # the shine along the top edge
    if border:
        edge = Image.new("L", (w * scale, body_h * scale), 0)
        ImageDraw.Draw(edge).rounded_rectangle((0, 0, w * scale - 1, body_h * scale - 1), radius=radius * scale,
                                               outline=255, width=scale)
        edge = edge.resize((w, body_h), Image.LANCZOS)
        card.paste(Image.new("RGBA", (w, body_h), _hex(border) + (255,)), (0, 0), edge)
    out.alpha_composite(card, (0, 0))
    photo = ImageTk.PhotoImage(out)
    _GLOSS[key] = photo
    return photo


def gloss_bar(canvas, x0, y0, x1, y1, base, light, horizontal=True):
    """A bar with a glossy highlight: a lighter band along its top (horizontal bar) or left side (column)."""
    canvas.create_rectangle(x0, y0, x1, y1, fill=base, outline="")
    if horizontal:
        band = y0 + max(1, (y1 - y0) * 0.45)
        canvas.create_rectangle(x0, y0, x1, band, fill=light, outline="")
        canvas.create_line(x0, y0, x1, y0, fill="#ffffff")
    else:
        band = x0 + max(1, (x1 - x0) * 0.4)
        canvas.create_rectangle(x0, y0, band, y1, fill=light, outline="")


class TileText:
    """The value / caption of a figure card. It behaves like a label (configure, cget) and redraws the card."""

    def __init__(self, card, text, fg):
        self.card, self.text, self.fg = card, text, fg

    def configure(self, **kw):
        if "text" in kw:
            self.text = str(kw["text"])
        if "fg" in kw:
            self.fg = kw["fg"]
        self.card.draw()

    config = configure

    def cget(self, name):
        return {"text": self.text, "fg": self.fg}.get(name, "")

    def __getitem__(self, name):
        return self.cget(name)

    def __getattr__(self, name):           # winfo_rootx and so on: ask the card itself
        return getattr(self.card.canvas, name)


class FigureCard:
    """One glossy rounded card with a coloured top edge, a big figure and a caption (drawn on one canvas)."""

    def __init__(self, tk, parent, caption, colour):
        self.canvas = tk.Canvas(parent, bg=parent["bg"], highlightthickness=0, height=82)
        self.colour = colour
        self.value, self.caption = TileText(self, "–", colour), TileText(self, caption, MUTED)
        self.canvas.bind("<Configure>", lambda _e: self.draw())

    def draw(self):
        canvas = self.canvas
        canvas.delete("all")
        width, height = canvas.winfo_width(), canvas.winfo_height()
        if width < 30 or height < 30:
            return
        picture = gloss_image(width - 2, height - 2, "#ffffff", "#e8edf6", border="#b9c2d3", radius=10, shadow=4)
        if picture is not None:
            canvas.create_image(1, 0, image=picture, anchor="nw")
        else:
            canvas.create_rectangle(1, 1, width - 2, height - 4, fill=WHITE, outline="#b9c2d3")
        canvas.create_rectangle(10, 3, width - 10, 6, fill=self.colour, outline="")
        canvas.create_text(14, 30, anchor="w", text=self.value.text, font=(FONT, 18, "bold"), fill=self.value.fg)
        canvas.create_text(14, 58, anchor="w", text=self.caption.text, font=(FONT, 9), fill=self.caption.fg)


class CellTable:
    """A table drawn with labels, so that single cells can be red (a Treeview can only colour a whole row).
    `columns` = [(key, title, width, anchor)]; add rows with add(); call render() once. rows / red / tags keep what is shown."""

    def __init__(self, tk, ttk, parent, columns):
        self.tk, self.columns = tk, [c[0] for c in columns]
        self.heads = columns
        self.rows, self.red, self.tags = [], [], []
        self.frame = tk.Frame(parent, bg=WHITE)
        self.canvas = tk.Canvas(self.frame, bg=WHITE, highlightthickness=0)
        vertical = ttk.Scrollbar(self.frame, orient="vertical", command=self.canvas.yview)
        across = ttk.Scrollbar(self.frame, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=vertical.set, xscrollcommand=across.set)
        vertical.pack(side="right", fill="y")
        across.pack(side="bottom", fill="x")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner = tk.Frame(self.canvas, bg=WHITE)
        self.window = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda _e: self._resize())
        self.canvas.bind("<Configure>", lambda _e: self._resize())
        for widget in (self.canvas, self.inner):
            widget.bind("<MouseWheel>", lambda e: self.canvas.yview_scroll(-1 if e.delta > 0 else 1, "units"))

    def add(self, values, red=(), tag=None):
        """One row of display text; `red` = positions of the cells that are shown in red; tag 'average' = highlighted line."""
        self.rows.append(tuple(values))
        self.red.append(set(red))
        self.tags.append(tag)

    def _resize(self):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        self.canvas.itemconfigure(self.window, width=max(self.canvas.winfo_width(), self.inner.winfo_reqwidth()))

    def render(self):
        tk = self.tk
        for child in self.inner.winfo_children():
            child.destroy()
        for col, (_key, title, width, anchor) in enumerate(self.heads):
            self.inner.columnconfigure(col, minsize=width, weight=1 if col else 0)
            tk.Label(self.inner, text=title, font=(FONT, 10, "bold"), bg="#d7deec", fg=INK, anchor=anchor, padx=8, pady=5,
                     wraplength=max(60, width - 16), justify="right" if anchor == "e" else "left").grid(
                row=0, column=col, sticky="nsew")
        for r, values in enumerate(self.rows, 1):
            highlight = self.tags[r - 1] == "average"
            for col, text in enumerate(values):
                red = col in self.red[r - 1]
                tk.Label(self.inner, text=text, anchor=self.heads[col][3], padx=8, pady=2,
                         bg="#dde8fb" if highlight else WHITE, fg=RED if red else INK,
                         font=(FONT, 10, "bold" if highlight or red else "normal")).grid(row=r, column=col, sticky="nsew")
        for label in self.inner.winfo_children():
            label.bind("<MouseWheel>", lambda e: self.canvas.yview_scroll(-1 if e.delta > 0 else 1, "units"))
        self._resize()


class AccuracyApp:
    def __init__(self, root, source="central", auto_start=False):
        import tkinter as tk
        from tkinter import ttk

        self.tk, self.ttk, self.root = tk, ttk, root
        root.title(f"Prodocs Citation Quality Analysis  -  {cfg.COMPANY_NAME}")
        width, height = min(1400, root.winfo_screenwidth() - 20), min(860, root.winfo_screenheight() - 80)
        root.geometry(f"{width}x{height}+0+0")
        root.minsize(min(1000, width), min(640, height))
        try:
            root.state("zoomed")
        except Exception:
            pass
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.source_var = tk.StringVar(value=source)   # "central" = the company network folder (default), "local" = C:\Citations_new
        self.images_var = tk.StringVar(value=str(self.roots()[3]))
        self.only_changed = tk.BooleanVar(value=False)
        self.only_checked = tk.BooleanVar(value=False)
        self.phase_var = tk.StringVar(value=phases.PHASE1.name)    # the phase to analyse (owner 2026-12-17)
        self.mode_var = tk.StringVar(value="final")   # "final" = compare with the Final output (default), "qc" = with the QC'd data
        self.mode = "final"
        self.from_var, self.to_var = tk.StringVar(), tk.StringVar()    # CSV date range of the batch list (dd-mm-yyyy)
        self.sum_from, self.sum_to = tk.StringVar(), tk.StringVar()    # date range of the Summary tab
        self.batch_days = {}                                           # batch -> date of its OCR CSV (YYYY-MM-DD)
        self.ticked, self.all_var = set(), tk.BooleanVar(value=False)   # batches with a tick in the list
        self.all_entries, self.entries, self.pairs, self.stats_by_batch, self.total_stats = {}, {}, [], {}, []
        self.image_folders, self.row_counts = {}, {}
        self.shown, self.review_frame, self.index_cache = [], None, {}
        self.sorting = {}   # table name -> (column, descending); a click on a heading sorts, a second click reverses
        self.section, self.speed_frame, self.volume_frame = "quality", None, None
        self.speed_loaded = self.volume_loaded = False
        self.speed_all, self.speed_rows, self.volume_all, self.volume_rows = [], [], [], []
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Treeview", rowheight=24, font=(FONT, 10), background=WHITE, fieldbackground=WHITE,
                        borderwidth=0, relief="flat")
        style.configure("Treeview.Heading", font=(FONT, 10, "bold"), relief="flat", borderwidth=0, background="#d7deec",
                        foreground=INK, padding=(6, 5))
        style.map("Treeview.Heading", background=[("active", "#c8d1e3")], relief=[("pressed", "flat"), ("active", "flat")])
        for scroll_style in ("Vertical.TScrollbar", "Horizontal.TScrollbar"):
            style.configure(scroll_style, relief="flat", borderwidth=0, background="#c9ced6", troughcolor="#f1f2f5",
                            arrowcolor=MUTED, bordercolor="#f1f2f5", lightcolor="#c9ced6", darkcolor="#c9ced6")
        style.configure("TNotebook", borderwidth=0, background=BG, tabmargins=(0, 0, 0, 0))
        style.configure("TNotebook.Tab", font=(FONT, 10, "bold"), padding=(18, 8), borderwidth=0, background="#d3dae8",
                        foreground="#44506a", lightcolor="#d3dae8", bordercolor="#b9c2d3")
        style.map("TNotebook.Tab", background=[("selected", DARK_BLUE)], foreground=[("selected", WHITE)],
                  lightcolor=[("selected", DARK_BLUE)], bordercolor=[("selected", DARK_BLUE)])
        style.map("Treeview", background=[("selected", DARK_BLUE)], foreground=[("selected", WHITE)])
        root.bind_all("<Button-1>", self.close_calendar, add="+")      # a click anywhere else closes the calendar
        root.bind_all("<Escape>", lambda _e: self.close_calendar(), add="+")
        self.shell = tk.Frame(root, bg=BG)
        self.shell.pack(fill="both", expand=True)
        self._sidebar(self.shell)
        self.content = tk.Frame(self.shell, bg=BG)
        self.content.pack(side="left", fill="both", expand=True)
        self.quality_host = tk.Frame(self.content, bg=BG)
        self.setup_frame = self._setup_screen()
        self.show_section("quality")
        self.auto_summary_range = None
        if auto_start:                                     # open straight on the Summary of this month (owner 2026-12-22)
            root.after(150, self.auto_analyse)

    def auto_analyse(self, source="central"):
        """Central folder, Final output comparison, every Ready batch of this month (1st of the month to today): the Summary
        page opens at once, without choosing batches. The setup page stays one click away."""
        from datetime import date

        today = date.today()
        first, last = today.replace(day=1).strftime("%d-%m-%Y"), today.strftime("%d-%m-%Y")
        self.source_var.set(source)
        self.mode_var.set("final")
        self.from_var.set(first)
        self.to_var.set(last)
        self.setup_message.configure(text="Reading this month's batches from the central folder ...")
        self.root.update()
        self.refresh_batches()
        self.select_all()
        if not any(self._ready(e) for e in self.entries.values()):
            note = self.setup_message.cget("text") or "No batch of this month has both its OCR CSV and its Final output file yet."
            self.setup_message.configure(text=note + "  Choose the dates and batches, then press Show analysis.")
            return
        self.auto_summary_range = (first, last)
        self.analyse()

    # ================================================================ side menu and sections
    def _logo(self, parent, width, bg=WHITE):
        try:
            from PIL import Image, ImageTk

            logo = Image.open(resource("prodocs_logo.jpg"))
            logo = logo.resize((width, round(width * logo.height / logo.width)), Image.LANCZOS)
            photo = ImageTk.PhotoImage(logo)
            label = self.tk.Label(parent, image=photo, bg=bg)
            label.image = photo
            return label
        except Exception:
            return self.tk.Label(parent, text="prodocs", font=(FONT, 16, "bold"), bg=bg, fg=INK)

    def _btn(self, parent, text, command, pri=False, **kw):
        """A glossy rounded button (style B). pri=True: the navy main button."""
        import tkinter.font as tkfont

        pady = kw.pop("pady", 5)
        fg = kw.pop("fg", WHITE if pri else INK)
        kw.pop("padx", None)
        font = kw.pop("font", (FONT, 10, "bold" if pri else "normal"))
        width = tkfont.Font(font=font).measure(text) + 34
        height = 20 + 2 * pady
        picture = gloss_image(width, height + 4, "#2f62c9" if pri else "#ffffff", "#0a2459" if pri else "#d9dfeb",
                              border="#0a2459" if pri else "#8c96a8", radius=height // 2, shadow=4)
        if picture is not None:
            bg = parent["bg"]
            return self.tk.Button(parent, text=text, command=command, image=picture, compound="center", fg=fg, font=font,
                                  bd=0, highlightthickness=0, relief="flat", bg=bg, activebackground=bg, activeforeground=fg,
                                  cursor="hand2", padx=0, pady=0, width=width, height=height + 4, **kw)
        options = dict(bg=WHITE, fg=INK, relief="flat", bd=0, highlightthickness=1, highlightbackground="#9aa3af",
                       activebackground="#e8eaee", padx=12, pady=5, font=(FONT, 10), cursor="hand2")
        options.update(kw)
        return self.tk.Button(parent, text=text, command=command, **options)

    def _sidebar(self, parent):
        """The glossy navy side menu, drawn on one canvas: logo, the three sections (the chosen one is a lit pill), Exit."""
        tk = self.tk
        side = tk.Canvas(parent, bg=DARK_BLUE, width=143, highlightthickness=0)
        self.side = side
        side.pack(side="left", fill="y")
        block = tk.Frame(side, bg=WHITE)
        self._logo(block, 112).pack(padx=4, pady=4)
        side.create_window(8, 10, window=block, anchor="nw", tags="logo")
        self.nav = {}
        pill = gloss_image(131, 34, "#3a6ac4", "#1b4390", border="#6f94dc", radius=7, shadow=0)
        for n, (key, text) in enumerate((("quality", "Quality Analysis"), ("speed", "Speed Analysis"), ("volume", "Volume Analysis"))):
            y = 100 + n * 44
            shape = side.create_image(6, y, image=pill, anchor="nw", state="hidden") if pill else None
            accent = side.create_rectangle(0, y + 5, 4, y + 29, fill=ORANGE_BAR, outline="", state="hidden")
            label = side.create_text(20, y + 17, text=text, fill="#dbe4f5", font=(FONT, 9, "bold"), anchor="w")
            for item in (shape, accent, label):
                if item:
                    side.tag_bind(item, "<Button-1>", lambda _e, k=key: self.show_section(k))
            side.itemconfigure(label, tags=("nav",))
            self.nav[key] = (shape, accent, label)
        leave = side.create_text(14, 600, text="Exit", fill="#fca5a5", font=(FONT, 10, "bold"), anchor="w")
        side.tag_bind(leave, "<Button-1>", lambda _e: self.close())
        side.bind("<Configure>", lambda e: self._paint_side(e.width, e.height, leave))

    def _paint_side(self, width, height, leave):
        side = self.side
        side.delete("backdrop")
        picture = gloss_image(width, max(40, height), "#1c4aa0", "#07194a", radius=1, shadow=0)
        if picture is not None:
            side.create_image(0, 0, image=picture, anchor="nw", tags="backdrop")
            side.tag_lower("backdrop")
        side.coords(leave, 14, height - 24)

    def show_section(self, name):
        """Quality Analysis, Speed Analysis or Volume Analysis: one of them is shown at a time."""
        self.section = name
        if not self.side.winfo_ismapped():
            self.side.pack(side="left", fill="y", before=self.content)
        for frame in (self.quality_host, self.speed_frame, self.volume_frame):
            if frame is not None:
                frame.pack_forget()
        if name == "speed" and self.speed_frame is None:
            self.speed_frame = self._speed_screen()
        if name == "volume" and self.volume_frame is None:
            self.volume_frame = self._volume_screen()
        frame = {"quality": self.quality_host, "speed": self.speed_frame, "volume": self.volume_frame}[name]
        frame.pack(fill="both", expand=True, padx=0 if name == "quality" else 6, pady=0 if name == "quality" else 6)
        for key, (shape, accent, label) in self.nav.items():
            on = key == name
            if shape:
                self.side.itemconfigure(shape, state="normal" if on else "hidden")
            self.side.itemconfigure(accent, state="normal" if on else "hidden")
            self.side.itemconfigure(label, fill=WHITE if on else "#dbe4f5")
        if name == "speed" and not self.speed_loaded:
            self.load_speed()
        if name == "volume" and not self.volume_loaded:
            self.load_volume()

    def _panel(self, parent, title):
        """A white card with a small heading; returns the inner frame."""
        tk = self.tk
        card = tk.Frame(parent, bg=WHITE, highlightbackground=LINE, highlightthickness=1)
        card.pack(fill="x", pady=(0, 12))
        tk.Label(card, text=title, font=(FONT, 10, "bold"), bg=WHITE, fg=DARK_BLUE, anchor="w").pack(
            fill="x", padx=14, pady=(14, 6))
        body = tk.Frame(card, bg=WHITE)
        body.pack(fill="x", padx=14, pady=(0, 14))
        return body

    def _tiles(self, parent, specs, pady=(0, 8)):
        """A row of glossy figure cards: [(caption, colour)] -> [(value, caption)] (both behave like labels)."""
        tk = self.tk
        holder = tk.Frame(parent, bg=BG)
        holder.pack(fill="x", pady=pady)
        holder.columnconfigure(tuple(range(len(specs))), weight=1, uniform="tile")
        labels = []
        for col, (caption, colour) in enumerate(specs):
            card = FigureCard(tk, holder, caption, colour)
            card.canvas.grid(row=0, column=col, sticky="nsew", padx=(0 if col == 0 else 4, 0 if col == len(specs) - 1 else 4))
            labels.append((card.value, card.caption))
        return labels

    def _date_entry(self, parent, var, command, width=12):
        """A date box (dd-mm-yyyy) with a calendar button that opens a small month calendar."""
        tk = self.tk
        holder = tk.Frame(parent, bg=parent["bg"])
        entry = tk.Entry(holder, textvariable=var, width=width, font=(FONT, 10), relief="solid", bd=1)
        entry.pack(side="left", ipady=3)
        entry.bind("<Return>", lambda _e: command())
        entry.bind("<FocusOut>", lambda _e: command())
        tk.Button(holder, text="📅", command=lambda: self.pick_date(var, entry, command), bg=WHITE, relief="solid", bd=1,
                  font=("Segoe UI Emoji", 9), padx=4, cursor="hand2").pack(side="left", padx=(2, 0), ipady=0)
        return holder

    def pick_date(self, var, anchor, command):
        """A small flat month calendar under the date box; a click on a day fills the box."""
        import calendar
        tk = self.tk
        try:
            shown = sp.parse_date(var.get()) or datetime.now().date()
        except ValueError:
            shown = datetime.now().date()
        state = {"year": shown.year, "month": shown.month}
        self.close_calendar()
        pop = tk.Frame(self.root, bg="#9aa3af")      # drawn inside the main window: it can never hide behind it
        body = tk.Frame(pop, bg=WHITE)
        body.pack(padx=1, pady=1)
        head = tk.Frame(body, bg=WHITE)
        head.pack(fill="x", padx=6, pady=(6, 2))
        title = tk.Label(head, text="", font=(FONT, 10, "bold"), bg=WHITE, fg=DARK_BLUE, width=16)
        grid = tk.Frame(body, bg=WHITE)
        grid.pack(padx=6, pady=2)

        def choose(day):
            var.set(f"{day:02d}-{state['month']:02d}-{state['year']}")
            pop.destroy()
            command()

        def draw():
            for child in grid.winfo_children():
                child.destroy()
            title.configure(text=f"{calendar.month_name[state['month']]} {state['year']}")
            for col, name in enumerate(("Mo", "Tu", "We", "Th", "Fr", "Sa", "Su")):
                tk.Label(grid, text=name, font=(FONT, 8, "bold"), bg=WHITE, fg=MUTED, width=4).grid(row=0, column=col)
            for row, week in enumerate(calendar.monthcalendar(state["year"], state["month"]), 1):
                for col, day in enumerate(week):
                    if day:
                        today = (day, state["month"], state["year"]) == (shown.day, shown.month, shown.year)
                        tk.Button(grid, text=str(day), width=3, relief="flat", bd=0, font=(FONT, 9), cursor="hand2",
                                  bg=DARK_BLUE if today else WHITE, fg=WHITE if today else INK, activebackground="#dbe4f5",
                                  command=lambda d=day: choose(d)).grid(row=row, column=col, padx=1, pady=1)

        def move(step):
            month = state["month"] + step
            state["year"] += (month - 1) // 12
            state["month"] = (month - 1) % 12 + 1
            draw()

        tk.Button(head, text="◀", command=lambda: move(-1), relief="flat", bd=0, bg=WHITE, fg=DARK_BLUE, cursor="hand2").pack(side="left")
        title.pack(side="left", expand=True)
        tk.Button(head, text="▶", command=lambda: move(1), relief="flat", bd=0, bg=WHITE, fg=DARK_BLUE, cursor="hand2").pack(side="right")
        tk.Button(body, text="Close", command=pop.destroy, relief="flat", bd=0, bg=WHITE, fg=MUTED, font=(FONT, 9),
                  cursor="hand2").pack(pady=(0, 6))
        draw()
        pop.update_idletasks()        # keep the calendar inside the window: above the box when there is no room below it
        x = anchor.winfo_rootx() - self.root.winfo_rootx()
        y = anchor.winfo_rooty() - self.root.winfo_rooty() + anchor.winfo_height() + 2
        if y + pop.winfo_reqheight() > self.root.winfo_height() - 4:
            y = max(0, anchor.winfo_rooty() - self.root.winfo_rooty() - pop.winfo_reqheight() - 2)
        x = max(0, min(x, self.root.winfo_width() - pop.winfo_reqwidth() - 4))
        pop.place(x=x, y=y)
        pop.lift()
        self.calendar_popup = pop

    def close_calendar(self, event=None):
        """Close the calendar; a click inside it keeps it open."""
        pop = getattr(self, "calendar_popup", None)
        if pop is None or not pop.winfo_exists():
            return
        if event is not None and str(event.widget).startswith(str(pop)):
            return
        pop.destroy()

    def _date_bar(self, parent, from_var, to_var, command):
        """From / To date boxes (dd-mm-yyyy, with a calendar) and a Clear button."""
        tk = self.tk
        bar = tk.Frame(parent, bg=parent["bg"])
        for text, var in (("From", from_var), ("To", to_var)):
            tk.Label(bar, text=text, font=(FONT, 10, "bold"), bg=bar["bg"], fg=INK).pack(side="left", padx=(12 if text == "To" else 0, 4))
            self._date_entry(bar, var, command).pack(side="left")
        self._btn(bar, "Clear dates", lambda: (from_var.set(""), to_var.set(""), command()), pady=3).pack(side="left", padx=(8, 0))
        return bar

    def _source_radios(self, parent):
        tk = self.tk
        bar = tk.Frame(parent, bg=parent["bg"])
        for value, text in (("central", "Central"), ("local", "Local")):
            tk.Radiobutton(bar, text=text, variable=self.source_var, value=value, command=self.source_changed,
                           bg=bar["bg"], font=(FONT, 10), activebackground=bar["bg"]).pack(side="left", padx=(4, 0))
        return bar

    @staticmethod
    def _range(from_var, to_var):
        """(start, end) dates from the two date boxes; a ValueError says what is wrong."""
        start, end = sp.parse_date(from_var.get()), sp.parse_date(to_var.get())
        if start and end and start > end:
            raise ValueError("The 'From' date is later than the 'To' date.")
        return start, end

    # ================================================================ first page (Quality Analysis)
    def _setup_screen(self):
        tk, ttk = self.tk, self.ttk
        frame = tk.Frame(self.quality_host, bg=BG)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(1, weight=1)
        frame.rowconfigure(0, weight=1)
        left = tk.Frame(frame, bg=BG, width=350)
        left.pack_propagate(False)
        left.grid(row=0, column=0, sticky="ns", padx=(12, 6), pady=12)
        right = tk.Frame(frame, bg=BG)
        right.grid(row=0, column=1, sticky="nsew", padx=(6, 12), pady=12)

        body = self._panel(left, "WHERE ARE THE FILES")
        for value, text in (("central", "Central folder"), ("local", "Local PC")):
            tk.Radiobutton(body, text=text, variable=self.source_var, value=value, command=self.source_changed, bg=WHITE,
                           font=(FONT, 11), anchor="w", justify="left", wraplength=300, activebackground=WHITE).pack(anchor="w", pady=2)
        body = self._panel(left, "PHASE")
        phase_box = ttk.Combobox(body, textvariable=self.phase_var, values=list(phases.BY_NAME), state="readonly", width=14,
                                 font=(FONT, 11))
        phase_box.pack(anchor="w", pady=2)
        phase_box.bind("<<ComboboxSelected>>", lambda _e: self.refresh_batches())
        body = self._panel(left, "COMPARE THE OCR OUTPUT WITH")
        self.mode_buttons = {}
        for value, text in (("final", "1.  Accuracy comparing to Final output"), ("qc", "2.  Accuracy comparing to OCR QC'd data")):
            self.mode_buttons[value] = tk.Radiobutton(body, text=text, variable=self.mode_var, value=value,
                                                      command=self.render_batches, bg=WHITE, font=(FONT, 11), anchor="w",
                                                      justify="left", wraplength=300, activebackground=WHITE)
            self.mode_buttons[value].pack(anchor="w", pady=2)
        body = self._panel(left, "CSV DATE RANGE  (dd-mm-yyyy)")
        for text, var in (("From", self.from_var), ("To", self.to_var)):
            row = tk.Frame(body, bg=WHITE)
            row.pack(fill="x", pady=2)
            tk.Label(row, text=text, width=5, anchor="w", font=(FONT, 10, "bold"), bg=WHITE, fg=INK).pack(side="left")
            self._date_entry(row, var, self.render_batches, width=12).pack(side="left")
        self._btn(body, "Clear dates", lambda: (self.from_var.set(""), self.to_var.set(""), self.render_batches()),
                  pady=3).pack(anchor="w", pady=(4, 0))
        body = self._panel(left, "IMAGES FOLDER")
        tk.Entry(body, textvariable=self.images_var, font=(FONT, 10), relief="solid", bd=1).pack(fill="x", ipady=5)
        line = tk.Frame(body, bg=WHITE)
        line.pack(fill="x", pady=(6, 0))
        self._btn(line, "Browse…", self.pick_images, pady=3).pack(side="left")
        self._btn(line, "Refresh", self.refresh_batches, pady=3).pack(side="left", padx=(6, 0))

        self.setup_tiles = self._tiles(right, [("Batches in date range", DARK_BLUE), ("Ready to analyse", GREEN),
                                               ("No Final output file", ORANGE), ("Images in ticked batches", DARK_BLUE)])
        box = tk.Frame(right, bg=WHITE, highlightbackground=LINE, highlightthickness=1)
        box.pack(fill="both", expand=True)
        self.batch_table = ttk.Treeview(box, columns=("tick", "batch", "ocr", "qc", "state"), show="headings", height=9,
                                        selectmode="browse")
        for key, title, width in (("tick", "Select", 60), ("batch", "Batch", 220), ("ocr", "CSV date", 100),
                                  ("qc", "QC Over date", 140), ("state", "Status", 240)):
            self.batch_table.heading(key, text=title, anchor="w")
            self.batch_table.column(key, width=width, anchor="w")
        self.batch_table.tag_configure("missing", foreground="#9aa3af")
        scroll = ttk.Scrollbar(box, orient="vertical", command=self.batch_table.yview)
        self.batch_table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.batch_table.pack(side="left", fill="both", expand=True)
        self.batch_table.bind("<Button-1>", self.tick_clicked)
        self.batch_table.bind("<space>", self.tick_key)
        under = tk.Frame(right, bg=BG)
        under.pack(fill="x", pady=(6, 0))
        tk.Checkbutton(under, text="Select all batches in the list", variable=self.all_var, command=self.all_toggled, bg=BG,
                       font=(FONT, 10, "bold"), anchor="w", activebackground=BG).pack(side="left")
        self.checked_box = tk.Checkbutton(under, text="Count only the images the QC person marked as checked",
                                          variable=self.only_checked, bg=BG, font=(FONT, 10), anchor="w", activebackground=BG)
        self.checked_box.pack(side="left", padx=(16, 0))
        self.where_label = tk.Label(right, text="", font=(FONT, 9), bg=BG, fg=MUTED, justify="left", anchor="w", wraplength=760)
        self.where_label.pack(fill="x", pady=(4, 0))
        self.setup_message = tk.Label(right, text="", font=(FONT, 10), bg=BG, fg=ORANGE, wraplength=760, justify="left",
                                      anchor="w")
        self.setup_message.pack(fill="x", pady=(2, 0))
        buttons = tk.Frame(right, bg=BG)
        buttons.pack(pady=(8, 0))
        self._btn(buttons, "Show analysis  ▶", self.analyse, pri=True, pady=7, font=(FONT, 11, "bold")).pack(side="left")
        self.refresh_batches()
        return frame

    def roots(self):
        """(OCR Output, QC Over, Final Output, Images) of the chosen source."""
        if self.source_var.get() == "central":
            base = cfg.CENTRAL_ROOT
            return base / "OCR Output", base / "QC Over", base / "Final Output", base / "Images"
        return cfg.PRODUCTION_CSV_DIR, cfg.QC_OVER_DIR, cfg.FINAL_OUTPUT_DIR, cfg.IMAGES_DIR

    def volume_dir(self):
        return (cfg.CENTRAL_ROOT if self.source_var.get() == "central" else cfg.CITATIONS_ROOT) / "Volume"

    def source_changed(self):
        """The images folder follows the source (it can still be changed with Browse); Speed and Volume read it again."""
        self.images_var.set(str(self.roots()[3]))
        self.refresh_batches()
        self.speed_loaded = self.volume_loaded = False
        if self.section != "quality":
            self.show_section(self.section)

    def pick_images(self):
        from tkinter import filedialog

        folder = filedialog.askdirectory(parent=self.root, title="Images folder", initialdir=self.images_var.get())
        if folder:
            self.images_var.set(folder)
            self.refresh_batches()

    def refresh_batches(self):
        """Look at the folders again (disk / network), then show the batch list."""
        phase = phases.get(self.phase_var.get())
        ocr_dir, qc_dir, final_dir, _images = self.roots()
        central = self.source_var.get() == "central"
        self.all_entries = {e["batch"]: e for e in ac.available_pairs(ocr_dir, qc_dir, Path(self.images_var.get().strip()),
                                                                      final_dir, phase, local_images=not central)}
        self.render_batches()

    @staticmethod
    def _entry_day(entry):
        try:
            return datetime.strptime(entry.get("ocr_date", ""), "%Y-%m-%d").date()
        except ValueError:
            return None

    def render_batches(self):
        """Show the batches whose CSV date is inside the From / To range."""
        phase = phases.get(self.phase_var.get())
        self.mode_buttons["final"].configure(state="normal")    # the Final output record holds the fields of every phase
        final = self.mode_var.get() == "final"
        ocr_dir, qc_dir, final_dir, _images = self.roots()
        central = self.source_var.get() == "central"
        try:
            start, end = self._range(self.from_var, self.to_var)
            wrong_date = ""
        except ValueError as error:
            start = end = None
            wrong_date = str(error)
        self.entries = {b: e for b, e in self.all_entries.items() if sp.in_range(self._entry_day(e), start, end)}
        where = f"{ocr_dir}\\<batch>{phase.suffix}.csv" if central else f"{ocr_dir}\\<date>\\{phase.folder}"
        self.batch_table.heading("qc", text="Final output file" if final else "QC Over date", anchor="w")
        self.where_label.configure(text=(
            f"{phase.name} OCR CSVs:  {where}        Final output:  {final_dir}\\<batch>.txt "
            "(for 20261207_2506SC the file is 2506SC.txt)" if final else
            f"{phase.name} OCR CSVs:  {where}        QC Over CSVs:  {qc_dir}\\<date>"
            + ("" if phase is phases.PHASE1 else "\\" + phase.folder)))
        self.checked_box.configure(state="disabled" if final else "normal")
        self.ticked &= {b for b, e in self.entries.items() if self._ready(e)}   # a batch that is not ready cannot stay ticked
        self.batch_table.delete(*self.batch_table.get_children())
        for batch, e in self.entries.items():
            ready = e["ready_final"] if final else e["ready"]
            if final:
                other = e["final"].name if e["final"] else ""
                state = "Ready" if ready else "No Final output file" if e["ocr"] else "No OCR file"
            else:
                other = e["qc_date"]
                state = "Ready" if ready else "No QC Over file yet" if e["ocr"] else "No OCR file"
            if ready and not e["images"]:
                state = "Ready (images not found)"
            self.batch_table.insert("", "end", iid=batch, values=(self._mark(batch, ready), batch, e["ocr_date"], other, state),
                                    tags=() if ready else ("missing",))
        if wrong_date:
            note = wrong_date
        elif self.entries:
            note = ""
        elif self.all_entries:
            note = "No batch has a CSV date inside the chosen date range."
        elif central:
            note = "No OCR CSV was found. The central folder may not be reachable (is the network connected?)."
        else:
            note = "No OCR or QC Over CSV was found yet in the Citations_new folders."
        self.setup_message.configure(text=note)
        self._update_tiles()

    def _row_count(self, path):
        """Number of data rows (images) of an OCR CSV; counted once."""
        if path not in self.row_counts:
            try:
                with open(path, encoding="utf-8-sig") as handle:
                    self.row_counts[path] = max(0, sum(1 for _ in handle) - 1)
            except OSError:
                self.row_counts[path] = 0
        return self.row_counts[path]

    def _update_tiles(self):
        final = self.mode_var.get() == "final"
        ready = sum(1 for e in self.entries.values() if self._ready(e))
        images = sum(self._row_count(self.entries[b]["ocr"]) for b in self.ticked if b in self.entries and self.entries[b]["ocr"])
        values = (len(self.entries), ready, len(self.entries) - ready, images)
        for (value, _caption), number in zip(self.setup_tiles, values):
            value.configure(text=f"{number:,}")
        self.setup_tiles[2][1].configure(text="No Final output file" if final else "No QC Over file yet")

    def _ready(self, entry):
        return entry["ready_final"] if self.mode_var.get() == "final" else entry["ready"]

    def _mark(self, batch, ready=True):
        return "☑" if batch in self.ticked else "☐" if ready else "–"

    def _set_tick(self, batch, on):
        if batch not in self.entries or not self._ready(self.entries[batch]):
            return                       # a batch without both files cannot be analysed
        (self.ticked.add if on else self.ticked.discard)(batch)
        self.batch_table.set(batch, "tick", self._mark(batch))
        ready = [b for b, e in self.entries.items() if self._ready(e)]
        self.all_var.set(bool(ready) and all(b in self.ticked for b in ready))
        self._update_tiles()

    def tick_clicked(self, event):
        row = self.batch_table.identify_row(event.y)
        if row and self.batch_table.identify_column(event.x) == "#1":
            self._set_tick(row, row not in self.ticked)
            return "break"

    def tick_key(self, _event=None):
        for row in self.batch_table.selection():
            self._set_tick(row, row not in self.ticked)

    def all_toggled(self):
        """The 'Select all' box ticks (or unticks) every batch that is Ready; the others have no files to compare."""
        on = self.all_var.get()          # read once: every tick below updates this box
        for batch, e in self.entries.items():
            if self._ready(e):
                self._set_tick(batch, on)
        self.all_var.set(on and any(self._ready(e) for e in self.entries.values()))

    def select_all(self):
        self.all_var.set(True)
        self.all_toggled()

    # ================================================================ analysis
    def analyse(self):
        self.mode = self.mode_var.get()
        self.phase_name = self.phase_var.get()
        chosen = [b for b in self.entries if b in self.ticked and self._ready(self.entries[b])]
        if not chosen:
            self.setup_message.configure(text="Tick at least one batch that is Ready (it has both files).")
            return
        pairs, notes, by_batch = [], [], {}
        for batch in chosen:
            try:
                result = ac.load_pair(self.entries[batch], self.only_checked.get() and self.mode == "qc", self.mode)
            except qc.QcError as error:
                self.setup_message.configure(text=str(error))
                return
            by_batch[batch] = ac.field_stats(result["pairs"])
            pairs += result["pairs"]
            skip = result["skipped"]
            if skip["not_in_both"] or skip["not_checked"]:
                notes.append(f"{batch}: {skip['not_in_both']} image(s) are not in both files, "
                             f"{skip['not_checked']} not checked by QC (left out)")
            if self.mode == "final" and "header_records" in skip:
                notes.append(f"{batch}: Final output header record(s) left out: {skip['header_records']}")
        if not pairs:
            self.setup_message.configure(text="There are no images to compare in the chosen batches.")
            return
        self.pairs, self.stats_by_batch, self.notes = pairs, by_batch, notes
        self.other_name = "Final output" if self.mode == "final" else "QC"
        self.total_stats = ac.field_stats(pairs)
        self.image_folders = {b: self.entries[b]["images"] for b in chosen}
        self.batch_days = {b: self.entries[b]["ocr_date"] for b in chosen}
        self.sum_from.set(self.auto_summary_range[0] if self.auto_summary_range else "")
        self.sum_to.set(self.auto_summary_range[1] if self.auto_summary_range else "")
        self.auto_summary_range = None
        self.index_cache = {}
        self.setup_frame.pack_forget()
        self._review_screen()

    def _side_for_tab(self):
        """The side menu is hidden on the Discrepancy Details tab: only the two detail tables and the page picture are shown."""
        details = self.review_frame is not None and self.notebook.index(self.notebook.select()) == 2
        if details:
            self.side.pack_forget()
        elif not self.side.winfo_ismapped():
            self.side.pack(side="left", fill="y", before=self.content)

    def back_to_main(self):
        if not self.side.winfo_ismapped():
            self.side.pack(side="left", fill="y", before=self.content)
        if self.review_frame is not None:
            self.review_frame.destroy()
            self.review_frame = None
        self.setup_message.configure(text="")
        self.refresh_batches()
        self.setup_frame.pack(fill="both", expand=True)

    # ================================================================ analysis page
    def _review_screen(self):
        tk, ttk = self.tk, self.ttk
        frame = tk.Frame(self.quality_host, bg=BG, highlightbackground=PAGE_BORDER, highlightthickness=2)
        frame.pack(fill="both", expand=True, padx=6, pady=6)
        self.review_frame = frame
        bar = tk.Frame(frame, bg=BG)
        bar.pack(fill="x", padx=12, pady=(6, 2))
        # the buttons are placed first, so that a long title (many batches) is cut short and never pushes them off the window
        self._btn(bar, "⬇  Download discrepancy report", self.save_changes_report, pady=3, pri=True).pack(side="right", padx=4)
        self._btn(bar, "⬇  Download accuracy report", self.save_report, pady=3, pri=True).pack(side="right", padx=4)
        self._btn(bar, "⚙  Change path / batches", self.back_to_main, pady=3).pack(side="right", padx=4)

        notebook = ttk.Notebook(frame)
        notebook.pack(fill="both", expand=True, padx=12, pady=(0, 8))
        accuracy_tab, summary_tab, images_tab = tk.Frame(notebook, bg=BG), tk.Frame(notebook, bg=BG), tk.Frame(notebook, bg=BG)
        notebook.add(summary_tab, text="  Summary  ")
        notebook.add(accuracy_tab, text="  Batchwise Analysis  ")
        notebook.add(images_tab, text="  Discrepancy Details  ")
        self.notebook = notebook
        notebook.bind("<<NotebookTabChanged>>", lambda _e: self._side_for_tab())
        for tab in (accuracy_tab, summary_tab):
            self._formula_strip(tab)                    # packed first, so that it stays at the bottom of every tab
        self._accuracy_tab(accuracy_tab)
        self._summary_tab(summary_tab)
        self._images_tab(images_tab)
        self.fill_images()

    def _accuracy_tab(self, tab):
        tk, ttk = self.tk, self.ttk
        head = ac.summary(self.total_stats, self.pairs)
        below = sum(1 for s in self.total_stats if s["field_accuracy"] < TARGET)
        wrap = tk.Frame(tab, bg=BG)
        wrap.pack(fill="both", expand=True, padx=8, pady=(4, 6))
        tiles = self._tiles(wrap, [("Batches analysed together", DARK_BLUE), ("Images compared", DARK_BLUE),
                                   ("Average field accuracy", GREEN), (f"Fields below {TARGET:.0f}%", RED),
                                   ("Images with a change", ORANGE)])
        for (value, _caption), text in zip(tiles, (len(self.stats_by_batch), f"{head['images']:,}",
                                                    f"{head['average_field_accuracy']}%", below, f"{head['changed_images']:,}")):
            value.configure(text=str(text))
        self.view_var = tk.StringVar(value="together")
        if len(self.stats_by_batch) > 1:
            choice = tk.Frame(wrap, bg=BG)
            choice.pack(fill="x")
            tk.Label(choice, text="Show", font=(FONT, 10, "bold"), bg=BG, fg=INK).pack(side="left")
            for value, label in (("together", "All batches together"), ("batchwise", "Batch-wise")):
                tk.Radiobutton(choice, text=label, variable=self.view_var, value=value, bg=BG, font=(FONT, 10),
                               activebackground=BG, command=self._draw_accuracy_table).pack(side="left", padx=(10, 0))
        body = tk.Frame(wrap, bg=BG)
        body.pack(fill="both", expand=True, pady=(2, 0))
        body.columnconfigure(0, weight=3, uniform="half")
        body.columnconfigure(1, weight=2, uniform="half")
        body.rowconfigure(0, weight=1)
        self.accuracy_box = tk.Frame(body, bg=WHITE, highlightbackground=LINE, highlightthickness=1)
        self.accuracy_box.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        chart_box = self.chart_box = tk.Frame(body, bg=WHITE, highlightbackground=LINE, highlightthickness=1)
        chart_box.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        tk.Label(chart_box, text=f"Accuracy per field  ·  black line = {TARGET:.0f}% target", font=CHART_TITLE_FONT,
                 bg=WHITE, fg=INK, anchor="w").pack(fill="x", padx=14, pady=(10, 4))
        self.chart = tk.Canvas(chart_box, bg=WHITE, highlightthickness=0)
        self.chart.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self.chart.bind("<Configure>", lambda _e: self._draw_chart())
        self._draw_accuracy_table()

    def _example_text(self):
        """A worked example taken from the real figures: the field with most changes, all chosen batches together."""
        stats = [x for x in self.total_stats if x["compared"]]
        if not stats:
            return ""
        s = max(stats, key=lambda x: (x["changed"], x["compared"]))
        other = self.other_name
        field = (f"Example - field {s['field']}, {s['compared']:,} images compared: {s['correct']:,} have exactly the {other} value, "
                 f"so  {s['correct']:,} ÷ {s['compared']:,} × 100 = {s['field_accuracy']:.2f}%.")
        if s["chars"]:
            field += (f"   Character-wise: {s['chars']:,} characters, {s['edits']:,} changed, so  (1 − {s['edits']:,} ÷ {s['chars']:,}) × 100"
                      f" = {s['char_accuracy']:.2f}%.")
        names = list(self.stats_by_batch)
        if len(names) > 1:
            first = names[0]
            batch_stat = next((x for x in self.stats_by_batch[first] if x["field"] == s["field"]), None)
            if batch_stat and batch_stat["compared"]:
                field += (f"   Batch {first}, field {s['field']}: {batch_stat['correct']:,} ÷ {batch_stat['compared']:,} × 100 = "
                          f"{batch_stat['field_accuracy']:.2f}%.")
        return field

    def _formula_strip(self, tab):
        """A coloured strip at the bottom of a tab: the formulas of the field-wise and the character-wise accuracy, with an example."""
        tk = self.tk
        other = self.other_name
        strip = tk.Frame(tab, bg="#ffeb9c", highlightbackground="#d9a400", highlightthickness=2)
        strip.pack(side="bottom", fill="x", padx=8, pady=(0, 8))
        tk.Label(strip, text="FORMULA", bg="#14418f", fg=WHITE, font=(FONT, 10, "bold"), padx=14).pack(side="left", fill="y")
        text = tk.Label(
            strip, bg="#ffeb9c", fg=INK, font=(FONT, 9, "bold"), justify="left", anchor="w", padx=12, pady=6,
            text=(f"Field accuracy (field-wise) = (images where the OCR value is exactly the {other} value  ÷  images compared)  ×  100\n"
                  f"Character accuracy (character-wise) = (1  −  characters changed  ÷  characters)  ×  100.   Characters changed = single "
                  f"characters to insert, delete or change to turn the OCR value into the {other} value; characters = the longer of the two values.\n"
                  + self._example_text()))
        text.pack(side="left", fill="x", expand=True)
        strip.bind("<Configure>", lambda e: text.configure(wraplength=max(300, e.width - 130)))

    # ---------------------------------------------------------------- Summary tab (day-wise accuracy)
    @staticmethod
    def _day_text(day):
        try:
            return datetime.strptime(day, "%Y-%m-%d").strftime("%d-%m-%Y")
        except ValueError:
            return "(no date)"

    def _summary_tab(self, tab):
        """Overall accuracy of each day (the date of the OCR CSV) and of the whole date range. No field-wise details."""
        tk = self.tk
        wrap = tk.Frame(tab, bg=BG)
        wrap.pack(fill="both", expand=True, padx=8, pady=(4, 6))
        bar = tk.Frame(wrap, bg=BG)
        bar.pack(fill="x", pady=(0, 4))
        self._date_bar(bar, self.sum_from, self.sum_to, self.draw_summary).pack(side="left")
        tk.Label(bar, text="The day is the date of the OCR CSV. Leave the dates empty to include every analysed day.",
                 font=(FONT, 9), bg=BG, fg=MUTED).pack(side="left", padx=14)
        self.summary_tiles = self._tiles(wrap, [("Days in the date range", DARK_BLUE), ("Images compared", DARK_BLUE),
                                                ("Date range average accuracy", GREEN), ("Best day", DARK_BLUE),
                                                ("Lowest day", ORANGE)])
        self.summary_message = tk.Label(wrap, text="", font=(FONT, 9), bg=BG, fg=ORANGE, anchor="w")
        panels = tk.Frame(wrap, bg=BG)
        panels.pack(fill="both", expand=True)
        self.summary_message.before = panels
        panels.columnconfigure(0, weight=1)
        panels.rowconfigure(0, weight=2, uniform="sum_rows")
        panels.rowconfigure(1, weight=3, uniform="sum_rows")
        top = tk.Frame(panels, bg=WHITE, highlightbackground=BORDER, highlightthickness=1)
        top.grid(row=0, column=0, sticky="nsew", pady=(0, 6))
        tk.Label(top, text="Day-wise overall accuracy", font=CHART_TITLE_FONT, bg=WHITE, fg=INK, anchor="w").pack(fill="x", padx=14, pady=(8, 2))
        self.summary_box = tk.Frame(top, bg=WHITE)
        self.summary_box.pack(fill="both", expand=True)
        bottom = tk.Frame(panels, bg=WHITE, highlightbackground=BORDER, highlightthickness=1)
        bottom.grid(row=1, column=0, sticky="nsew", pady=(6, 0))
        tk.Label(bottom, text="Field-wise accuracy, day by day", font=CHART_TITLE_FONT, bg=WHITE, fg=INK, anchor="w").pack(fill="x", padx=14, pady=(8, 2))
        self.summary_field_box = tk.Frame(bottom, bg=WHITE)
        self.summary_field_box.pack(fill="both", expand=True)
        self.summary_field_table = None
        self.draw_summary()

    @staticmethod
    def _show_message(label, text):
        """A note line takes room only when it has something to say."""
        if text:
            label.pack(fill="x", before=label.before)
        else:
            label.pack_forget()

    def draw_summary(self):
        try:
            start, end = self._range(self.sum_from, self.sum_to)
            message = ""
        except ValueError as error:
            start = end = None
            message = str(error)
        out = ac.day_summary(self.pairs, self.batch_days, start, end)
        days, whole = out["days"], out["range"]
        for child in (*self.summary_box.winfo_children(), *self.summary_field_box.winfo_children()):
            child.destroy()
        self.summary_table = self.summary_field_table = None
        if whole is None:
            for value, _caption in self.summary_tiles:
                value.configure(text="–")
            message = message or "No analysed batch has a CSV date inside the chosen range."
            self.summary_message.configure(text=message)
            self._show_message(self.summary_message, message)
            return
        best, worst = max(days, key=lambda d: d["average"]), min(days, key=lambda d: d["average"])
        for (value, caption), text, cap in zip(self.summary_tiles, (
                str(len(days)), f"{whole['images']:,}", f"{whole['average']}%", f"{best['average']}%", f"{worst['average']}%"), (
                None, None, None, f"Best day: {self._day_text(best['day'])}", f"Lowest day: {self._day_text(worst['day'])}")):
            value.configure(text=text)
            if cap:
                caption.configure(text=cap)
        self.summary_message.configure(text=message)
        self._show_message(self.summary_message, message)

        def line(label, block):
            below = sum(1 for s in block["stats"] if s["field_accuracy"] < TARGET)
            return (label, block["batches"], f"{block['images']:,}", f"{block['changed_images']:,}", f"{block['average']:.2f} %",
                    below)

        heads = [("day", "Date", 290, "w"), ("batches", "Batches", 90, "e"), ("images", "Images compared", 130, "e"),
                 ("changed", "Images with a change", 150, "e"), ("avg", "Overall field accuracy", 170, "e"),
                 ("below", f"Fields below {TARGET:.0f}%", 150, "e")]
        range_label = "DATE RANGE" + (f"  ({self.sum_from.get().strip() or '…'}  to  {self.sum_to.get().strip() or '…'})"
                                       if start or end else "  (all days)")
        self.summary_table = self._fill_table(self.summary_box, heads, [line(self._day_text(d["day"]), d) for d in days],
                                              [(line(range_label, whole), "average")])
        # the field-wise panel: every field, the date range, its error percentage and each day
        pct = lambda v: f"{v:.2f} %"
        field_heads = [("field", "Field", 150, "w"), ("range", "Accuracy % (Selected Date Range)", 170, "e"), ("err", "Error % (Selected Date Range)", 170, "e")]
        field_heads += [(f"d{n}", self._day_text(d["day"]), 120, "e") for n, d in enumerate(days)]
        table = CellTable(self.tk, self.ttk, self.summary_field_box, field_heads)
        for i, s in enumerate(whole["stats"]):
            values = [d["stats"][i]["field_accuracy"] for d in days]
            low = s["field_accuracy"] < TARGET
            table.add((s["field"], pct(s["field_accuracy"]), pct(round(100 - s["field_accuracy"], 2)), *[pct(v) for v in values]),
                      red={c for c, v in [(1, s["field_accuracy"]), (2, s["field_accuracy"]), *[(3 + n, v) for n, v in enumerate(values)]]
                           if v < TARGET})
        table.add(("AVERAGE", pct(whole["average"]), pct(round(100 - whole["average"], 2)), *[pct(d["average"]) for d in days]), tag="average")
        table.add(("Total Images", f"{whole['images']:,}", "", *[f"{d['images']:,}" for d in days]), tag="average")
        table.render()
        table.frame.pack(fill="both", expand=True)
        self.summary_field_table = table

    def _draw_chart(self):
        """Horizontal bars: the field accuracy of every field (all chosen batches together), with the target line."""
        canvas = self.chart
        canvas.delete("all")
        width, height = canvas.winfo_width(), canvas.winfo_height()
        stats = self.total_stats
        if width < 120 or not stats:
            return
        top, label_w, value_w = 8, 108, 54
        row_h = max(14, min(26, (height - top - 8) / len(stats)))
        x0, x1 = label_w + 6, width - value_w
        for i, s in enumerate(stats):
            mid = top + i * row_h + row_h / 2
            accuracy = s["field_accuracy"]
            colour = RED if accuracy < TARGET else BAR_BLUE
            canvas.create_text(4, mid, anchor="w", text=s["field"], font=(FONT, 9), fill=INK)
            canvas.create_rectangle(x0, mid - 5, x1, mid + 5, fill="#cdd5e3", outline="#b3bdd0")
            gloss_bar(canvas, x0, mid - 5, x0 + (x1 - x0) * accuracy / 100, mid + 5, colour, "#8fb2ff" if colour == BAR_BLUE else "#ff9a93")
            canvas.create_text(width - 4, mid, anchor="e", text=f"{accuracy:.1f}%", font=(FONT, 9, "bold" if accuracy < TARGET else "normal"),
                               fill=RED if accuracy < TARGET else INK)
        line = x0 + (x1 - x0) * TARGET / 100
        canvas.create_line(line, top - 2, line, top + len(stats) * row_h, fill="#000000", width=2)

    def _draw_accuracy_table(self):
        """The field table: all chosen batches added together, or one accuracy column per batch (ALL TOGETHER first).
        Only the figures below the benchmark are red, never the whole row."""
        for child in self.accuracy_box.winfo_children():
            child.destroy()
        head = ac.summary(self.total_stats, self.pairs)
        batchwise = self.view_var.get() == "batchwise" and len(self.stats_by_batch) > 1
        if batchwise:                                   # the batch-wise table has no chart and uses the whole width
            self.chart_box.grid_remove()
            self.accuracy_box.grid_configure(columnspan=2, padx=0)
        else:
            self.accuracy_box.grid_configure(columnspan=1, padx=(0, 6))
            self.chart_box.grid()
        pct = lambda v: f"{v:.2f} %"
        if batchwise:
            names = list(self.stats_by_batch)
            heads = [("field", "Field", 150, "w"), ("all", "Accuracy% (All Batches)", 170, "e"), ("err", "Error % (All Batches)", 160, "e")]
            heads += [(f"b{n}", name, 128, "e") for n, name in enumerate(names)]
            table = CellTable(self.tk, self.ttk, self.accuracy_box, heads)
            counts = {name: sum(1 for p in self.pairs if p["batch"] == name) for name in names}
            for i, total in enumerate(self.total_stats):
                values = [self.stats_by_batch[n][i]["field_accuracy"] for n in names]
                low = total["field_accuracy"] < TARGET
                table.add((total["field"], pct(total["field_accuracy"]), pct(round(100 - total["field_accuracy"], 2)),
                           *[pct(v) for v in values]),
                          red={c for c, v in [(1, total["field_accuracy"]), (2, total["field_accuracy"] if low else 100),
                                              *[(3 + n, v) for n, v in enumerate(values)]] if v < TARGET})
            averages = [ac.summary(self.stats_by_batch[n], [p for p in self.pairs if p["batch"] == n])
                        ["average_field_accuracy"] for n in names]
            table.add(("AVERAGE", pct(head["average_field_accuracy"]), pct(round(100 - head["average_field_accuracy"], 2)),
                       *[pct(v) for v in averages]), tag="average")
            table.add(("Total Images", f"{len(self.pairs):,}", "", *[f"{counts[n]:,}" for n in names]), tag="average")
        else:
            heads = [("field", "Field", 130, "w"), ("compared", "Images", 70, "e"), ("changed", "Changed", 75, "e"),
                     ("field_acc", "Accuracy %", 110, "e"), ("err", "Error %", 90, "e"), ("char_acc", "Character accuracy", 140, "e")]
            table = CellTable(self.tk, self.ttk, self.accuracy_box, heads)
            for s in self.total_stats:
                low = s["field_accuracy"] < TARGET
                table.add((s["field"], s["compared"], s["changed"], pct(s["field_accuracy"]),
                           pct(round(100 - s["field_accuracy"], 2)), pct(s["char_accuracy"])), red={3, 4} if low else ())
            table.add(("AVERAGE", "", head["changed_values"], pct(head["average_field_accuracy"]),
                       pct(round(100 - head["average_field_accuracy"], 2)), pct(head["average_char_accuracy"])), tag="average")
        table.render()
        table.frame.pack(fill="both", expand=True)
        self.accuracy_table = table

    def _images_tab(self, tab):
        """Image list above, the fields that differ below it, and the page picture large on the right."""
        tk, ttk = self.tk, self.ttk
        top = tk.Frame(tab, bg=BG)
        top.pack(fill="x", padx=8, pady=(6, 0))
        self.details_back = self._btn(top, "◀  Back", lambda: self.notebook.select(0), pady=3)   # to the Summary, the side menu returns
        self.details_back.pack(side="left")
        panes = tk.PanedWindow(tab, orient="horizontal", sashwidth=6, bg=BG, bd=0)
        panes.pack(fill="both", expand=True, padx=8, pady=8)
        left = tk.Frame(panes, bg=BG)
        panes.add(left, minsize=430, width=560)
        choice = tk.Frame(left, bg=BG)
        choice.pack(fill="x", pady=(0, 4))
        self.all_radio = tk.Radiobutton(choice, text="", variable=self.only_changed, value=False, bg=BG,
                                        font=(FONT, 10), command=self.fill_images, activebackground=BG)
        self.all_radio.pack(side="left")
        self.changed_radio = tk.Radiobutton(choice, text="", variable=self.only_changed, value=True, bg=BG,
                                            font=(FONT, 10), command=self.fill_images, activebackground=BG)
        self.changed_radio.pack(side="left", padx=(18, 0))
        box = tk.Frame(left, bg=WHITE, highlightbackground=LINE, highlightthickness=1)
        box.pack(fill="both", expand=True)
        self.image_table = ttk.Treeview(box, columns=("image", "count", "fields"), show="headings", height=8,
                                        selectmode="browse")
        for key, title, width in (("image", "Image", 190), ("count", "Changes", 70), ("fields", "Changed fields", 300)):
            self.image_table.heading(key, text=title, anchor="w",
                                     command=lambda k=key: self.sort_clicked(self.image_table, k))
            self.image_table.column(key, width=width, anchor="w")
        self.image_table.tag_configure("changed", foreground=RED)
        scroll = ttk.Scrollbar(box, orient="vertical", command=self.image_table.yview)
        self.image_table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.image_table.pack(side="left", fill="both", expand=True)
        self.image_table.bind("<<TreeviewSelect>>", self.image_selected)
        tk.Label(left, text=f"Fields that differ: OCR value and {self.other_name} value of the chosen image (differences in red)",
                 font=(FONT, 9), bg=BG, fg=MUTED, anchor="w").pack(fill="x", pady=(8, 2))
        box2 = tk.Frame(left, bg=WHITE, highlightbackground=LINE, highlightthickness=1)
        box2.pack(fill="both", expand=True)
        self.compare_table = ttk.Treeview(box2, columns=("field", "ocr", "qc"), show="headings", height=11,
                                          selectmode="none")
        for key, title, width in (("field", "Field", 120), ("ocr", "OCR value", 190), ("qc", f"{self.other_name} value", 190)):
            self.compare_table.heading(key, text=title, anchor="w",
                                       command=lambda k=key: self.sort_clicked(self.compare_table, k))
            self.compare_table.column(key, width=width, anchor="w")
        self.compare_table.tag_configure("changed", foreground=RED, background="#fde8e6")
        scroll2 = ttk.Scrollbar(box2, orient="vertical", command=self.compare_table.yview)
        self.compare_table.configure(yscrollcommand=scroll2.set)
        scroll2.pack(side="right", fill="y")
        self.compare_table.pack(side="left", fill="both", expand=True)
        self.headings = {str(t): {k: t.heading(k, "text") for k in t["columns"]} for t in (self.image_table, self.compare_table)}

        right = tk.Frame(panes, bg=WHITE)
        panes.add(right, minsize=300)
        tools = tk.Frame(right, bg=PANEL)
        tools.pack(fill="x")
        self.zoom_label = tk.Label(tools, text="–", width=5, font=(FONT, 10), bg=WHITE, highlightthickness=1,
                                   highlightbackground="#9aa3af")
        self._btn(tools, "−", lambda: self.viewer.zoom(1 / 1.25), padx=7, pady=3).pack(side="left", padx=(8, 0), pady=4)
        self.zoom_label.pack(side="left", padx=4, ipady=3)
        self._btn(tools, "+", lambda: self.viewer.zoom(1.25), padx=8, pady=3).pack(side="left")
        self._btn(tools, "Fit", lambda: self.viewer.fit("page"), padx=8, pady=3).pack(side="left", padx=(6, 0))
        self._btn(tools, "Width", lambda: self.viewer.fit("width"), padx=8, pady=3).pack(side="left", padx=(4, 0))
        self.image_label = tk.Label(tools, text="", font=(FONT, 9), bg=PANEL, fg=MUTED)
        self.image_label.pack(side="left", padx=12)
        self.viewer = Viewer(tk, ttk, right, on_zoom=lambda text: self.zoom_label.configure(text=text))
        self.viewer.frame.pack(fill="both", expand=True)
        self.viewer.message("Choose an image in the list to see its page here.")

    def sort_clicked(self, table, column):
        current = self.sorting.get(str(table))
        self.sorting[str(table)] = (column, bool(current and current[0] == column and not current[1]))
        self.apply_sort(table)

    def apply_sort(self, table):
        """Sort by the chosen column. In the value table the fields that differ (red) always stay on top."""
        chosen = self.sorting.get(str(table))
        rows = list(table.get_children())
        if chosen:
            column, descending = chosen
            def key(row):
                value = str(table.set(row, column))
                return (0, int(value), "") if value.isdigit() else (1, 0, value.upper())
            rows.sort(key=key, reverse=descending)
        if table is self.compare_table:
            rows.sort(key=lambda row: "changed" not in table.item(row, "tags"))   # stable: the order above is kept
        for position, row in enumerate(rows):
            table.move(row, "", position)
        for name, title in self.headings[str(table)].items():
            arrow = ("  ▼" if chosen[1] else "  ▲") if chosen and chosen[0] == name else ""
            table.heading(name, text=title + arrow)

    def fill_images(self):
        """The image list: all compared images, or only those where any value differs between the two CSVs."""
        many = len(self.stats_by_batch) > 1
        all_count = len(self.pairs)
        changed_count = sum(1 for p in self.pairs if p["changed"])
        self.all_radio.configure(text=f"All images ({all_count})")
        self.changed_radio.configure(text=f"Only images with a change ({changed_count})")
        self.shown = ac.select_pairs(self.pairs, self.only_changed.get())
        self.image_table.delete(*self.image_table.get_children())
        for n, p in enumerate(self.shown):
            name = f"{p['batch']} / {p['image']}" if many else p["image"]
            self.image_table.insert("", "end", iid=str(n), values=(name, len(p["changed"]), ", ".join(p["changed"])),
                                    tags=("changed",) if p["changed"] else ())
        self.compare_table.delete(*self.compare_table.get_children())
        self.image_label.configure(text="")
        self.apply_sort(self.image_table)
        if self.shown:
            first = self.image_table.get_children()[0]
            self.image_table.selection_set(first)
            self.image_table.see(first)

    def image_selected(self, _event=None):
        chosen = self.image_table.selection()
        if not chosen:
            return
        pair = self.shown[int(chosen[0])]
        self.compare_table.delete(*self.compare_table.get_children())
        for field in pair["fields"]:
            o, q = pair["ocr"][field], pair["qc"][field]
            self.compare_table.insert("", "end", values=(field, o, q), tags=("changed",) if field in pair["changed"] else ())
        self.apply_sort(self.compare_table)   # the fields that differ come first
        self.compare_table.yview_moveto(0)
        self.image_label.configure(text=f"{pair['batch']} / {pair['image']}")
        path = self.find_image(pair["batch"], pair["image"])
        self.viewer.show(path)
        if path is None:
            self.viewer.message(f"Image {pair['image']} was not found for batch {pair['batch']}. "
                                f"Use Browse on the main page to choose the folder that holds the batch folders.")

    def find_image(self, batch, image):
        folder = self.image_folders.get(batch)
        if not folder:
            return None
        if batch not in self.index_cache:
            try:
                self.index_cache[batch] = qc.image_index(folder)
            except qc.QcError:
                self.index_cache[batch] = {}
        return qc.find_image(self.index_cache[batch], image)

    # ================================================================ Speed Analysis
    def _toolbar(self, parent):
        bar = self.tk.Frame(parent, bg=BG)
        bar.pack(fill="x", padx=12, pady=(12, 24))
        return bar

    def _scroll_chart(self, parent, title):
        """A white box with a chart title and a canvas that scrolls when there are many rows."""
        tk = self.tk
        box = tk.Frame(parent, bg=WHITE, highlightbackground=BORDER, highlightthickness=1)
        title_label = tk.Label(box, text=title, font=CHART_TITLE_FONT, bg=WHITE, fg=INK, anchor="w")
        title_label.pack(fill="x", padx=14, pady=(10, 4))
        canvas = tk.Canvas(box, bg=WHITE, highlightthickness=0)
        scroll = self.ttk.Scrollbar(box, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=(0, 8))
        canvas.bind("<MouseWheel>", lambda e: canvas.yview_scroll(-1 if e.delta > 0 else 1, "units"))
        return box, canvas, title_label

    def _speed_screen(self):
        tk = self.tk
        frame = tk.Frame(self.content, bg=BG, highlightbackground=PAGE_BORDER, highlightthickness=2)
        self.speed_from, self.speed_to, self.speed_view = tk.StringVar(), tk.StringVar(), tk.StringVar(value="batch")
        bar = self._toolbar(frame)
        self._btn(bar, "⬇  Download report", self.save_speed_report, pady=3, pri=True).pack(side="right", padx=4)
        self._btn(bar, "Refresh", self.load_speed, pady=3).pack(side="right", padx=4)
        self._date_bar(bar, self.speed_from, self.speed_to, self.show_speed).pack(side="left")
        for value, text in (("batch", "Per batch"), ("day", "Per day")):
            tk.Radiobutton(bar, text=text, variable=self.speed_view, value=value, command=self.show_speed, bg=BG,
                           font=(FONT, 10), activebackground=BG).pack(side="left", padx=(12, 0))
        self._source_radios(bar).pack(side="left", padx=(16, 0))
        body = tk.Frame(frame, bg=BG)
        body.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        self.speed_tiles = self._tiles(body, [("Batches", DARK_BLUE), ("Images", DARK_BLUE), ("Total time", DARK_BLUE),
                                              ("Average per image", GREEN), ("Images that need a look", ORANGE)])
        self.speed_message = tk.Label(body, text="", font=(FONT, 9), bg=BG, fg=ORANGE, anchor="w", justify="left", wraplength=1000)
        self.speed_message.pack(fill="x")
        grid = tk.Frame(body, bg=BG)
        grid.pack(fill="both", expand=True)
        grid.columnconfigure(0, weight=1, uniform="speed")
        grid.columnconfigure(1, weight=2, uniform="speed")
        grid.rowconfigure(0, weight=1, uniform="speedrow")
        grid.rowconfigure(1, weight=1, uniform="speedrow")
        chart_box, self.speed_chart, self.speed_chart_title = self._scroll_chart(grid, "Seconds per image, per batch")
        chart_box.grid(row=0, column=0, sticky="nsew", padx=(0, 6), pady=(0, 6))
        self.speed_chart.bind("<Configure>", lambda _e: self._draw_speed_chart())
        self.speed_note = tk.Label(chart_box, text="", font=(FONT, 8), bg=WHITE, fg=MUTED, anchor="w")
        self.speed_note.pack(side="bottom", fill="x", padx=14, pady=(0, 6))
        self.speed_table_box = tk.Frame(grid, bg=WHITE, highlightbackground=BORDER, highlightthickness=1)
        self.speed_table_box.grid(row=0, column=1, sticky="nsew", padx=(6, 0), pady=(0, 6))
        self.speed_table = None
        insight_box = tk.Frame(grid, bg=WHITE, highlightbackground=BORDER, highlightthickness=1)
        insight_box.grid(row=1, column=0, sticky="nsew", padx=(0, 6), pady=(6, 0))
        tk.Label(insight_box, text="Insights", font=CHART_TITLE_FONT, bg=WHITE, fg=INK, anchor="w").pack(fill="x", padx=14, pady=(10, 4))
        self.speed_insights = tk.Label(insight_box, text="", font=(FONT, 9), bg=WHITE, fg=INK, anchor="nw", justify="left", wraplength=330)
        self.speed_insights.pack(fill="both", expand=True, padx=14, pady=(0, 10))
        insight_box.bind("<Configure>", lambda e: self.speed_insights.configure(wraplength=max(200, e.width - 36)))
        day_box = tk.Frame(grid, bg=WHITE, highlightbackground=BORDER, highlightthickness=1)
        day_box.grid(row=1, column=1, sticky="nsew", padx=(6, 0), pady=(6, 0))
        tk.Label(day_box, text="Day-wise summary", font=CHART_TITLE_FONT, bg=WHITE, fg=INK, anchor="w").pack(fill="x", padx=14, pady=(10, 4))
        self.speed_day_box = tk.Frame(day_box, bg=WHITE)
        self.speed_day_box.pack(fill="both", expand=True)
        self.speed_day_table = None
        return frame

    def _fill_table(self, box, heads, lines, extra=(), height=None):
        """Put a sortable table into `box` (the old one is removed). `extra` = [(values, tag)] lines that stay at the bottom:
        tag 'total' or 'average'. A narrow empty last column keeps the numbers away from the border."""
        ttk = self.ttk
        for child in box.winfo_children():
            child.destroy()
        heads = list(heads) + [("pad", "", 14, "w")]
        table = ttk.Treeview(box, columns=[h[0] for h in heads], show="headings", selectmode="browse")
        if height:
            table.configure(height=height)
        for key, title, width, anchor in heads:
            table.heading(key, text=title, anchor=anchor, command=lambda k=key: self.sort_plain(table, k))
            table.column(key, width=width, minwidth=min(width, 40), anchor=anchor, stretch=key != "pad")
        table.titles = {h[0]: h[1] for h in heads}
        table.tag_configure("total", background="#e3ecfb", font=(FONT, 10, "bold"))
        table.tag_configure("average", background="#fff4dc", font=(FONT, 10, "bold"))
        for line in lines:
            table.insert("", "end", values=(*line, ""))
        for values, tag in extra:
            table.insert("", "end", values=(*values, ""), tags=(tag,))
        if not height or len(lines) + len(extra) > height:      # a scroll bar only when the rows do not fit
            scroll = ttk.Scrollbar(box, orient="vertical", command=table.yview)
            table.configure(yscrollcommand=scroll.set)
            scroll.pack(side="right", fill="y")
        table.pack(side="left", fill="both", expand=True)
        return table

    def load_speed(self):
        """Read the OCR_Time_Report CSV files of the chosen source again."""
        folder = self.roots()[0]
        self.speed_all, problems = sp.load_reports(folder)
        self.speed_loaded = True
        self.speed_problem = ("; ".join(problems) if problems else
                              "" if self.speed_all else f"No OCR_Time_Report CSV was found in {folder}.")
        self.show_speed()

    @staticmethod
    def _duration(minutes):
        return f"{minutes / 60:.1f} h" if minutes >= 600 else f"{minutes:.1f} min"

    def show_speed(self):
        tk, ttk = self.tk, self.ttk
        try:
            start, end = self._range(self.speed_from, self.speed_to)
            note = self.speed_problem
        except ValueError as error:
            start = end = None
            note = str(error)
        rows = sp.filter_rows(self.speed_all, start, end)
        if self.speed_all and not rows and not note:
            note = "No batch was started inside the chosen date range."
        self.speed_message.configure(text=note)
        total = sp.summary(rows)
        for (value, _c), text in zip(self.speed_tiles, (f"{total['batches']:,}", f"{total['images']:,}",
                                                        self._duration(total["total_minutes"]), f"{total['per_image']} s",
                                                        f"{total['need_look']:,}")):
            value.configure(text=text)
        by_day = self.speed_view.get() == "day"
        self.speed_rows = rows
        self.speed_chart_title.configure(text="Seconds per image, per day" if by_day else "Seconds per image, per batch")
        rows = sorted(rows, key=lambda r: r["batch"])                  # batches in ascending order
        days = sorted(sp.per_day(rows), key=lambda d: d["day"])        # days in ascending order
        avg, day_avg = sp.averages(rows), sp.day_averages(days)
        if by_day:
            self.speed_bars = [(d["day"].strftime("%d-%m-%Y"), d["per_image"]) for d in days]
            heads = [("day", "Date", 100, "w"), ("batches", "Batches", 65, "e"), ("images", "Images", 62, "e"),
                     ("minutes", "Minutes", 68, "e"), ("spi", "Sec / image", 82, "e")]
            lines = [(d["day"].strftime("%d-%m-%Y"), d["batches"], d["images"], d["minutes"], d["per_image"]) for d in days]
            extra = [(("TOTAL", total["batches"], total["images"], total["total_minutes"], total["per_image"]), "total"),
                     (("AVERAGE / day", day_avg["batches"], day_avg["images"], day_avg["minutes"], day_avg["per_image"]), "average")] if rows else []
        else:
            self.speed_bars = [(r["batch"], r["per_image"]) for r in rows]
            heads = [("batch", "Batch", 140, "w"), ("started", "Started", 120, "w"), ("images", "Images", 62, "e"),
                     ("minutes", "Minutes", 68, "e"), ("spi", "Sec / image", 82, "e")]
            lines = [(r["batch"], r["started"].strftime("%Y-%m-%d %H:%M"), r["images"], r["minutes"], r["per_image"])
                     for r in rows]
            extra = [(("TOTAL", "", total["images"], total["total_minutes"], total["per_image"]), "total"),
                     (("AVERAGE / batch", "", avg["images"], avg["minutes"], avg["per_image"]), "average")] if rows else []
        self.speed_table = self._fill_table(self.speed_table_box, heads, lines, extra)
        # the day-wise summary is shown in both views
        day_heads = [("day", "Date", 100, "w"), ("batches", "Batches", 65, "e"), ("images", "Images", 62, "e"),
                     ("minutes", "Minutes", 68, "e"), ("avg", "Avg min / batch", 105, "e"), ("spi", "Sec / image", 82, "e")]
        day_lines = [(d["day"].strftime("%d-%m-%Y"), d["batches"], d["images"], d["minutes"],
                      round(d["minutes"] / d["batches"], 1) if d["batches"] else 0, d["per_image"]) for d in days]
        day_extra = [(("AVERAGE / day", day_avg["batches"], day_avg["images"], day_avg["minutes"], avg["minutes"], day_avg["per_image"]),
                      "average")] if days else []
        self.speed_day_table = self._fill_table(self.speed_day_box, day_heads, day_lines, day_extra)
        self.speed_insights.configure(text="\n".join("•  " + line for line in sp.insights(rows)) or "No batch to analyse.")
        self._draw_speed_chart()

    def _draw_speed_chart(self):
        """Navy bars of the seconds per image (shorter is faster)."""
        canvas = self.speed_chart
        canvas.delete("all")
        bars = getattr(self, "speed_bars", [])
        width = canvas.winfo_width()
        if width < 150:
            return
        top = max([v for _l, v in bars] + [5])
        top = float(int(top) + (0 if top == int(top) else 1))
        label_w, value_w, row_h = 138, 50, 26
        x0, x1 = label_w + 6, width - value_w - 8
        for i, (label, value) in enumerate(bars):
            mid = 12 + i * row_h
            canvas.create_text(4, mid, anchor="w", text=label, font=(FONT, 9), fill=INK)
            canvas.create_rectangle(x0, mid - 7, x1, mid + 7, fill="#cdd5e3", outline="#b3bdd0")
            gloss_bar(canvas, x0, mid - 7, x0 + (x1 - x0) * min(value, top) / top, mid + 7, DARK_BLUE, "#3a6ac4")
            canvas.create_text(width - 12, mid, anchor="e", text=f"{value} s", font=(FONT, 9), fill=INK)
        canvas.configure(scrollregion=(0, 0, width, 12 + len(bars) * row_h))
        self.speed_note.configure(text=f"Bar length: 0 – {top:g} seconds. Shorter is faster.")

    def save_speed_report(self):
        from tkinter import filedialog, messagebox

        if not self.speed_rows:
            messagebox.showinfo("Speed report", "There is nothing to save for the chosen dates.", parent=self.root)
            return
        by_day = self.speed_view.get() == "day"
        target = filedialog.asksaveasfilename(
            parent=self.root, title="Save the speed report", defaultextension=".csv",
            initialdir=str(cfg.DATA_DIR) if cfg.DATA_DIR.is_dir() else None,
            initialfile=f"Speed_{'PerDay' if by_day else 'PerBatch'}_{datetime.now():%Y%m%d_%H%M%S}.csv", filetypes=[("CSV file", "*.csv")])
        if not target:
            return
        try:
            saved = sp.write_report(target, self.speed_rows, by_day)
        except OSError as error:
            messagebox.showerror("Speed report", f"The report could not be saved. {error}", parent=self.root)
            return
        messagebox.showinfo("Speed report", f"Saved:\n{saved}", parent=self.root)

    def sort_plain(self, table, column):
        """Sort a Speed / Volume table by a heading; a second click reverses. A TOTAL line stays at the bottom."""
        current = self.sorting.get(str(table))
        descending = bool(current and current[0] == column and not current[1])
        self.sorting[str(table)] = (column, descending)

        def key(row):
            text = str(table.set(row, column)).replace(",", "").replace(" %", "").strip()
            try:
                return (0, float(text), "")
            except ValueError:
                pass
            try:
                return (0, sp.parse_date(text).toordinal(), "")
            except (ValueError, AttributeError):
                return (1, 0, text.upper())

        fixed = [r for r in table.get_children() if {"total", "average"} & set(table.item(r, "tags"))]
        rows = sorted((r for r in table.get_children() if r not in fixed), key=key, reverse=descending) + fixed
        for position, row in enumerate(rows):
            table.move(row, "", position)
        for name, title in table.titles.items():
            arrow = ("  ▼" if descending else "  ▲") if name == column else ""
            table.heading(name, text=title + arrow)

    # ================================================================ Volume Analysis
    def _volume_screen(self):
        tk = self.tk
        frame = tk.Frame(self.content, bg=BG, highlightbackground=PAGE_BORDER, highlightthickness=2)
        self.volume_from, self.volume_to, self.volume_view = tk.StringVar(), tk.StringVar(), tk.StringVar(value="day")
        bar = self._toolbar(frame)
        self._btn(bar, "⬇  Download report", self.save_volume_report, pady=3, pri=True).pack(side="right", padx=4)
        self._btn(bar, "Refresh", self.load_volume, pady=3).pack(side="right", padx=4)
        self._date_bar(bar, self.volume_from, self.volume_to, self.show_volume).pack(side="left")
        for value, text in (("day", "Day-wise"), ("month", "Month-wise")):
            tk.Radiobutton(bar, text=text, variable=self.volume_view, value=value, command=self.show_volume, bg=BG,
                           font=(FONT, 10), activebackground=BG).pack(side="left", padx=(12, 0))
        self._source_radios(bar).pack(side="left", padx=(16, 0))
        body = tk.Frame(frame, bg=BG)
        body.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        self.volume_tiles = self._tiles(body, [("Total records", DARK_BLUE), ("Printed records", DARK_BLUE),
                                               ("Handwritten records", ORANGE), ("OCR records", DARK_BLUE),
                                               ("% OCR records", GREEN)])
        self.volume_message = tk.Label(body, text="", font=(FONT, 9), bg=BG, fg=ORANGE, anchor="w", justify="left", wraplength=1000)
        self.volume_message.pack(fill="x")
        grid = tk.Frame(body, bg=BG)
        grid.pack(fill="both", expand=True)
        grid.columnconfigure(0, weight=5, uniform="vol")
        grid.columnconfigure(1, weight=2, uniform="vol")
        grid.rowconfigure(0, weight=0)                  # the table section is as high as the Average analysis section
        grid.rowconfigure(1, weight=1)
        self.volume_table_box = tk.Frame(grid, bg=WHITE, highlightbackground=BORDER, highlightthickness=1)
        self.volume_table_box.grid(row=0, column=0, sticky="nsew", padx=(0, 6), pady=(0, 6))
        avg_box = tk.Frame(grid, bg=WHITE, highlightbackground=BORDER, highlightthickness=1)
        avg_box.grid(row=0, column=1, sticky="nsew", padx=(6, 0), pady=(0, 6))
        tk.Label(avg_box, text="Average analysis", font=CHART_TITLE_FONT, bg=WHITE, fg=INK, anchor="w").pack(fill="x", padx=14, pady=(10, 4))
        self.volume_avg_box = tk.Frame(avg_box, bg=WHITE)
        self.volume_avg_box.pack(fill="x", padx=8, pady=(0, 6))
        self.volume_avg_text = tk.Label(avg_box, text="", font=(FONT, 9), bg=WHITE, fg=INK, anchor="nw", justify="left", wraplength=250)
        self.volume_avg_text.pack(fill="x", padx=14, pady=(0, 8))
        avg_box.bind("<Configure>", lambda e: self.volume_avg_text.configure(wraplength=max(180, e.width - 34)))
        chart_box = tk.Frame(grid, bg=WHITE, highlightbackground=BORDER, highlightthickness=1)
        chart_box.grid(row=1, column=0, columnspan=2, sticky="nsew", pady=(6, 0))
        self.volume_chart_title = tk.Label(chart_box, text="Records per day", font=CHART_TITLE_FONT, bg=WHITE, fg=INK, anchor="w")
        self.volume_chart_title.pack(fill="x", padx=14, pady=(10, 2))
        legend = tk.Frame(chart_box, bg=WHITE)
        legend.pack(fill="x", padx=14)
        for colour, text in ((DARK_BLUE, "Printed"), (ORANGE_BAR, "Handwritten"), (GREEN, "OCR records (line)")):
            tk.Frame(legend, bg=colour, width=12, height=12).pack(side="left")
            tk.Label(legend, text=text, font=(FONT, 9), bg=WHITE, fg=INK).pack(side="left", padx=(4, 14))
        self.volume_chart = tk.Canvas(chart_box, bg=WHITE, highlightthickness=0, height=150)
        self.volume_chart.pack(fill="both", expand=True, padx=8, pady=8)
        self.volume_chart.bind("<Configure>", lambda _e: self._draw_volume_chart())
        self.volume_chart_rows = []
        return frame

    def load_volume(self):
        """Read the daily status Excel file (.xls or .xlsx) of the chosen source again."""
        folder = self.volume_dir()
        self.volume_loaded = True
        self.volume_all, self.volume_problem = [], ""
        path = vc.find_file(folder)
        if path is None:
            self.volume_problem = f"No .xls or .xlsx file was found in {folder}."
        else:
            try:
                self.volume_all = vc.read_file(path)
            except vc.VolumeError as error:
                self.volume_problem = str(error)
        self.show_volume()

    def show_volume(self):
        ttk = self.ttk
        try:
            start, end = self._range(self.volume_from, self.volume_to)
            note = self.volume_problem
        except ValueError as error:
            start = end = None
            note = str(error)
        rows = vc.filter_rows(self.volume_all, start, end)
        if self.volume_all and not rows and not note:
            note = "No day is inside the chosen date range."
        self.volume_message.configure(text=note)
        self.volume_rows = rows
        total = vc.totals(rows)
        for (value, _c), text in zip(self.volume_tiles, (f"{total['total']:,}", f"{total['printed']:,}", f"{total['handwritten']:,}",
                                                         f"{total['ocr']:,}", f"{total['percent']}%")):
            value.configure(text=text)
        monthly = self.volume_view.get() == "month"
        shown = vc.by_month(rows) if monthly else rows
        self.volume_chart_rows = shown
        self.volume_chart_title.configure(text="Records per month" if monthly else "Records per day")
        heads = [("sr", "Sr No", 44, "w"), ("day", "Month" if monthly else "Date", 86, "w"), ("total", "Total Images", 98, "e"),
                 ("printed", "Printed Images", 108, "e"), ("hand", "Handwritten Images", 138, "e"),
                 ("ocr", "OCR'd Images", 128, "e"), ("pct", "% OCR'd Images", 110, "e")]
        lines = [(n, r["day"].strftime("%m-%Y" if monthly else "%d-%m-%Y"), f"{r['total']:,}", f"{r['printed']:,}",
                  f"{r['handwritten']:,}", f"{r['ocr']:,}", f"{r['percent']:.2f} %") for n, r in enumerate(shown, 1)]
        extra = [(("", "TOTAL", f"{total['total']:,}", f"{total['printed']:,}", f"{total['handwritten']:,}", f"{total['ocr']:,}",
                   f"{total['percent']:.2f} %"), "total")] if shown else []
        table = self._fill_table(self.volume_table_box, heads, lines, extra, height=7)
        self.volume_table = table
        out = vc.average_analysis(rows, monthly)
        self.volume_avg_text.configure(text="\n".join(out["lines"]) or "No day to analyse.")
        unit = out["unit"]
        a, s = out["averages"], out["sums"]
        count = (f"No. of {unit}s", f"{out['periods']:,}", "")
        self.volume_avg_table = self._fill_table(
            self.volume_avg_box, [("measure", "Measure", 140, "w"), ("sum", "Total", 70, "e"), ("avg", f"Avg / {unit}", 70, "e")],
            [count, ("Total records", f"{s['total']:,}", f"{a['total']:,}"), ("Printed records", f"{s['printed']:,}", f"{a['printed']:,}"),
             ("Handwritten records", f"{s['handwritten']:,}", f"{a['handwritten']:,}"), ("OCR records", f"{s['ocr']:,}", f"{a['ocr']:,}")]
            if rows else [], [(("% OCR (of printed)", f"{s['percent']}%", ""), "average")] if rows else [], height=7)
        self._draw_volume_chart()

    def _draw_volume_chart(self):
        """Grouped columns: printed (navy) and handwritten (orange) records of each day or month."""
        canvas = self.volume_chart
        canvas.delete("all")
        rows = self.volume_chart_rows
        width, height = canvas.winfo_width(), canvas.winfo_height()
        if width < 150 or height < 100 or not rows:
            return
        highest = max(max(r["printed"], r["handwritten"]) for r in rows) or 1
        step = 10 ** (len(str(int(highest))) - 1)
        for nice in (1, 2, 5, 10):
            if nice * step >= highest:
                top = nice * step
                break
        left, bottom, right, upper = 46, height - 26, width - 8, 8
        for i in range(5):
            value = top * i / 4
            y = bottom - (bottom - upper) * i / 4
            canvas.create_line(left, y, right, y, fill="#e5e7eb")
            canvas.create_text(left - 4, y, anchor="e", text=f"{value:,.0f}", font=(FONT, 8), fill=MUTED)
        slot = (right - left) / len(rows)
        bar = max(2, min(26, slot * 0.36))
        every = max(1, int(46 / slot) + (1 if 46 % slot else 0)) if slot < 46 else 1
        monthly = self.volume_view.get() == "month"
        points = []
        for i, r in enumerate(rows):
            centre = left + slot * (i + 0.5)
            for offset, key, colour in ((-bar, "printed", DARK_BLUE), (0, "handwritten", ORANGE_BAR)):
                y = bottom - (bottom - upper) * r[key] / top
                gloss_bar(canvas, centre + offset, y, centre + offset + bar, bottom, colour,
                          "#3a6ac4" if colour == DARK_BLUE else "#ffd37a", horizontal=False)
            points.append((centre, bottom - (bottom - upper) * min(r["ocr"], top) / top))
            if i % every == 0:
                canvas.create_text(centre, bottom + 12, text=r["day"].strftime("%m-%Y" if monthly else "%d-%m"), font=(FONT, 8), fill=MUTED)
        if len(points) > 1:
            canvas.create_line(*[c for pt in points for c in pt], fill=GREEN, width=2)
        for x, y in points:
            canvas.create_oval(x - 3, y - 3, x + 3, y + 3, fill=GREEN, outline=WHITE)

    def save_volume_report(self):
        from tkinter import filedialog, messagebox

        if not self.volume_rows:
            messagebox.showinfo("Volume report", "There is nothing to save for the chosen dates.", parent=self.root)
            return
        monthly = self.volume_view.get() == "month"
        target = filedialog.asksaveasfilename(
            parent=self.root, title="Save the volume report", defaultextension=".csv",
            initialdir=str(cfg.DATA_DIR) if cfg.DATA_DIR.is_dir() else None,
            initialfile=f"Volume_{'MonthWise' if monthly else 'DayWise'}_{datetime.now():%Y%m%d_%H%M%S}.csv", filetypes=[("CSV file", "*.csv")])
        if not target:
            return
        try:
            saved = vc.write_report(target, self.volume_rows, monthly)
        except OSError as error:
            messagebox.showerror("Volume report", f"The report could not be saved. {error}", parent=self.root)
            return
        messagebox.showinfo("Volume report", f"Saved:\n{saved}", parent=self.root)

    # ================================================================ actions
    def save_report(self):
        from tkinter import filedialog, messagebox

        names = list(self.stats_by_batch)
        stem = names[0] if len(names) == 1 else "Batches"
        target = filedialog.asksaveasfilename(
            parent=self.root, title="Save the accuracy report", defaultextension=".csv",
            initialdir=str(cfg.DATA_DIR) if cfg.DATA_DIR.is_dir() else None,
            initialfile=f"{stem}_{self.phase_name.replace(' ', '')}_Accuracy_vs_{'Final' if self.mode == 'final' else 'QC'}_{datetime.now():%Y%m%d_%H%M%S}.csv", filetypes=[("CSV file", "*.csv")])
        if not target:
            return
        try:
            saved = ac.write_report(target, self.stats_by_batch, self.total_stats, self.phase_name)
        except OSError as error:
            messagebox.showerror("Accuracy report", f"The report could not be saved. {error}", parent=self.root)
            return
        messagebox.showinfo("Accuracy report", f"Saved:\n{saved}", parent=self.root)

    def save_changes_report(self):
        """A CSV of only the images with a change: batch number, image name, field, OCR value and Final output / QC value."""
        from tkinter import filedialog, messagebox

        changed = [p for p in self.pairs if p["changed"]]
        if not changed:
            messagebox.showinfo("Changed images", "No image has a change: nothing to save.", parent=self.root)
            return
        names = list(self.stats_by_batch)
        stem = names[0] if len(names) == 1 else "Batches"
        target = filedialog.asksaveasfilename(
            parent=self.root, title="Save the changed images", defaultextension=".csv",
            initialdir=str(cfg.DATA_DIR) if cfg.DATA_DIR.is_dir() else None,
            initialfile=f"{stem}_{self.phase_name.replace(' ', '')}_Changed_vs_{'Final' if self.mode == 'final' else 'QC'}_{datetime.now():%Y%m%d_%H%M%S}.csv",
            filetypes=[("CSV file", "*.csv")])
        if not target:
            return
        try:
            saved = ac.write_changes_report(target, changed, self.other_name, self.phase_name)
        except OSError as error:
            messagebox.showerror("Changed images", f"The report could not be saved. {error}", parent=self.root)
            return
        messagebox.showinfo("Changed images", f"{len(changed)} image(s) with a change saved:\n{saved}", parent=self.root)

    def show_help(self):
        from tkinter import messagebox

        messagebox.showinfo("How the accuracy is worked out", HELP_TEXT, parent=self.root)

    def close(self):
        self.root.destroy()


def main():
    import tkinter as tk

    root = tk.Tk()
    AccuracyApp(root, auto_start=True)
    root.mainloop()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        path = write_crash_log(traceback.format_exc())
        try:
            from tkinter import messagebox

            messagebox.showerror("Prodocs Citation Accuracy Analysis", f"The program could not start.\nDetails: {path}")
        except Exception:
            pass
        sys.exit(1)
