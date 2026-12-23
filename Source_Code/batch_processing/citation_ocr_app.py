"""Prodocs Citation OCR - the dashboard program team members run (double-click Citation_OCR.exe).

Choose the input folder (the batch of TIFF images) and the output folder, then press Start. The CSV is saved in a
folder named with today's date inside the output folder. Everything runs on this PC, offline. Images are never
changed or uploaded. Any crash is shown in the window and written to crash_log.txt next to the program.
"""
import os
import queue
import sys
import threading
import time
import traceback
from datetime import datetime
from pathlib import Path

sys.dont_write_bytecode = True
SRC = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(SRC / sub) for sub in ("core", "ocr_engine", "field_extraction", "validation", "batch_processing")]
import app_config as cfg  # noqa: E402
import run_batch  # noqa: E402
import time_report  # noqa: E402
import gloss_style  # noqa: E402

GREEN, BLUE, INK, MUTED, LINE, BG, WHITE = "#12c28b", "#1769e0", "#1f2328", "#5d6672", "#b9c2d3", "#e3e8f1", "#ffffff"
OK_BG, OK_FG, WARN_BG, WARN_FG, BAD_FG = "#e0f6ec", "#0a7a54", "#fff1d6", "#9a5f00", "#d0342c"
NAVY, NAV_SELECTED, NAV_TEXT, NAV_EXIT = "#14324f", "#1f4d78", "#cfe0f2", "#ff9b94"   # left bar
TICK_ON, TICK_OFF = "\u2611", "\u2610"      # ballot box with / without a tick
BATCH_LIST_ROWS = 5                # batches visible at once in the list under the input folder
BATCH_ROWS = 4                     # batch rows visible at once in the Batches panel (more scroll)
FONT = "Segoe UI"
MODE_PHASEWISE, MODE_ALL = "Phasewise OCR", "All Phases OCR"
PHASES = ("Phase 1", "Phase 2", "Phase 3")
AVAILABLE = ("Phase 1", "Phase 3")   # OCR built so far; Phase 2 and All phases come later
HELP_TEXT = (
    "1. The INPUT folder starts empty (Browse opens C:\\Citations_new\\Images). Choose either a batch folder of TIFF\n"
    "   images (its name is the batch number), or a folder that holds several batch folders: every batch folder\n"
    "   inside is listed below the folder box: click the batches you want to read (Ctrl or Shift for several, or\n"
    "   Select all / Clear); only the chosen batches are read, one after the other. The batch header image 00000000.tif is not read; it gets a blank row.\n"
    "   All data is written in capitals.\n"
    "2. The OUTPUT folder starts as C:\\Citations_new\\OCR Output. The CSV is saved inside a folder named with\n"
    "   today's date and then the phase (created if missing), e.g. C:\\Citations_new\\OCR Output\\2026-12-08\\Phase 1\\<BatchName>_Phase 1.csv.\n"
    "   An existing CSV is never overwritten.\n"
    "3. OCR type: Phasewise OCR (the default) reads only the fields of the phase chosen in the list. All Phases\n"
    "   OCR reads all three phases into one CSV. At the moment Phase 1 and Phase 3 are built.\n"
    "4. Press Start and keep the window open. Reading takes roughly 10-30 seconds per image.\n"
    "   Exit (in the left panel) closes the program.\n"
    "5. When it is finished, a time report (one line per batch) is saved next to the CSV files and can be\n"
    "   downloaded with the 'Download time report' button.\n\n"
    "'Need a look' counts images with a warning, for example the two citation numbers differ or none was read.\n"
    "Commercial is read from its Y / N check boxes (only Y checked: Y; N checked, both or none checked: N). Traffic and NonTraffic are left blank. Date of Violation is 999999 when not found.\n"
    "Everything stays on this PC. The CSV and the Logs folder contain personal information."
)


def resource(name):
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / "assets" / name


class QueueWriter:
    """Receives everything the program prints (a windowed program has no console) and hands it to the window."""

    def __init__(self, messages):
        self.messages = messages

    def write(self, text):
        if text and text.strip():
            self.messages.put(("log", text.rstrip()))
        return len(text or "")

    def flush(self):
        pass


def write_crash_log(text):
    try:
        path = cfg.APP_DIR / "crash_log.txt"
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(f"--- {datetime.now():%Y-%m-%d %H:%M:%S} ---\n{text}\n")
        return path
    except OSError:
        return None


def open_folder(path):
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    os.startfile(str(path))  # Windows only: opens the folder in File Explorer


def minutes_left(started, done, total):
    """Estimated minutes left from the speed so far, or None before the first image is finished."""
    if done <= 0 or done >= total:
        return 0 if done >= total else None
    return max(1, round((time.time() - started) / done * (total - done) / 60))


