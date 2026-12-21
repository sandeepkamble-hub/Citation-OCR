"""Prodocs Citation QC - a separate application for checking OCR results against the images.

Image on one side, the OCR values on the other (side by side or up and down), an image tree that can be hidden,
corrected fields in dark blue. Ctrl+S saves and moves to the next page. Corrections go to a separate file,
<QC Over folder>\\<BatchName>_QC_Over.csv. The OCR CSV and the images are never changed. Everything stays on this PC.
"""
import os
import sys
import traceback
from datetime import datetime
from pathlib import Path

sys.dont_write_bytecode = True
SRC = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(SRC / "core"), str(SRC / "review_application")]
import app_config as cfg  # noqa: E402
import phases  # noqa: E402
import qc_batches as qb  # noqa: E402
import qc_core as qc  # noqa: E402

INK, MUTED, LINE, BG, WHITE, PANEL = "#1f2328", "#6b7480", "#dcdfe4", "#efede6", "#ffffff", "#f5f3ec"
BLUE, DARK_BLUE, GREEN, ORANGE, RED = "#1769e0", "#0b2e6f", "#16a34a", "#c2410c", "#d0342c"
BORDER = "#8b95a3"
FONT, MONO = "Segoe UI", "Consolas"
# Field order as in the owner's field sheet of the phase (Phase 1: Sr No 1-21; Phase 3: 20 fields), three per row.
def layout_of(fields):
    return tuple(tuple(fields[i:i + 3]) for i in range(0, len(fields), 3))


LAYOUT = layout_of(qc.EDITABLE)
SHORTCUTS = (
    "Ctrl + S\tSave and go to the next page",
    "Save button\tSave this page and stay on it",
    "Page Down / Page Up\tNext / previous page (without marking it checked)",
    "Tab / Shift + Tab\tNext / previous field",
    "Ctrl + B\tHide or show the image tree",
    "F2\tSwitch between side by side and up and down",
    "Ctrl + M\tMagnifier on / off",
    "Ctrl + mouse wheel\tZoom the image",
    "Drag on the image\tMove the image",
    "Click or point at a field\tA light blue box on the image shows where that value was read",
    "Next batch\tSave, then open the next batch you selected",
    "Back to main page\tSave, then choose another batch",
    "Exit\tSave and close the program",
)
assert len(set(qc.EDITABLE)) == len(qc.EDITABLE) == 21
assert len(qc.fields_of(phases.PHASE3)) == 20


def resource(name):
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / "assets" / name


def write_crash_log(text):
    try:
        path = cfg.APP_DIR / "qc_crash_log.txt"
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(f"--- {datetime.now():%Y-%m-%d %H:%M:%S} ---\n{text}\n")
        return path
    except OSError:
        return None