class App:
    def __init__(self, root, first_folder=""):
        import tkinter as tk
        from tkinter import ttk

        self.tk, self.ttk, self.root = tk, ttk, root
        self.messages = queue.Queue()
        self.running, self.exit_code, self.started = False, None, 0.0
        self.done = self.warned = self.total = 0
        self.offset = self.grand_total = 0        # images of the batches already finished / of all batches
        self.batch_no, self.batch_count, self.batch_name, self.batch_seen = 0, 1, "", False
        self.batch_sizes, self.report = {}, []
        root.title(f"Prodocs Citation OCR  -  {cfg.COMPANY_NAME}")
        root.geometry("1100x820")   # the size after "restore"; the window opens maximised (owner 2026-12-23)
        root.minsize(960, 760)
        try:
            root.state("zoomed")
        except Exception:
            pass
        root.configure(bg=BG)
        self.listed, self.listed_sizes, self.listed_folder, self.listed_stale = [], {}, None, False
        self.ticked = set()
        self.input_var = tk.StringVar(value=first_folder)   # empty until a batch is chosen: no counts shown before
        self.output_var = tk.StringVar(value=str(cfg.PRODUCTION_CSV_DIR))
        self._styles()
        self._sidebar()
        self._main()
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.after(150, self.poll)

    # ---- layout
    def _styles(self):
        style = self.ttk.Style()
        style.theme_use("clam")
        style.configure("Blue.Horizontal.TProgressbar", troughcolor="#e6ebf1", background=BLUE, bordercolor="#e6ebf1",
                        lightcolor="#6aa6ff", darkcolor="#0d4fb8", thickness=14)   # light top, dark bottom: a raised bar
        style.configure("Treeview", rowheight=26, font=(FONT, 10), background=WHITE, fieldbackground=WHITE,
                        borderwidth=0)
        style.configure("Treeview.Heading", font=(FONT, 10, "bold"), background=WHITE, foreground=MUTED,
                        relief="flat")
        style.map("Treeview", background=[("selected", "#e8f6f1")], foreground=[("selected", INK)])

    def _batch_list(self, card):
        """The batches found in the input folder, in the same card as the folder: click to choose the ones to read
        (Ctrl or Shift for several). Nothing is ticked when a folder is picked."""
        tk, ttk = self.tk, self.ttk
        tk.Label(card, text="Batches in this folder (tick the batches to read)", font=(FONT, 9, "bold"), bg=WHITE,
                 fg=MUTED).pack(anchor="w", padx=12)
        body = tk.Frame(card, bg=WHITE)
        body.pack(fill="x", padx=12, pady=(2, 4))
        self.batch_list = tk.Listbox(body, selectmode="browse", exportselection=False, height=BATCH_LIST_ROWS,
                                     font=(FONT, 10), relief="solid", bd=1, activestyle="none", bg=WHITE,
                                     selectbackground="#e8f0fb", selectforeground=INK)
        scroll = ttk.Scrollbar(body, orient="vertical", command=self.batch_list.yview)
        self.batch_list.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.batch_list.pack(side="left", fill="x", expand=True)
        self.batch_list.bind("<Button-1>", self.toggle_batch)        # a click ticks or unticks the batch under the pointer
        self.batch_list.bind("<space>", lambda _e: self.toggle_batch(None))
        buttons = tk.Frame(card, bg=WHITE)
        buttons.pack(fill="x", padx=12, pady=(0, 2))
        self.select_all_button = self._btn(buttons, "Select all", self.select_all_batches, pady=2)
        self.select_all_button.pack(side="left")
        self.clear_button = self._btn(buttons, "Clear", self.clear_batch_selection, pady=2)
        self.clear_button.pack(side="left", padx=(6, 0))
        self.selected_text = tk.StringVar()
        tk.Label(buttons, textvariable=self.selected_text, font=(FONT, 9), bg=WHITE, fg=MUTED).pack(side="left", padx=10)

    def _card(self, parent):
        """A white card with a thin edge and a darker lip along its bottom (a raised look)."""
        card = self.tk.Frame(parent, bg=WHITE, highlightbackground=LINE, highlightthickness=1)
        self.tk.Frame(card, bg="#c9d1df", height=3).pack(side="bottom", fill="x")
        return card

    def _btn(self, parent, text, command, pri=False, **kw):
        return gloss_style.gloss_button(self.tk, parent, text, command, pri=pri, **kw)

    def _sidebar(self):
        """Narrow dark bar: an icon with its name below it (New batch, Output, Logs, Help; Exit at the bottom)."""
        tk = self.tk
        side = tk.Frame(self.root, bg=NAVY, width=86)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        tk.Label(side, text="p", font=(FONT, 22, "bold"), bg=NAVY, fg=GREEN).pack(pady=(12, 10))

        def item(icon, name, command, selected=False, colour=NAV_TEXT, bottom=False):
            back = NAV_SELECTED if selected else NAVY
            box = tk.Frame(side, bg=back, cursor="hand2" if command else "arrow")
            box.pack(side="bottom" if bottom else "top", fill="x", padx=6, pady=(2, 12) if bottom else 2)
            icon_label = tk.Label(box, text=icon, font=("Segoe UI Symbol", 17), bg=back,
                                  fg=WHITE if selected else colour)
            icon_label.pack(pady=(7, 0))
            name_label = tk.Label(box, text=name, font=(FONT, 8, "bold" if selected else "normal"), bg=back,
                                  fg=WHITE if selected else colour, justify="center")
            name_label.pack(pady=(0, 7))
            if command:
                for widget in (box, icon_label, name_label):
                    widget.bind("<Button-1>", lambda _e: command())
            return box

        item("▶", "New batch", None, selected=True)
        item("🗀", "Output\nfolder", self.open_output)
        item("🕘", "Logs\nfolder", lambda: open_folder(cfg.LOG_DIR))
        item("?", "Help", self.show_help)
        item("✕", "Exit", self.close, colour=NAV_EXIT, bottom=True)

    def _main(self):
        tk, ttk = self.tk, self.ttk
        main = tk.Frame(self.root, bg=BG)
        main.pack(side="left", fill="both", expand=True, padx=22, pady=18)
        head = tk.Frame(main, bg=BG)
        head.pack(fill="x")
        tk.Label(head, text="New batch", font=(FONT, 17, "bold"), bg=BG, fg=INK).pack(side="left")
        try:   # company logo at the top right
            from PIL import Image, ImageTk

            logo = Image.open(resource("prodocs_logo.jpg"))
            logo = logo.resize((140, round(140 * logo.height / logo.width)), Image.LANCZOS)
            self.logo = ImageTk.PhotoImage(logo)  # kept so it is not garbage collected
            tk.Label(head, image=self.logo, bg=BG).pack(side="right")
        except Exception:
            tk.Label(head, text="prodocs", font=(FONT, 16, "bold"), bg=BG, fg=INK).pack(side="right")
        tk.Label(head, text=f"Citation OCR  ·  {cfg.COMPANY_NAME}  ·  runs offline on this PC", font=(FONT, 9),
                 bg=BG, fg=MUTED).pack(side="right", padx=14)

        mode = self._card(main)
        mode.pack(fill="x", pady=(14, 0))
        tk.Label(mode, text="OCR type", font=(FONT, 10, "bold"), bg=WHITE, fg=INK).pack(side="left", padx=(12, 14),
                                                                                       pady=8)
        self.mode_var = tk.StringVar(value=MODE_PHASEWISE)          # default: phase-wise OCR
        self.phase_var = tk.StringVar(value=PHASES[0])
        self.mode_buttons = []
        for value in (MODE_PHASEWISE, MODE_ALL):
            button = tk.Radiobutton(mode, text=value, variable=self.mode_var, value=value, bg=WHITE,
                                    activebackground=WHITE, font=(FONT, 10), command=self.mode_changed)
            button.pack(side="left", padx=(0, 6))
            self.mode_buttons.append(button)
        # the phase list sits right after "Phasewise OCR" and is hidden when "All Phases OCR" is chosen
        self.phase_box = ttk.Combobox(mode, textvariable=self.phase_var, values=PHASES, state="readonly", width=10,
                                      font=(FONT, 10))
        self.phase_box.pack(side="left", padx=(0, 18), after=self.mode_buttons[0])

        paths = tk.Frame(main, bg=BG)
        paths.pack(fill="x", pady=(12, 0))
        paths.columnconfigure((0, 1), weight=1, uniform="p")
        self.input_hint, self.output_hint = tk.StringVar(), tk.StringVar()
        for col, (title, var, command, hint) in enumerate((
                ("Input folder", self.input_var, self.pick_input, self.input_hint),
                ("Output folder", self.output_var, self.pick_output, self.output_hint))):
            card = self._card(paths)
            card.grid(row=0, column=col, sticky="nsew", padx=(0, 8) if col == 0 else (8, 0))
            tk.Label(card, text=title, font=(FONT, 10, "bold"), bg=WHITE, fg=INK).pack(anchor="w", padx=12, pady=(10, 0))
            line = tk.Frame(card, bg=WHITE)
            line.pack(fill="x", padx=12, pady=6)
            tk.Entry(line, textvariable=var, font=(FONT, 10), relief="solid", bd=1).pack(side="left", fill="x",
                                                                                          expand=True, ipady=4)
            self._btn(line, "Browse…", command, pady=3).pack(side="left", padx=(6, 0))
            if col == 0:
                self._batch_list(card)
            tk.Label(card, textvariable=hint, font=(FONT, 9), bg=WHITE, fg=MUTED, wraplength=400, justify="left",
                     anchor="w").pack(anchor="w", padx=12, pady=(0, 10))
        self.input_var.trace_add("write", lambda *_: self.refresh_hints())
        self.output_var.trace_add("write", lambda *_: self.refresh_hints())

        tiles = tk.Frame(main, bg=BG)
        tiles.pack(fill="x", pady=12)
        tiles.columnconfigure((0, 1, 2, 3, 4), weight=1, uniform="t")
        self.tile = {}
        for col, (key, caption, colour) in enumerate((("batches", "Total batches", INK),
                                                      ("total", "Total images", INK), ("done", "Finished", OK_FG),
                                                      ("warn", "Need a look (warnings)", WARN_FG),
                                                      ("left", "Time left (estimate)", INK))):
            card = gloss_style.FigureCard(tk, tiles, caption, {"warn": "#e8a21a", "done": GREEN}.get(key, BLUE),
                                          font=FONT, muted=MUTED, value_colour=colour)
            card.grid(row=0, column=col, sticky="nsew", padx=4)
            self.tile[key] = card.value

        self._overlay(main)
        self._batch_panel(main)
        actions = tk.Frame(main, bg=BG)
        actions.pack(fill="x", pady=(6, 4))
        self.start_button = self._btn(actions, "▶  Start", self.start, pri=True, font=(FONT, 11, "bold"), pady=6, min_width=120)
        self.start_button.pack(side="left")
        self.pause_button = self._btn(actions, "⏸  Stop", self.toggle_pause, font=(FONT, 10, "bold"), min_width=104)
        self.pause_button.configure(state="disabled")
        self.pause_button.pack(side="left", padx=(10, 0))
        self.report_button = self._btn(actions, "⬇  Download time report", self.download_report)
        self.report_button.configure(state="disabled")
        self.report_button.pack(side="left", padx=(10, 0))
        self.refresh_button = self._btn(actions, "↻  Refresh", self.refresh_all)
        self.refresh_button.pack(side="left", padx=(10, 0))
        self.handwriting_var = tk.BooleanVar(value=False)
        available = (cfg.APP_DIR / "Models" / "trocr-small-handwritten" / "config.json").is_file()
        self.handwriting_check = tk.Checkbutton(
            actions, text="Handwritten forms (slower)" if available else "Handwritten forms (model not installed)",
            variable=self.handwriting_var, bg=BG, font=(FONT, 10), activebackground=BG, anchor="w",
            state="normal" if available else "disabled")
        self.handwriting_check.pack(side="left", padx=(18, 0))
        self.status = tk.Label(actions, text="", bg=BG, fg=MUTED, font=(FONT, 10), anchor="w", justify="left", wraplength=480)
        self.status.pack(side="left", padx=(16, 0), fill="x", expand=True)

        table_card = self._card(main)
        table_card.pack(fill="both", expand=True, pady=(0, 6))
        self.table = ttk.Treeview(table_card, columns=("image", "status", "citation"), show="headings", height=12)
        for key, title, width in (("image", "Image", 220), ("status", "Status", 140), ("citation", "Citation number log / warnings", 300)):
            self.table.heading(key, text=title, anchor="w")
            self.table.column(key, width=width, anchor="w")
        self.table.tag_configure("ok", foreground=OK_FG)
        self.table.tag_configure("warn", foreground=WARN_FG, background="#fffaf0")
        self.table.tag_configure("bad", foreground=BAD_FG, background="#fff4f3")
        scroll = ttk.Scrollbar(table_card, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.table.pack(side="left", fill="both", expand=True)

        self.text = tk.Text(main, height=4, state="disabled", wrap="word", font=("Consolas", 9), bg="#0f1720",
                            fg="#c9d6e2", relief="flat")
        # (the black message box is not shown any more; say() still keeps the messages in it, unseen)
        self.say("Everything stays on this PC. Images are never changed. The CSV is saved in a folder named with "
                 "today's date.")
        self.refresh_hints()

    # batch-wise progress: one row per batch (name, images, progress bar, status, warnings, time)
    BATCH_COLUMNS = (("Batch", 26), ("Images", 8), ("Progress", 0), ("Status", 18), ("Warnings", 9), ("Time", 9))

    def _batch_panel(self, main):
        tk, ttk = self.tk, self.ttk
        card = self._card(main)
        card.pack(fill="x", pady=(0, 0))
        head = tk.Frame(card, bg=WHITE)
        head.pack(fill="x", padx=(10, 26), pady=(6, 2))
        self._batch_grid(head)
        for col, (title, _) in enumerate(self.BATCH_COLUMNS):
            tk.Label(head, text=title, font=(FONT, 9, "bold"), bg=WHITE, fg=MUTED, anchor="w").grid(
                row=0, column=col, sticky="we", padx=4)
        tk.Frame(card, bg=LINE, height=1).pack(fill="x")
        body = tk.Frame(card, bg=WHITE)
        body.pack(fill="x")
        self.batch_canvas = tk.Canvas(body, bg=WHITE, highlightthickness=0, height=BATCH_ROWS * 27 + 4)
        scroll = ttk.Scrollbar(body, orient="vertical", command=self.batch_canvas.yview)
        self.batch_canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.batch_canvas.pack(side="left", fill="x", expand=True)
        self.batch_inner = tk.Frame(self.batch_canvas, bg=WHITE)
        window = self.batch_canvas.create_window(0, 0, window=self.batch_inner, anchor="nw")
        self.batch_canvas.bind("<Configure>", lambda e: self.batch_canvas.itemconfigure(window, width=e.width))
        self.batch_inner.bind("<Configure>", lambda _e: self.batch_canvas.configure(
            scrollregion=self.batch_canvas.bbox("all")))
        self.batch_canvas.bind("<MouseWheel>", lambda e: self.batch_canvas.yview_scroll(-e.delta // 120, "units"))
        self.batch_rows = {}
        self.fill_batches([])

    def _batch_grid(self, frame):
        for col, (_, width) in enumerate(self.BATCH_COLUMNS):
            frame.columnconfigure(col, weight=1 if width == 0 else 0, minsize=width * 7)

    def fill_batches(self, batches):
        """One row per batch folder, all 'Waiting' (shown as soon as the input folder is chosen)."""
        tk, ttk = self.tk, self.ttk
        for child in self.batch_inner.winfo_children():
            child.destroy()
        self.batch_rows = {}
        if not batches:
            tk.Label(self.batch_inner, text="The batches you tick in the list appear here.",
                     font=(FONT, 9), bg=WHITE, fg=MUTED).pack(anchor="w", padx=14, pady=6)
            return
        for batch in batches:
            row = tk.Frame(self.batch_inner, bg=WHITE)
            row.pack(fill="x", padx=(10, 2))
            self._batch_grid(row)
            images = len(run_batch.list_tiffs(batch))
            cells = {}
            for col, key in enumerate(("name", "images", "bar", "status", "warn", "time")):
                if key == "bar":
                    cells[key] = ttk.Progressbar(row, style="Blue.Horizontal.TProgressbar", mode="determinate",
                                                 maximum=max(images, 1), value=0)
                    cells[key].grid(row=0, column=col, sticky="we", padx=4, pady=5)
                    continue
                text = {"name": batch.name, "images": str(images), "status": "Waiting", "warn": "–",
                        "time": "–"}[key]
                cells[key] = tk.Label(row, text=text, font=(FONT, 9), bg=WHITE, anchor="w",
                                      fg=MUTED if key == "status" else INK)
                cells[key].grid(row=0, column=col, sticky="we", padx=4)
            for widget in (row, *cells.values()):
                widget.bind("<MouseWheel>", lambda e: self.batch_canvas.yview_scroll(-e.delta // 120, "units"))
            self.batch_rows[batch.name] = {"cells": cells, "images": images, "warn": 0, "started": None}

    def set_batch(self, name, status=None, colour=None, done=None, warn=None, time_text=None):
        row = self.batch_rows.get(name)
        if not row:
            return
        cells = row["cells"]
        if status is not None:
            cells["status"].configure(text=status, fg=colour or INK)
        if done is not None:
            cells["bar"].configure(value=done)
        if warn is not None:
            cells["warn"].configure(text=str(warn), fg=WARN_FG if warn else INK)
        if time_text is not None:
            cells["time"].configure(text=time_text)

    def show_batch(self, name):
        """Scroll so that the batch being read is visible."""
        names = list(self.batch_rows)
        if name in names and len(names) > BATCH_ROWS:
            self.batch_canvas.yview_moveto(max(0, names.index(name) - 1) / len(names))

    def _overlay(self, main):
        """The progress panel shown in the middle of the window while a batch is being read."""
        tk, ttk = self.tk, self.ttk
        self.overlay = tk.Frame(self.root, bg=WHITE, highlightbackground=BLUE, highlightthickness=2)
        tk.Label(self.overlay, text="Reading the images…", font=(FONT, 15, "bold"), bg=WHITE, fg=INK).pack(
            padx=50, pady=(26, 4))
        self.overlay_batch = tk.Label(self.overlay, text="", font=(FONT, 11, "bold"), bg=WHITE, fg=INK)
        self.overlay_batch.pack()
        self.overlay_count = tk.Label(self.overlay, text="", font=(FONT, 11), bg=WHITE, fg=MUTED)
        self.overlay_count.pack()
        self.bar = ttk.Progressbar(self.overlay, style="Blue.Horizontal.TProgressbar", mode="determinate",
                                   length=460)
        self.bar.pack(padx=50, pady=14)
        self.overlay_percent = tk.Label(self.overlay, text="0 %", font=(FONT, 20, "bold"), bg=WHITE, fg=BLUE)
        self.overlay_percent.pack()
        self.overlay_left = tk.Label(self.overlay, text="", font=(FONT, 10), bg=WHITE, fg=MUTED)
        self.overlay_left.pack(pady=(2, 8))
        tk.Label(self.overlay, text="Please keep this window open.", font=(FONT, 9), bg=WHITE, fg=MUTED).pack(
            pady=(0, 22))

    def show_overlay(self, total):
        self.bar.configure(maximum=total, value=0)
        self.overlay_count.configure(text="Loading the OCR models (the first image takes longer)…")
        self.overlay_percent.configure(text="0 %")
        self.overlay_left.configure(text="")
        self.overlay_batch.configure(text="")
        self.overlay.place(relx=0.5, rely=0.5, anchor="center")
        self.overlay.lift()

    def hide_overlay(self):
        self.overlay.place_forget()

    # ---- helpers
    def refresh_all(self):
        """Clears what is left on the screen from the previous OCR work (counts, image list, messages, time report)
        and looks at the folders again. Nothing on disk is touched."""
        if self.running:
            return
        for row in self.table.get_children():
            self.table.delete(row)
        for key in ("batches", "total", "done", "warn", "left"):
            self.tile[key].configure(text="–")
        self.report, self.report_saved = [], None
        self.report_button.configure(state="disabled")
        self.start_button.configure(state="normal")
        self.hide_overlay()
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.configure(state="disabled")
        self.status.configure(text="", fg=MUTED)
        self.say("Everything stays on this PC. Images are never changed. The CSV is saved in a folder named with "
                 "today's date.")
        self.listed_stale = True   # look at the input folder again (new batches may have arrived)
        self.refresh_hints()

    def say(self, text):
        self.text.configure(state="normal")
        self.text.insert("end", text + "\n")
        self.text.see("end")
        self.text.configure(state="disabled")

    def find_batches(self):
        text = self.input_var.get().strip()
        try:
            return run_batch.find_batches_deep(Path(text)) if text and Path(text).is_dir() else []
        except OSError:
            return []

    def fill_batch_list(self):
        """Shows the batches of the input folder in the list (none ticked). Done only when the folder changes, so that a
        choice made in the list is kept when other things on the screen are refreshed."""
        folder = self.input_var.get().strip()
        if folder == self.listed_folder and not self.listed_stale:
            return
        same_folder = folder == self.listed_folder
        kept = {self.listed[i].name for i in self.ticked if i < len(self.listed)} if same_folder else set()   # Refresh keeps the ticks
        self.listed_folder, self.listed_stale = folder, False
        self.listed = self.find_batches()
        self.listed_sizes = {b.name: len(run_batch.list_tiffs(b)) for b in self.listed}
        self.batch_list.configure(state="normal")
        self.batch_list.delete(0, "end")
        self.ticked = {i for i, b in enumerate(self.listed) if b.name in kept}   # nothing is ticked when a new folder is picked: the user chooses
        for number, batch in enumerate(self.listed):
            shown = batch.name
            try:   # a batch inside another folder is shown with that folder: "test_Phase 3 \\ 20261221_2720SC"
                parts = batch.relative_to(Path(folder)).parts
                shown = " \\ ".join(parts) if len(parts) > 1 else batch.name
            except ValueError:
                pass
            self.batch_list.insert("end", f"{TICK_ON if number in self.ticked else TICK_OFF}  {shown}   ({self.listed_sizes[batch.name]} image{'s' if self.listed_sizes[batch.name] != 1 else ''})")

    def selected_batches(self):
        """The batch folders ticked in the list (in list order)."""
        return [self.listed[i] for i in sorted(self.ticked) if i < len(self.listed)]

    def _show_ticks(self):
        for i in range(self.batch_list.size()):
            text = self.batch_list.get(i)[1:]                      # the line without its tick symbol
            self.batch_list.delete(i)
            self.batch_list.insert(i, (TICK_ON if i in self.ticked else TICK_OFF) + text)

    def toggle_batch(self, event):
        if self.running or not self.listed:
            return "break"
        index = self.batch_list.nearest(event.y) if event is not None else (self.batch_list.curselection() or (None,))[0]
        if index is None or index >= len(self.listed):
            return "break"
        self.ticked.symmetric_difference_update({index})
        self._show_ticks()
        self.batch_list.selection_clear(0, "end")
        self.selection_changed()
        return "break"

    def select_all_batches(self):
        if not self.running:
            self.ticked = set(range(len(self.listed)))
            self._show_ticks()
            self.selection_changed()

    def clear_batch_selection(self):
        if not self.running:
            self.ticked = set()
            self._show_ticks()
            self.selection_changed()

    def selection_changed(self):
        if self.running:   # a run is in progress: the choice is locked
            return
        self.refresh_hints()

    def refresh_hints(self):
        text = self.input_var.get().strip()
        self.fill_batch_list()
        found = len(self.listed)
        batches = self.selected_batches()
        count = sum(self.listed_sizes.get(b.name, 0) for b in batches)
        self.selected_text.set(f"{len(batches)} of {found} ticked" if found else "")
        if not found:
            self.input_hint.set("Choose the folder that holds the TIFF images, or a folder of batch folders")
        elif not batches:
            self.input_hint.set(f"{found} batch folder(s) found: tick at least one in the list")
        elif found == 1:
            self.input_hint.set(f"{count} TIFF images found")
        else:
            self.input_hint.set(f"{len(batches)} of {found} batch folders ticked ({count} TIFF images). They are read one by one.")
        if not self.running:   # counts appear only once a batch folder is chosen
            self.fill_batches(batches)
            self.tile["batches"].configure(text=str(len(batches)) if batches else "–")
            self.tile["total"].configure(text=str(count) if batches else "–")
        name = batches[0].name if len(batches) == 1 else "<BatchName>"
        self.output_hint.set(f"Saved as: {self.output_var.get().strip()}\\{datetime.now().strftime(cfg.DATE_FOLDER_FORMAT)}"
                             f"\\{cfg.PHASE_FOLDER}\\{name}{cfg.CSV_PHASE_SUFFIX}.csv")

    def pick_input(self):
        from tkinter import filedialog

        start = self.input_var.get().strip() or str(cfg.IMAGES_DIR)
        folder = filedialog.askdirectory(parent=self.root, title="Choose the input folder (TIFF images)",
                                         initialdir=start if Path(start).is_dir() else None)
        if folder:
            self.input_var.set(os.path.normpath(folder))

    def pick_output(self):
        from tkinter import filedialog

        folder = filedialog.askdirectory(parent=self.root, title="Choose the output folder for the CSV")
        if folder:
            self.output_var.set(os.path.normpath(folder))

    def open_output(self):
        root = Path(self.output_var.get().strip() or cfg.PRODUCTION_CSV_DIR)
        today = run_batch.phase_folder(root, phase=self.chosen_ocr() if self.chosen_ocr() in AVAILABLE else "Phase 1")
        open_folder(today if today.is_dir() else root)

    def show_help(self):
        from tkinter import messagebox

        messagebox.showinfo("Help - Prodocs Citation OCR", HELP_TEXT, parent=self.root)

    def mode_changed(self):
        """The phase list is shown (right after "Phasewise OCR") only for phase-wise OCR; hidden for all phases."""
        if self.mode_var.get() == MODE_PHASEWISE:
            self.phase_box.pack(side="left", padx=(0, 18), after=self.mode_buttons[0])
            self.phase_box.configure(state="disabled" if self.running else "readonly")
        else:
            self.phase_box.pack_forget()

    def phase_box_shown(self):
        return bool(self.phase_box.winfo_manager())

    def chosen_ocr(self):
        """What Start runs: "Phase 1", "Phase 2", "Phase 3" or "All phases"."""
        return self.phase_var.get() if self.mode_var.get() == MODE_PHASEWISE else "All phases"

    def lock_choice(self, locked):
        for button in self.mode_buttons:
            button.configure(state="disabled" if locked else "normal")
        self.phase_box.configure(state="disabled" if locked else "readonly")
        self.batch_list.configure(state="disabled" if locked else "normal")   # the choice of batches is locked during a run
        for button in (self.select_all_button, self.clear_button):
            button.configure(state="disabled" if locked else "normal")

    def close(self):
        from tkinter import messagebox

        if self.running and not messagebox.askyesno(
                "Stop?", "A batch is still being read. If you close now, no CSV is written for it. Close anyway?",
                parent=self.root):
            return
        run_batch.run_gate.set()
        self.root.destroy()

    # ---- progress
    def poll(self):
        while True:
            try:
                kind, value = self.messages.get_nowait()
            except queue.Empty:
                break
            if kind == "log":
                self.say(value)
                if value.startswith(("STOPPED", "UNEXPECTED")):
                    self.status.configure(text=value, fg=BAD_FG)
            elif kind == "progress":
                self.on_progress(*value)
            elif kind == "batch":
                self.on_batch(*value)
            elif kind == "report":
                self.on_report(*value)
            elif kind == "done":
                self.on_done(value)
        self.root.after(150, self.poll)

    def on_progress(self, done, total, name, status, citation, warnings):
        look = status != "ok" or bool(warnings)
        row = self.batch_rows.get(self.batch_name)
        if row:
            row["warn"] += look
            self.set_batch(self.batch_name, f"Reading {done} of {total}", BLUE, done=done, warn=row["warn"],
                           time_text=minutes_text(time.time() - (row["started"] or time.time())))
        tag, label = ("bad", "Failed") if status != "ok" else ("warn", "Done – check") if warnings else ("ok", "Done")
        shown = f"{self.batch_name} / {name}" if self.batch_count > 1 else name
        self.table.insert("", "end", values=(shown, label, citation or "–"), tags=(tag,))
        self.table.yview_moveto(1)
        self.batch_seen = True
        self.batch_total = total
        overall, grand = self.offset + done, self.grand_total or total
        self.done, self.total, self.warned = overall, grand, self.warned + look
        self.bar.configure(maximum=grand, value=overall)
        left = minutes_left(self.started, overall, grand)
        self.overlay_count.configure(text=f"Image {done} of {total}  ({name})"
                                     + (f"   ·   all batches: {overall} of {grand}" if self.batch_count > 1 else ""))
        self.overlay_percent.configure(text=f"{round(overall / grand * 100)} %")
        self.overlay_left.configure(text="" if left is None else f"about {left} min left")
        self.tile["done"].configure(text=str(overall))
        self.tile["warn"].configure(text=str(self.warned))
        self.tile["left"].configure(text="–" if left is None else f"{left} min")
        self.status.configure(text=f"Image {done} of {total} finished ({name})", fg=MUTED)

    def on_batch(self, kind, number, count, name):
        if kind == "start":
            self.batch_no, self.batch_count, self.batch_name, self.batch_seen = number, count, name, False
            self.batch_total = self.batch_sizes.get(name, 0)
            self.overlay_batch.configure(text=f"Batch {number} of {count}:  {name}")
            if name in self.batch_rows:
                self.batch_rows[name]["started"] = time.time()
            self.set_batch(name, "Loading…" if number == 1 else "Starting…", BLUE, warn=0)
            self.show_batch(name)
        elif self.batch_seen:
            self.offset += self.batch_total
            row = self.batch_rows.get(name, {})
            self.set_batch(name, "Done – check" if row.get("warn") else "Done", WARN_FG if row.get("warn") else OK_FG,
                           done=row.get("images", 0),
                           time_text=minutes_text(time.time() - (row.get("started") or time.time())))
        else:
            self.set_batch(name, "Skipped (CSV exists)", MUTED)   # nothing was read (for example its CSV already exists): do not count its images
            self.grand_total = max(0, self.grand_total - self.batch_sizes.get(name, 0))

    def on_report(self, rows, saved):
        self.report = rows
        self.report_saved = saved
        self.report_button.configure(state="normal" if rows else "disabled")
        for r in time_report.report_rows(rows):
            status = str(r["Status"])
            if status == "Done with problems" or status == "Not read":
                self.set_batch(r["Batch"], status, BAD_FG)
            self.say(f"{r['Batch']}: {r['Images']} images, {r['Minutes']} min  ({r['Status']})")
        for label, value in time_report.summary_lines(rows):
            self.say(f"{label}: {value}")
        if saved:
            self.say(f"Time report saved: {saved}")

    def download_report(self):
        """Copy the time report to a place the user chooses."""
        import shutil
        from tkinter import filedialog, messagebox

        if not self.report:
            return
        target = filedialog.asksaveasfilename(parent=self.root, title="Save the time report", defaultextension=".csv",
                                              initialfile="OCR_Time_Report.csv", filetypes=[("CSV file", "*.csv")])
        if not target:
            return
        try:
            saved = getattr(self, "report_saved", None)
            if saved and Path(saved).is_file():
                shutil.copyfile(saved, target)
            else:
                temp = time_report.write_report(Path(target).with_name(Path(target).stem + "_tmp.csv"), self.report)
                os.replace(temp, target)
        except OSError as error:
            messagebox.showerror("Time report", f"The report could not be saved. {error}", parent=self.root)
            return
        messagebox.showinfo("Time report", f"Saved:\n{target}", parent=self.root)

    def on_done(self, code):
        from tkinter import messagebox

        self.running = False
        self.exit_code = code
        run_batch.run_gate.set()
        self.pause_button.configure(state="disabled", text="⏸  Stop")
        self.start_button.configure(state="normal")
        self.lock_choice(False)
        self.hide_overlay()
        self.tile["left"].configure(text="0 min" if code == 0 else "–")
        if code == 0:
            self.status.configure(text="Finished. The CSV is saved in the dated folder shown in the output folder.",
                                  fg=OK_FG)
            messagebox.showinfo("Finished", f"{self.done} images processed in {self.batch_count} batch(es).\n"
                                            "The CSV files are saved in the output folder, inside a folder named "
                                            "with today's date.\nThe time report is ready: use 'Download time report'.",
                                parent=self.root)
        elif "STOPPED" not in self.status.cget("text") and "UNEXPECTED" not in self.status.cget("text"):
            self.status.configure(text="Finished with problems. Open the Logs folder (left bar) for details.", fg=BAD_FG)

    # ---- running
    def toggle_pause(self):
        """Stop = wait after the image being read; Resume = carry on with the next image (nothing is lost)."""
        if not self.running:
            return
        if run_batch.run_gate.is_set():
            run_batch.run_gate.clear()
            self.pause_button.configure(text="▶  Resume")
            self.status.configure(text="Stopped. The image being read is finished first. Press Resume to continue.", fg=BAD_FG)
            self.say("Stopped by the user. Press Resume to continue.")
        else:
            run_batch.run_gate.set()
            self.pause_button.configure(text="⏸  Stop")
            self.status.configure(text="Reading…", fg=MUTED)
            self.say("Resumed.")

    def start(self):
        from tkinter import messagebox

        if self.running:
            return
        chosen = self.chosen_ocr()
        if chosen not in AVAILABLE:
            messagebox.showinfo("Not available yet", f"{chosen} OCR is not built yet. At the moment Phase 1 and Phase 3 OCR "
                                                     "are available: choose Phasewise OCR and one of them.", parent=self.root)
            return
        out_dir = self.output_var.get().strip()
        if not self.input_var.get().strip() or not Path(self.input_var.get().strip()).is_dir():
            messagebox.showwarning("Input folder", "Please choose an input folder that exists.", parent=self.root)
            return
        if not out_dir:
            messagebox.showwarning("Output folder", "Please choose an output folder.", parent=self.root)
            return
        self.fill_batch_list()
        if not self.listed:
            messagebox.showwarning("Input folder", "No TIFF images were found in that folder or in the folders "
                                                   "inside it.", parent=self.root)
            return
        batches = self.selected_batches()
        if not batches:
            messagebox.showwarning("Batches", "Please tick at least one batch in the list under the input folder.",
                                   parent=self.root)
            return
        self.batch_sizes = {b.name: len(run_batch.list_tiffs(b)) for b in batches}
        total = sum(self.batch_sizes.values())
        self.running, self.started, self.done, self.warned, self.total = True, time.time(), 0, 0, total
        self.offset, self.grand_total, self.batch_count, self.batch_name = 0, total, len(batches), ""
        self.report, self.report_saved = [], None
        self.use_handwriting = bool(self.handwriting_var.get())
        self.start_button.configure(state="disabled")
        run_batch.run_gate.set()
        self.pause_button.configure(state="normal", text="⏸  Stop")
        self.lock_choice(True)
        self.report_button.configure(state="disabled")
        for row in self.table.get_children():
            self.table.delete(row)
        self.fill_batches(batches)
        for key, text in (("batches", str(len(batches))), ("total", str(total)), ("done", "0"), ("warn", "0"),
                          ("left", "–")):
            self.tile[key].configure(text=text)
        self.status.configure(text="Loading the OCR models (the first image takes longer)…", fg=MUTED)
        self.say(f"{len(batches)} batch(es), {total} images. Batches are read one by one.")
        threading.Thread(target=self.work, args=(batches, Path(out_dir), chosen), daemon=True).start()

    def work(self, batches, out_dir, phase="Phase 1"):
        sys.stdout = sys.stderr = QueueWriter(self.messages)
        code = 2
        try:
            code, summaries = run_batch.execute_all(
                batches, out_dir, progress=lambda *info: self.messages.put(("progress", info)),
                batch_event=lambda *info: self.messages.put(("batch", info)),
                handwriting=self.use_handwriting, phase=phase)
            saved = None
            if summaries:
                stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                try:
                    saved = time_report.write_report(
                        run_batch.phase_folder(out_dir, phase=phase) / f"OCR_Time_Report_{stamp}.csv", summaries)
                except OSError:
                    saved = None
                self.messages.put(("report", (summaries, saved)))
        except BaseException:  # shown in the window and saved, never silently lost
            path = write_crash_log(traceback.format_exc())
            self.messages.put(("log", "UNEXPECTED ERROR. " + (f"Details saved in {path}" if path else "")))
            self.messages.put(("log", traceback.format_exc().strip().splitlines()[-1]))
        self.messages.put(("done", code))


def minutes_text(seconds):
    """Elapsed time for the batch rows: '45 s' under a minute, else '3.4 min'."""
    return f"{int(seconds)} s" if seconds < 60 else f"{seconds / 60:.1f} min"


def main():
    import tkinter as tk

    first = sys.argv[1] if len(sys.argv) > 1 else ""
    root = tk.Tk()
    App(root, first)
    root.mainloop()
    return 0


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()   # a parallel worker started from the exe must not open another window
    try:
        sys.exit(main())
    except Exception:
        path = write_crash_log(traceback.format_exc())
        try:
            from tkinter import messagebox

            messagebox.showerror("Prodocs Citation OCR", f"The program could not start.\nDetails: {path}")
        except Exception:
            pass
        sys.exit(1)