class Viewer:
    """The page image: zoom, drag to move, scroll bars, magnifier."""

    LENS = (260, 170)
    START_SCALE = 0.5

    def __init__(self, tk, ttk, parent, on_zoom=None):
        from PIL import Image, ImageTk

        self.Image, self.ImageTk, self.on_zoom = Image, ImageTk, on_zoom
        self.first_view = True
        self.src, self.scale, self.photo, self.lens_photo, self.mode = None, 1.0, None, None, "page"
        self.magnifier = False
        self.box = None   # [(left, top, right, bottom)] in image pixels: where the shown value was read
        self.frame = tk.Frame(parent, bg=WHITE)
        self.canvas = tk.Canvas(self.frame, bg="#e9e7e0", highlightthickness=0)
        yb = ttk.Scrollbar(self.frame, orient="vertical", command=self.canvas.yview)
        xb = ttk.Scrollbar(self.frame, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=yb.set, xscrollcommand=xb.set)
        yb.pack(side="right", fill="y")
        xb.pack(side="bottom", fill="x")
        self.canvas.pack(side="left", fill="both", expand=True)
        c = self.canvas
        c.bind("<ButtonPress-1>", lambda e: c.scan_mark(e.x, e.y))
        c.bind("<B1-Motion>", lambda e: c.scan_dragto(e.x, e.y, gain=1))
        c.bind("<MouseWheel>", lambda e: c.yview_scroll(-1 if e.delta > 0 else 1, "units"))
        c.bind("<Control-MouseWheel>", lambda e: self.zoom(1.2 if e.delta > 0 else 1 / 1.2))
        c.bind("<Configure>", lambda _e: self.refit())
        c.bind("<Motion>", self.move_lens)
        c.bind("<Leave>", lambda _e: c.delete("lens"))

    def show(self, path):
        self.canvas.delete("all")
        self.src = None
        if path is None:
            return self.message("Image not found in the images folder.")
        try:
            with open(path, "rb") as handle, self.Image.open(handle) as image:
                self.src = image.convert("L")  # 1-bit TIFF to grey, in memory only
        except Exception as error:
            return self.message(f"The image could not be opened ({type(error).__name__}).")
        if self.first_view:                 # owner 2026-12-18: the image starts at 50 % zoom; later images keep the chosen zoom
            self.first_view, self.mode, self.scale = False, "free", self.START_SCALE
        self.refit()

    def message(self, text):
        self.canvas.create_text(24, 24, anchor="nw", text=text, fill=INK, font=(FONT, 12))
        self.report()

    def report(self):
        if self.on_zoom:
            self.on_zoom(f"{round(self.scale * 100)}%" if self.src is not None else "–")

    def refit(self):
        if self.src is None:
            return
        w, h = max(1, self.canvas.winfo_width()), max(1, self.canvas.winfo_height())
        if self.mode == "width":
            self.scale = w / self.src.width
        elif self.mode == "page":
            self.scale = min(w / self.src.width, h / self.src.height)
        self.draw()

    def fit(self, mode):
        self.mode = mode
        self.refit()

    def zoom(self, factor):
        if self.src is None:
            return
        self.mode = "free"
        self.scale = min(4.0, max(0.03, self.scale * factor))
        self.draw()

    def draw(self):
        size = (max(1, round(self.src.width * self.scale)), max(1, round(self.src.height * self.scale)))
        self.photo = self.ImageTk.PhotoImage(self.src.resize(size, self.Image.BILINEAR, reducing_gap=2.0))
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, anchor="nw", image=self.photo)
        self.canvas.configure(scrollregion=(0, 0, size[0], size[1]))
        self.canvas.xview_moveto(0)
        self.canvas.yview_moveto(0)
        self.draw_box()
        self.report()

    def set_box(self, rects):
        """Show a light blue box on the image where a value was read (an empty list removes it)."""
        self.box = list(rects) or None
        self.draw_box()
        if self.box and self.src is not None:
            self.reveal(self.box[0])

    def draw_box(self):
        self.canvas.delete("annot")
        if self.src is None or not self.box:
            return
        s = self.scale
        for left, top, right, bottom in self.box:
            self.canvas.create_rectangle(left * s - 5, top * s - 5, right * s + 5, bottom * s + 5, outline="#3b9dff",
                                         width=3, fill="#bfe3ff", stipple="gray50", tags="annot")

    def reveal(self, rect):
        """Scroll to the box, only when it is not fully in view."""
        s = self.scale
        left, top, right, bottom = (v * s for v in rect)
        total_w, total_h = self.src.width * s, self.src.height * s
        x0, x1 = self.canvas.xview()
        y0, y1 = self.canvas.yview()
        if left >= x0 * total_w and right <= x1 * total_w and top >= y0 * total_h and bottom <= y1 * total_h:
            return
        self.canvas.xview_moveto(max(0.0, ((left + right) / 2 - self.canvas.winfo_width() / 2) / total_w))
        self.canvas.yview_moveto(max(0.0, ((top + bottom) / 2 - self.canvas.winfo_height() / 2) / total_h))

    def move_lens(self, event):
        self.canvas.delete("lens")
        if not self.magnifier or self.src is None:
            return
        cx, cy = self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)
        zoom = 2.0
        half_w, half_h = self.LENS[0] / zoom / 2, self.LENS[1] / zoom / 2
        sx, sy = cx / self.scale, cy / self.scale
        crop = self.src.crop((int(sx - half_w), int(sy - half_h), int(sx + half_w), int(sy + half_h)))
        self.lens_photo = self.ImageTk.PhotoImage(crop.resize(self.LENS, self.Image.BICUBIC))
        x = cx + 24 if event.x + 24 + self.LENS[0] < self.canvas.winfo_width() else cx - 24 - self.LENS[0]
        y = cy + 24 if event.y + 24 + self.LENS[1] < self.canvas.winfo_height() else cy - 24 - self.LENS[1]
        self.canvas.create_image(x, y, anchor="nw", image=self.lens_photo, tags="lens")
        self.canvas.create_rectangle(x, y, x + self.LENS[0], y + self.LENS[1], outline=INK, width=2, tags="lens")


class QcApp:
    def __init__(self, root):
        import tkinter as tk
        from tkinter import ttk

        self.tk, self.ttk, self.root = tk, ttk, root
        root.title(f"Prodocs Citation QC  -  {cfg.COMPANY_NAME}")
        width, height = min(1400, root.winfo_screenwidth() - 20), min(860, root.winfo_screenheight() - 80)
        root.geometry(f"{width}x{height}+0+0")
        root.minsize(min(1000, width), min(640, height))
        try:
            root.state("zoomed")  # fill the screen on Windows
        except Exception:
            pass
        root.configure(bg=BG)
        self.ocr_rows = self.rows = self.index = None
        self.pos, self.dirty, self.layout, self.tree_visible = 0, False, "side", True
        self.images_var = tk.StringVar(value=str(cfg.IMAGES_DIR))
        self.ocr_root, self.qc_root = cfg.PRODUCTION_CSV_DIR, cfg.QC_OVER_DIR   # fixed places (C:\\Citations_new)
        self.phase_var = tk.StringVar(value=phases.PHASE1.name)    # the phase being checked (owner 2026-12-17)
        self.fields = qc.EDITABLE                                # its fields (set again from the CSV when a batch is opened)
        self.entries, self.queue, self.queue_pos, self.note_prefix = {}, [], 0, ""
        self.details_dir, self.boxes, self.focus_field, self.hover_field = None, {}, None, None
        self.value_vars, self.parts, self.verified, self.state = {}, {}, {}, {}
        self._loading = True
        self._style()
        self.review_frame = None
        self._setup_screen()
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind_all("<Control-s>", lambda _e: self.save_and_next())
        root.bind_all("<Next>", lambda _e: self.next())     # Page Down
        root.bind_all("<Prior>", lambda _e: self.prev())    # Page Up
        root.bind_all("<Control-b>", lambda _e: self.toggle_tree())
        root.bind_all("<F2>", lambda _e: self.toggle_layout())
        root.bind_all("<Control-m>", lambda _e: self.toggle_magnifier())

    # ================================================================ main page (choose batch and CSV)
    def _style(self):
        style = self.ttk.Style()
        style.theme_use("clam")
        style.configure("Treeview", rowheight=26, font=(FONT, 10), background=WHITE, fieldbackground=WHITE,
                        borderwidth=0)
        style.map("Treeview", background=[("selected", DARK_BLUE)], foreground=[("selected", WHITE)])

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

    def _setup_screen(self):
        tk, ttk = self.tk, self.ttk
        frame = tk.Frame(self.root, bg=BG)
        frame.pack(fill="both", expand=True)
        card = tk.Frame(frame, bg=WHITE, highlightbackground=LINE, highlightthickness=1)
        card.place(relx=0.5, rely=0.5, anchor="center")
        self._logo(card, 230).pack(padx=40, pady=(22, 4))
        tk.Label(card, text="Citation QC", font=(FONT, 18, "bold"), bg=WHITE, fg=INK).pack()
        tk.Label(card, text="Choose the batches to check. The OCR CSV is found automatically. "
                            "Your corrections are saved in a separate file.",
                 font=(FONT, 10), bg=WHITE, fg=MUTED).pack(pady=(2, 6))
        body = tk.Frame(card, bg=WHITE)
        body.pack(padx=40, fill="x")
        tk.Label(body, text="Images folder (the batch folders with the TIFF images)", font=(FONT, 10, "bold"), bg=WHITE,
                 fg=INK).pack(anchor="w", pady=(6, 0))
        line = tk.Frame(body, bg=WHITE)
        line.pack(fill="x", pady=3)
        tk.Entry(line, textvariable=self.images_var, width=70, font=(FONT, 10), relief="solid", bd=1).pack(
            side="left", fill="x", expand=True, ipady=4)
        tk.Button(line, text="Browse…", command=self.pick_images, bg=WHITE, relief="solid", bd=1, padx=10,
                  font=(FONT, 10)).pack(side="left", padx=(6, 0))
        tk.Button(line, text="Refresh", command=self.refresh_batches, bg=WHITE, relief="solid", bd=1, padx=10,
                  font=(FONT, 10)).pack(side="left", padx=(6, 0))
        phase_row = tk.Frame(body, bg=WHITE)
        phase_row.pack(fill="x", pady=(6, 0))
        tk.Label(phase_row, text="Phase to check", font=(FONT, 10, "bold"), bg=WHITE, fg=INK).pack(side="left")
        phase_box = ttk.Combobox(phase_row, textvariable=self.phase_var, values=list(phases.BY_NAME), state="readonly",
                                 width=10, font=(FONT, 10))
        phase_box.pack(side="left", padx=(8, 0))
        phase_box.bind("<<ComboboxSelected>>", lambda _e: self.refresh_batches())
        self.where_label = tk.Label(body, text="", font=(FONT, 9), bg=WHITE, fg=MUTED, justify="left", anchor="w")
        self.where_label.pack(anchor="w", pady=(2, 6))
        tk.Label(body, text="Batches  (select one or more: they are opened one after the other)",
                 font=(FONT, 10, "bold"), bg=WHITE, fg=INK).pack(anchor="w")
        box = tk.Frame(body, bg=WHITE, highlightbackground=LINE, highlightthickness=1)
        box.pack(fill="x", pady=4)
        self.batch_table = ttk.Treeview(box, columns=("batch", "date", "images", "status"), show="headings",
                                        height=9, selectmode="extended")
        for key, title, width in (("batch", "Batch", 230), ("date", "OCR date", 100), ("images", "Images", 100),
                                  ("status", "QC status", 240)):
            self.batch_table.heading(key, text=title, anchor="w")
            self.batch_table.column(key, width=width, anchor="w")
        self.batch_table.tag_configure("missing", foreground="#9aa3af")
        scroll = ttk.Scrollbar(box, orient="vertical", command=self.batch_table.yview)
        self.batch_table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.batch_table.pack(side="left", fill="x", expand=True)
        self.batch_table.bind("<Double-1>", lambda _e: self.open_review())
        self.setup_message = tk.Label(card, text="", font=(FONT, 10), bg=WHITE, fg=ORANGE, wraplength=700,
                                      justify="left")
        self.setup_message.pack(padx=40, pady=(6, 0), anchor="w")
        buttons = tk.Frame(card, bg=WHITE)
        buttons.pack(pady=(8, 18))
        tk.Button(buttons, text="Select all ready", command=self.select_all, bg=WHITE, relief="solid", bd=1,
                  font=(FONT, 10), padx=14, pady=6, cursor="hand2").pack(side="left", padx=(0, 12))
        tk.Button(buttons, text="Open for review  ▶", command=self.open_review, bg=DARK_BLUE, fg=WHITE, relief="flat",
                  font=(FONT, 11, "bold"), padx=26, pady=8, cursor="hand2").pack(side="left")
        tk.Button(buttons, text="Exit", command=self.close, bg=WHITE, relief="solid", bd=1, font=(FONT, 11), padx=22,
                  pady=7, cursor="hand2").pack(side="left", padx=(12, 0))
        tk.Label(card, text=f"{cfg.COMPANY_NAME}  ·  Everything stays on this PC", font=(FONT, 8), bg=WHITE,
                 fg=MUTED).pack(pady=(0, 12))
        self.setup_frame = frame
        self.refresh_batches()
        return frame

    def refresh_batches(self):
        """List the batches that have an OCR CSV and/or an image folder, with their QC status."""
        phase = phases.get(self.phase_var.get())
        self.entries = {e["batch"]: e for e in qb.available_batches(self.ocr_root, Path(self.images_var.get().strip()),
                                                                     self.qc_root, phase)}
        self.batch_table.delete(*self.batch_table.get_children())
        for batch, e in self.entries.items():
            status = e["status"] if e["csv"] else "No OCR CSV found"
            if e["csv"] and not e["images"]:
                status = "Images not found"
            self.batch_table.insert("", "end", iid=batch, tags=() if e["ready"] else ("missing",),
                                    values=(batch, e["date"] or "–", "Found" if e["images"] else "Not found", status))
        today = datetime.now().strftime(cfg.DATE_FOLDER_FORMAT)
        sub = "" if phase is phases.PHASE1 else "\\" + phase.folder
        self.where_label.configure(text=f"{phase.name} OCR CSV files are searched in:  {self.ocr_root}\\<date>\\{phase.folder}\n"
                                        f"Corrected files are saved in:  {self.qc_root}\\{today}{sub}")
        self.setup_message.configure(text="" if self.entries else "No batches found. Check the images folder.")

    def select_all(self):
        self.batch_table.selection_set([b for b, e in self.entries.items() if e["ready"]])

    def pick_images(self):
        from tkinter import filedialog

        folder = filedialog.askdirectory(parent=self.root, title="Choose the images folder (it holds the batch folders)",
                                         initialdir=self.images_var.get() or None)
        if folder:
            self.images_var.set(os.path.normpath(folder))
            self.refresh_batches()

    def open_review(self):
        chosen = [b for b in self.batch_table.get_children() if b in self.batch_table.selection()]
        if not chosen:
            self.setup_message.configure(text="Select one or more batches in the list first.")
            return
        not_ready = [b for b in chosen if not self.entries[b]["ready"]]
        self.queue = [self.entries[b] for b in chosen if self.entries[b]["ready"]]
        if not self.queue:
            self.setup_message.configure(text="The selected batch has no OCR CSV or no images: " + ", ".join(not_ready))
            return
        self.queue_pos, self.note_prefix = 0, ("Skipped (no CSV or images): " + ", ".join(not_ready) + ". "
                                               if not_ready else "")
        self.open_queue_item()

    def open_queue_item(self):
        entry = self.queue[self.queue_pos]
        try:
            self.load(str(entry["csv"]), str(entry["images"]), str(qb.qc_dir_for(self.qc_root, entry["batch"], phase=self.phase_var.get())))
        except qc.QcError as error:
            self.setup_message.configure(text=str(error))

    # ================================================================ loading
    def load(self, csv_path, images_dir, qc_dir, details_dir="auto"):
        if not csv_path or not Path(csv_path).is_file():
            raise qc.QcError("The OCR CSV file was not found.")
        if not images_dir or not Path(images_dir).is_dir():
            raise qc.QcError("The images folder was not found.")
        if not qc_dir:
            raise qc.QcError("The QC Over folder is not set.")
        ocr_rows = qc.load_ocr_csv(csv_path)
        self.fields = tuple(ocr_rows[0])[2:]              # the fields of this CSV's phase
        index = qc.image_index(images_dir)
        batch = qc.batch_name(ocr_rows, csv_path)
        qc_csv, changes_csv, progress_csv = qc.qc_paths(qc_dir, batch)
        if qc_csv.resolve() == Path(csv_path).resolve():
            raise qc.QcError("The QC Over folder must be different from the folder of the OCR CSV.")
        self.ocr_rows, self.index, self.batch = ocr_rows, index, batch
        self.qc_csv, self.changes_csv, self.progress_csv = qc_csv, changes_csv, progress_csv
        names = [r["ImageNumber"] for r in ocr_rows]
        for r in ocr_rows:                       # all data in upper case (in memory only; the OCR CSV file is not changed)
            for f in self.fields:
                r[f] = r[f].upper()
        self.rows, resumed = qc.start_rows(ocr_rows, qc_csv)
        for r in self.rows:
            for f in self.fields:
                r[f] = r[f].upper()
        self.state = qc.load_progress(progress_csv, names)
        self.verified = {i: set(self.fields) if self.state[n]["reviewed"] else set() for i, n in enumerate(names)}
        self.dirty, self.pos = False, 0
        self.details_dir = qb.find_details_dir(cfg.LOG_DIR, batch) if details_dir == "auto" else details_dir
        self.boxes, self.focus_field, self.hover_field = {}, None, None
        self.setup_frame.pack_forget()
        if self.review_frame is not None:
            self.review_frame.destroy()
        self.review_frame = self._review_screen()
        found = sum(qc.find_image(index, n) is not None for n in names)
        note = (self.note_prefix + ("Continuing your earlier QC file. " if resumed else "")
                + f"{found} of {len(names)} images found. "
                + ("" if self.details_dir else "OCR details not found: the box on the image is not available."))
        self.note_prefix = ""
        self.fill_tree()
        self.goto(0)
        self.set_status(note)

    # ================================================================ review screen
    def _review_screen(self):
        tk = self.tk
        frame = tk.Frame(self.root, bg=BG)
        frame.pack(fill="both", expand=True)
        self._top_bar(frame)
        self.body = tk.Frame(frame, bg=BG)
        self.body.pack(fill="both", expand=True)
        self.tree_frame = self._tree_panel(self.body)
        self.tree_frame.pack(side="left", fill="y")
        self.panes = tk.PanedWindow(self.body, orient="horizontal", sashwidth=7, bg=BG, bd=0, sashrelief="flat")
        self.panes.pack(side="left", fill="both", expand=True)
        self.image_frame = self._image_panel(self.panes)
        self.data_frame = self._data_panel(self.panes)
        self.tree_visible = True
        self.apply_layout()
        return frame

    def _btn(self, parent, text, command, **kw):
        options = dict(bg=WHITE, fg=INK, relief="flat", bd=0, highlightthickness=1, highlightbackground="#9aa3af",
                       activebackground="#e8eaee", padx=12, pady=5, font=(FONT, 10), cursor="hand2")
        options.update(kw)
        return self.tk.Button(parent, text=text, command=command, **options)

    def _top_bar(self, parent):
        tk = self.tk
        bar = tk.Frame(parent, bg=PANEL, highlightbackground=LINE, highlightthickness=1)
        bar.pack(fill="x")
        self.tree_button = self._btn(bar, "☰  Images", self.toggle_tree, padx=10, pady=3)
        self.tree_button.pack(side="left", padx=(8, 4), pady=4)
        self._logo(bar, 110, PANEL).pack(side="left", padx=8)
        titles = tk.Frame(bar, bg=PANEL)
        titles.pack(side="left", padx=10)
        self.title_label = tk.Label(titles, text="", font=(FONT, 10, "bold"), bg=PANEL, fg=INK, anchor="w")
        self.title_label.pack(fill="x")
        self.path_label = tk.Label(titles, text="", font=(FONT, 8), bg=PANEL, fg=MUTED, anchor="w", justify="left",
                                   wraplength=250)
        self.path_label.pack(fill="x")
        tools = tk.Frame(bar, bg=PANEL)
        tools.pack(side="left", padx=(6, 0))
        self.zoom_label = tk.Label(tools, text="–", width=5, font=(FONT, 10), bg=WHITE, relief="flat", bd=0,
                                   highlightthickness=1, highlightbackground="#9aa3af")
        self._btn(tools, "−", lambda: self.viewer.zoom(1 / 1.25), padx=7, pady=3).pack(side="left")
        self.zoom_label.pack(side="left", padx=4, ipady=3)
        self._btn(tools, "+", lambda: self.viewer.zoom(1.25), padx=8, pady=3).pack(side="left")
        self._btn(tools, "Fit", lambda: self.viewer.fit("page"), padx=8, pady=3).pack(side="left", padx=(6, 0))
        self._btn(tools, "Width", lambda: self.viewer.fit("width"), padx=8, pady=3).pack(side="left", padx=(4, 0))
        self.magnifier_button = self._btn(tools, "🔍 Lens", self.toggle_magnifier, padx=8, pady=3)
        self.magnifier_button.pack(side="left", padx=(6, 0))
        self._btn(bar, "Exit", self.close, pady=3, fg=RED).pack(side="right", padx=(4, 8))
        self._btn(bar, "◀  Back to main page", self.back_to_main, pady=3).pack(side="right", padx=4)
        if len(self.queue) > 1:
            self.batch_button = self._btn(bar, "Next batch ▶▶", self.next_batch, pady=3, fg=DARK_BLUE)
            self.batch_button.pack(side="right", padx=4)
            self.batch_button.configure(state="normal" if self.queue_pos < len(self.queue) - 1 else "disabled")
        self._btn(bar, "Shortcuts", self.show_shortcuts, relief="flat", bg=PANEL, pady=3).pack(side="right", padx=2)
        self.layout_button = self._btn(bar, "", self.toggle_layout, relief="flat", bg=PANEL, pady=3)
        self.layout_button.pack(side="right")

    def _tree_panel(self, parent):
        tk, ttk = self.tk, self.ttk
        frame = tk.Frame(parent, bg=WHITE, width=220, highlightbackground=LINE, highlightthickness=1)
        frame.pack_propagate(False)
        head = tk.Frame(frame, bg=PANEL)
        head.pack(fill="x")
        tk.Label(head, text="IMAGES", font=(FONT, 9, "bold"), bg=PANEL, fg=MUTED).pack(side="left", padx=10, pady=6)
        close = tk.Label(head, text="◀ hide", font=(FONT, 9), bg=PANEL, fg=MUTED, cursor="hand2")
        close.pack(side="right", padx=10)
        close.bind("<Button-1>", lambda _e: self.toggle_tree())
        self.tree_summary = tk.Label(frame, text="", font=(FONT, 9), bg=WHITE, fg=MUTED, anchor="w")
        self.tree_summary.pack(fill="x", padx=10, pady=(4, 0))
        inner = tk.Frame(frame, bg=WHITE)
        inner.pack(fill="both", expand=True, pady=4)
        self.tree = ttk.Treeview(inner, show="tree", selectmode="browse")
        scroll = ttk.Scrollbar(inner, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.tag_configure("reviewed", foreground=GREEN)
        self.tree.tag_configure("changed", foreground=DARK_BLUE)
        self.tree.bind("<<TreeviewSelect>>", self.tree_selected)
        tk.Label(frame, text="✓ checked      ✎ corrected", font=(FONT, 8), bg=WHITE, fg=MUTED).pack(pady=(0, 6))
        return frame

    def _image_panel(self, parent):
        tk = self.tk
        frame = tk.Frame(parent, bg=BG)
        self.viewer = Viewer(tk, self.ttk, frame, on_zoom=lambda text: self.zoom_label.configure(text=text))
        self.viewer.frame.pack(fill="both", expand=True, padx=4, pady=4)
        return frame

    def _data_panel(self, parent):
        tk = self.tk
        frame = tk.Frame(parent, bg=WHITE)
        mid = tk.Frame(frame, bg=WHITE)
        mid.pack(fill="both", expand=True)
        canvas = tk.Canvas(mid, bg=WHITE, highlightthickness=0)
        scroll = self.ttk.Scrollbar(mid, orient="vertical", command=canvas.yview)
        inner = tk.Frame(canvas, bg=WHITE)
        inner.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
        window = canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(window, width=e.width))
        canvas.configure(yscrollcommand=scroll.set)
        for widget in (canvas, inner):
            widget.bind("<MouseWheel>", lambda e: canvas.yview_scroll(-1 if e.delta > 0 else 1, "units"))
        scroll.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        self._build_fields(inner)

        foot = tk.Frame(frame, bg=PANEL, highlightbackground=LINE, highlightthickness=1)
        foot.pack(fill="x", side="bottom")
        buttons = tk.Frame(foot, bg=PANEL)
        buttons.pack(fill="x", padx=10, pady=8)
        self.save_button = self._btn(buttons, "💾  Save", self.save, bg=BLUE, fg=WHITE, highlightbackground=BLUE,
                                     font=(FONT, 10, "bold"), activebackground=BLUE, activeforeground=WHITE)
        self.save_button.pack(side="left")
        self.prev_button = self._btn(buttons, "◀  Previous", self.prev)
        self.prev_button.pack(side="left", padx=(8, 0))
        self.next_button = self._btn(buttons, "Next  ▶", self.next)
        self.next_button.pack(side="left", padx=(8, 0))
        self.next_all = tk.Button(buttons, text="✔  All checked, next", command=self.save_and_next, bg="#111827",
                                  fg=WHITE, relief="flat", padx=16, pady=5, font=(FONT, 10, "bold"), cursor="hand2")
        self.next_all.pack(side="right")
        info = tk.Frame(foot, bg=PANEL)
        info.pack(fill="x", padx=10, pady=(0, 6))
        self.verified_label = tk.Label(info, text="", font=(FONT, 10, "bold"), bg=PANEL, fg=INK)
        self.verified_label.pack(side="left")
        self.saved_label = tk.Label(info, text="", font=(FONT, 10, "bold"), bg=PANEL, fg=MUTED)
        self.saved_label.pack(side="left", padx=10)
        self.status = tk.Label(info, text="", font=(FONT, 9), bg=PANEL, fg=MUTED, anchor="e")
        self.status.pack(side="right", fill="x", expand=True)
        return frame

    def _build_fields(self, inner):
        self.value_vars, self.parts = {}, {}
        for column in range(3):
            inner.columnconfigure(column, weight=1, uniform="field")
        for r, row in enumerate(layout_of(self.fields)):
            for c, field in enumerate(row):
                self._field_widget(inner, field).grid(row=r, column=c, sticky="we", padx=10, pady=(10, 4))

    def _field_widget(self, parent, field):
        tk = self.tk
        box = tk.Frame(parent, bg=WHITE)
        name = tk.Label(box, text=field.upper(), font=(FONT, 8, "bold"), bg=WHITE, fg=MUTED, anchor="w")
        name.pack(fill="x")
        var = tk.StringVar()
        entry = tk.Entry(box, textvariable=var, font=(MONO, 14), relief="flat", bd=0, bg=WHITE, fg=INK,
                         highlightthickness=2, highlightbackground=BORDER, highlightcolor="#111827")
        entry.pack(fill="x", ipady=6, pady=(3, 0))
        was = tk.Label(box, text="", font=(FONT, 8), bg=WHITE, fg=DARK_BLUE, anchor="w")   # shown only when corrected
        var.trace_add("write", lambda *_a, f=field: self.value_edited(f))
        entry.bind("<FocusIn>", lambda _e, f=field: self.set_focus_field(f))
        entry.bind("<FocusOut>", lambda _e, f=field: self.set_focus_field(None, only=f))
        entry.bind("<Enter>", lambda _e, f=field: self.set_hover_field(f))
        entry.bind("<Leave>", lambda _e: self.set_hover_field(None))
        self.value_vars[field] = var
        self.parts[field] = {"name": name, "was": was, "entry": entry}
        return box

    # ================================================================ image tree
    def fill_tree(self):
        self.tree.delete(*self.tree.get_children())
        names = [r["ImageNumber"] for r in self.rows]
        for group, positions in qc.tree_groups(names):
            self.tree.insert("", "end", iid=f"g:{group}", text=group, open=True)
            for position in positions:
                self.tree.insert(f"g:{group}", "end", iid=f"r{position}", text=names[position])
        self.refresh_tree()

    def record_mark(self, i):
        name = self.rows[i]["ImageNumber"]
        reviewed = self.state[name]["reviewed"]
        changed = any(self.rows[i][f] != self.ocr_rows[i][f] for f in self.fields)
        marks = ("✓" if reviewed else "") + ("✎" if changed else "")
        tags = (("reviewed",) if reviewed else ()) + (("changed",) if changed else ())
        return name, marks, tags

    def refresh_tree(self, only=None):
        for i in ([only] if only is not None else range(len(self.rows))):
            name, marks, tags = self.record_mark(i)
            self.tree.item(f"r{i}", text=f"{marks:<3} {name}" if marks else f"     {name}", tags=tags)
        names = [r["ImageNumber"] for r in self.rows]
        for group, positions in qc.tree_groups(names):
            done = sum(self.state[names[p]]["reviewed"] for p in positions)
            self.tree.item(f"g:{group}", text=f"{group}   ({done}/{len(positions)})")
        total = sum(s["reviewed"] for s in self.state.values())
        self.tree_summary.configure(text=f"{total} of {len(self.rows)} pages checked")

    def tree_selected(self, _event=None):
        if self._loading or self.rows is None:
            return
        selected = self.tree.selection()
        if selected and selected[0].startswith("r") and int(selected[0][1:]) != self.pos:
            self.goto(int(selected[0][1:]))   # (the page already shown is ignored, so no event loop)

    def toggle_tree(self):
        if self.rows is None:
            return
        self.tree_visible = not self.tree_visible
        if self.tree_visible:
            self.tree_frame.pack(side="left", fill="y", before=self.panes)
        else:
            self.tree_frame.pack_forget()
        self.tree_button.configure(relief="flat")

    # ================================================================ layout
    def apply_layout(self):
        for pane in (self.image_frame, self.data_frame):
            try:
                self.panes.forget(pane)
            except Exception:
                pass
        horizontal = self.layout == "side"
        self.panes.configure(orient="horizontal" if horizontal else "vertical")
        first, second = (self.data_frame, self.image_frame) if horizontal else (self.image_frame, self.data_frame)
        self.panes.add(first, stretch="always", minsize=420 if horizontal else 180)   # side by side: fields | image
        self.panes.add(second, stretch="always", minsize=440 if horizontal else 220)
        self.layout_button.configure(text="▥ Side" if horizontal else "▤ Stacked")
        self.place_divider()
        self.root.after(300, self.place_divider)   # again when the window has reached its final (maximised) size

    def place_divider(self):
        """Side by side: fields 55 % on the left, image 45 % on the right. Up and down: half and half."""
        try:
            if self.rows is None:
                return
            self.root.update_idletasks()
            if self.layout == "side":
                self.panes.sash_place(0, round(self.panes.winfo_width() * 0.55), 1)
            else:
                self.panes.sash_place(0, 1, round(self.panes.winfo_height() * 0.5))
        except Exception:
            pass

    def toggle_layout(self):
        if self.rows is None:
            return
        self.layout = "stacked" if self.layout == "side" else "side"
        self.apply_layout()

    def toggle_magnifier(self):
        if self.rows is None:
            return
        self.viewer.magnifier = not self.viewer.magnifier
        self.magnifier_button.configure(bg=DARK_BLUE if self.viewer.magnifier else WHITE,
                                        fg=WHITE if self.viewer.magnifier else INK)
        self.viewer.canvas.delete("lens")

    def show_shortcuts(self):
        from tkinter import messagebox

        messagebox.showinfo("Shortcuts", "\n".join(SHORTCUTS), parent=self.root)

    # ================================================================ behaviour
    def set_status(self, text, colour=MUTED):
        self.status.configure(text=text, fg=colour)

    def goto(self, index):
        if self.rows is None or not 0 <= index < len(self.rows):
            return
        self.commit()
        self.pos = index
        row = self.rows[index]
        self._loading = True
        for field in self.fields:
            self.value_vars[field].set(row[field])
        self._loading = False
        name = row["ImageNumber"]
        found = qc.find_image(self.index, name)
        count = f" ({self.queue_pos + 1} of {len(self.queue)})" if len(self.queue) > 1 else ""
        self.title_label.configure(text=f"BATCH: {self.batch}{count}   ·   {name}")
        self.path_label.configure(text=str(Path(found).resolve()) if found else "IMAGE NOT FOUND")
        self.prev_button.configure(state="normal" if index > 0 else "disabled")
        self.next_button.configure(text=f"Next  ▶   ({index + 1} / {len(self.rows)})",
                                  state="normal" if index < len(self.rows) - 1 else "disabled")
        self.viewer.show(found)
        details = qb.load_details(self.details_dir, name)
        self.boxes = {f: r for f in self.fields if (r := qb.field_rectangles(details, f, self.ocr_rows[index][f]))}
        self.annotate()
        self.refresh_all()
        if self.tree.selection() != (f"r{index}",):
            self.tree.selection_set(f"r{index}")
        self.tree.see(f"r{index}")

    def set_focus_field(self, field, only=None):
        if only is None or self.focus_field == only:
            self.focus_field = field
        self.annotate()

    def set_hover_field(self, field):
        self.hover_field = field
        self.annotate()

    def annotate(self):
        """The light blue box on the image for the field the pointer is on (or the cursor is in)."""
        if self.rows is None:
            return
        field = self.hover_field or self.focus_field
        self.viewer.set_box(self.boxes.get(field, []) if field else [])

    def style_field(self, field):
        parts = self.parts[field]
        value, original = self.rows[self.pos][field], self.ocr_rows[self.pos][field]
        entry = parts["entry"]
        if value != original:   # corrected: dark blue
            entry.configure(bg=DARK_BLUE, fg=WHITE, insertbackground=WHITE, highlightbackground=DARK_BLUE, highlightcolor=DARK_BLUE)
            parts["name"].configure(fg=DARK_BLUE)
            parts["was"].configure(text=f"OCR read: {original or '(blank)'}")
            parts["was"].pack(fill="x", after=entry)
        else:
            entry.configure(bg=WHITE, fg=INK, insertbackground=INK, highlightbackground=BORDER, highlightcolor="#111827")
            parts["name"].configure(fg=MUTED)
            parts["was"].pack_forget()

    def refresh_all(self):
        for field in self.fields:
            self.style_field(field)
        self.refresh_footer()
        self.refresh_tree(self.pos)
        self.saved_label.configure(text="● Unsaved" if self.dirty else "✓ Saved", fg=ORANGE if self.dirty else MUTED)

    def refresh_footer(self):
        row = self.rows[self.pos]
        corrected = sum(row[f] != self.ocr_rows[self.pos][f] for f in self.fields)
        text = "Page checked" if self.state[row["ImageNumber"]]["reviewed"] else "Not checked yet"
        self.verified_label.configure(text=text + (f"     {corrected} corrected" if corrected else ""))

    def value_edited(self, field):
        if self._loading or self.rows is None:
            return
        text = self.value_vars[field].get()
        if text != text.upper():
            text = text.upper()                         # typing is turned into capitals
            self.value_vars[field].set(text)            # (Tk does not run this trace again for its own change)
        self.rows[self.pos][field] = text
        self.dirty = True
        self.style_field(field)
        self.refresh_footer()
        self.refresh_tree(self.pos)
        self.saved_label.configure(text="● Unsaved", fg=ORANGE)

    def prev(self):
        if self.rows is not None:
            self.goto(self.pos - 1)

    def next(self):
        if self.rows is not None:
            self.goto(self.pos + 1)

    def save_and_next(self):
        """Ctrl+S and 'All checked, next': mark this page as checked, save, and open the next page."""
        if self.rows is None:
            return
        name = self.rows[self.pos]["ImageNumber"]
        self.verified[self.pos] = set(self.fields)
        self.state[name].update(reviewed=True, at=f"{datetime.now():%Y-%m-%d %H:%M:%S}")
        self.dirty = True
        if not self.save():
            return
        if self.pos < len(self.rows) - 1:
            self.goto(self.pos + 1)
        elif self.queue_pos < len(self.queue) - 1:   # last page of this batch: go on with the next selected batch
            self.next_batch(finished=True)
        else:
            self.refresh_all()
            self.set_status("This was the last page. All saved." + (" All selected batches are done."
                                                                    if len(self.queue) > 1 else ""), GREEN)

    def next_batch(self, finished=False):
        """Save, then open the next batch of the selection (no need to go back to the main page)."""
        if self.rows is None or self.queue_pos >= len(self.queue) - 1 or not self.commit():
            return
        done = self.batch
        self.queue_pos += 1
        self.note_prefix = (f"Batch {done} " + ("finished" if finished else "saved") + ". Now batch "
                            f"{self.queue[self.queue_pos]['batch']}. ")
        self.open_queue_item()

    def commit(self):
        return self.save(quiet=True) if self.dirty else True

    def save(self, quiet=False):
        """The Save button: saves the corrections so far and stays on this page."""
        if self.rows is None:
            return False
        try:
            changed = qc.save_qc(self.qc_csv, self.changes_csv, self.ocr_rows, self.rows)
            qc.save_progress(self.progress_csv, self.state)
        except OSError as error:
            self.set_status(f"NOT SAVED ({type(error).__name__}). Check the QC Over folder.", RED)
            if not quiet:
                from tkinter import messagebox

                messagebox.showerror("Not saved", "Your corrections could not be saved. " + str(error), parent=self.root)
            return False
        self.dirty = False
        self.saved_label.configure(text="✓ Saved", fg=GREEN)
        if not quiet:
            self.flash_saved()
        self.set_status(f"Saved {datetime.now():%H:%M:%S}  ·  {changed} corrected value(s)  ·  {self.qc_csv}")
        return True

    def flash_saved(self):
        """After a click on Save: the button says 'Saved' for a moment, so the click is clearly seen."""
        self.save_button.configure(text="✓  Saved", bg=GREEN, highlightbackground=GREEN, activebackground=GREEN)
        self.root.after(1500, self._unflash)

    def _unflash(self):
        try:
            self.save_button.configure(text="💾  Save", bg=BLUE, highlightbackground=BLUE, activebackground=BLUE)
        except Exception:
            pass   # the review screen was closed meanwhile

    # ================================================================ leaving
    def back_to_main(self):
        """Save, then return to the first page where the batch and CSV are chosen."""
        if self.rows is None:
            return
        if not self.commit():
            return
        self.review_frame.destroy()
        self.review_frame = None
        self.rows = self.ocr_rows = self.index = None
        self.queue, self.queue_pos = [], 0
        self.refresh_batches()
        self.setup_frame.pack(fill="both", expand=True)

    def close(self):
        """Exit: save first (if saving fails, ask before leaving)."""
        from tkinter import messagebox

        if self.rows is not None and not self.commit():
            if not messagebox.askyesno("Not saved", "Your corrections could not be saved. Exit anyway?",
                                       parent=self.root):
                return
        self.root.destroy()


def main():
    import tkinter as tk

    root = tk.Tk()
    QcApp(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        path = write_crash_log(traceback.format_exc())
        try:
            from tkinter import messagebox

            messagebox.showerror("Prodocs Citation QC", f"The program could not start.\nDetails: {path}")
        except Exception:
            pass
        sys.exit(1)
