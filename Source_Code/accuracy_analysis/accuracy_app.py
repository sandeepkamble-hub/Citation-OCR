"""Prodocs Citation Accuracy Analysis - compares the OCR CSV with the QC Over CSV of a batch.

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
from qc_app import Viewer  # noqa: E402

INK, MUTED, LINE, BG, WHITE, PANEL = "#1f2328", "#6b7480", "#dcdfe4", "#efede6", "#ffffff", "#f5f3ec"
DARK_BLUE, GREEN, ORANGE, RED = "#0b2e6f", "#16a34a", "#c2410c", "#d0342c"
FONT = "Segoe UI"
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


class AccuracyApp:
    def __init__(self, root):
        import tkinter as tk
        from tkinter import ttk

        self.tk, self.ttk, self.root = tk, ttk, root
        root.title(f"Prodocs Citation Accuracy Analysis  -  {cfg.COMPANY_NAME}")
        width, height = min(1400, root.winfo_screenwidth() - 20), min(860, root.winfo_screenheight() - 80)
        root.geometry(f"{width}x{height}+0+0")
        root.minsize(min(1000, width), min(640, height))
        try:
            root.state("zoomed")
        except Exception:
            pass
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.images_var = tk.StringVar(value=str(cfg.IMAGES_DIR))
        self.only_changed = tk.BooleanVar(value=False)
        self.only_checked = tk.BooleanVar(value=False)
        self.phase_var = tk.StringVar(value=phases.PHASE1.name)    # the phase to analyse (owner 2026-12-17)
        self.mode_var = tk.StringVar(value="qc")      # "final" = compare with the Final output, "qc" = with the QC'd data
        self.mode = "qc"
        self.ticked, self.all_var = set(), tk.BooleanVar(value=False)   # batches with a tick in the list
        self.entries, self.pairs, self.stats_by_batch, self.total_stats, self.image_folders = {}, [], {}, [], {}
        self.shown, self.review_frame, self.index_cache = [], None, {}
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Treeview", rowheight=24, font=(FONT, 10), background=WHITE, fieldbackground=WHITE,
                        borderwidth=0)
        style.configure("Treeview.Heading", font=(FONT, 10, "bold"))
        style.map("Treeview", background=[("selected", DARK_BLUE)], foreground=[("selected", WHITE)])
        self.setup_frame = self._setup_screen()

    # ================================================================ main page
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

    def _btn(self, parent, text, command, **kw):
        options = dict(bg=WHITE, fg=INK, relief="flat", bd=0, highlightthickness=1, highlightbackground="#9aa3af",
                       activebackground="#e8eaee", padx=12, pady=5, font=(FONT, 10), cursor="hand2")
        options.update(kw)
        return self.tk.Button(parent, text=text, command=command, **options)

    def _setup_screen(self):
        tk, ttk = self.tk, self.ttk
        frame = tk.Frame(self.root, bg=BG)
        frame.pack(fill="both", expand=True)
        card = tk.Frame(frame, bg=WHITE, highlightbackground=LINE, highlightthickness=1)
        card.place(relx=0.5, rely=0.5, anchor="center")
        self._logo(card, 230).pack(padx=40, pady=(22, 4))
        tk.Label(card, text="Accuracy Analysis", font=(FONT, 18, "bold"), bg=WHITE, fg=INK).pack()
        tk.Label(card, text="Compares the OCR output with the Final output or with the QC'd data of the same batch.",
                 font=(FONT, 10), bg=WHITE, fg=MUTED).pack(pady=(2, 6))
        body = tk.Frame(card, bg=WHITE)
        body.pack(padx=40, fill="x")
        tk.Label(body, text="Images folder (the batch folders with the TIFF images)", font=(FONT, 10, "bold"),
                 bg=WHITE, fg=INK).pack(anchor="w", pady=(6, 0))
        line = tk.Frame(body, bg=WHITE)
        line.pack(fill="x", pady=3)
        tk.Entry(line, textvariable=self.images_var, width=60, font=(FONT, 10), relief="solid", bd=1).pack(
            side="left", fill="x", expand=True, ipady=4)
        tk.Button(line, text="Browse…", command=self.pick_images, bg=WHITE, relief="solid", bd=1, padx=10,
                  font=(FONT, 10)).pack(side="left", padx=(6, 0))
        tk.Button(line, text="Refresh", command=self.refresh_batches, bg=WHITE, relief="solid", bd=1, padx=10,
                  font=(FONT, 10)).pack(side="left", padx=(6, 0))
        self.where_label = tk.Label(body, text="", font=(FONT, 9), bg=WHITE, fg=MUTED, justify="left", anchor="w",
                                    wraplength=720)
        self.where_label.pack(anchor="w", pady=(2, 6))
        phase_row = tk.Frame(body, bg=WHITE)
        phase_row.pack(fill="x", pady=(0, 6))
        tk.Label(phase_row, text="Phase to analyse", font=(FONT, 10, "bold"), bg=WHITE, fg=INK).pack(side="left")
        phase_box = ttk.Combobox(phase_row, textvariable=self.phase_var, values=list(phases.BY_NAME), state="readonly",
                                 width=10, font=(FONT, 10))
        phase_box.pack(side="left", padx=(8, 0))
        phase_box.bind("<<ComboboxSelected>>", lambda _e: self.refresh_batches())
        tk.Label(body, text="Compare the OCR output with", font=(FONT, 10, "bold"), bg=WHITE, fg=INK).pack(anchor="w")
        self.mode_buttons = {}
        for value, text in (("final", "1.  Accuracy comparing to Final output"),
                            ("qc", "2.  Accuracy comparing to OCR QC'd data")):
            self.mode_buttons[value] = tk.Radiobutton(body, text=text, variable=self.mode_var, value=value,
                                                      command=self.refresh_batches, bg=WHITE, font=(FONT, 10), anchor="w",
                                                      activebackground=WHITE)
            self.mode_buttons[value].pack(anchor="w")
        tk.Label(body, text="Batches  (tick one or more: they are analysed together as one)", font=(FONT, 10, "bold"),
                 bg=WHITE, fg=INK).pack(anchor="w")
        box = tk.Frame(body, bg=WHITE, highlightbackground=LINE, highlightthickness=1)
        box.pack(fill="x", pady=4)
        self.batch_table = ttk.Treeview(box, columns=("tick", "batch", "ocr", "qc", "state"),
                                        show="headings", height=9, selectmode="browse")
        for key, title, width in (("tick", "Select", 60), ("batch", "Batch", 220), ("ocr", "OCR date", 100), ("qc", "QC Over date", 110),
                                  ("state", "Status", 260)):
            self.batch_table.heading(key, text=title, anchor="w")
            self.batch_table.column(key, width=width, anchor="w")
        self.batch_table.tag_configure("missing", foreground="#9aa3af")
        scroll = ttk.Scrollbar(box, orient="vertical", command=self.batch_table.yview)
        self.batch_table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.batch_table.pack(side="left", fill="x", expand=True)
        self.batch_table.bind("<Button-1>", self.tick_clicked)
        self.batch_table.bind("<space>", self.tick_key)
        tk.Checkbutton(body, text="Select all batches in the list", variable=self.all_var, command=self.all_toggled,
                       bg=WHITE, font=(FONT, 10, "bold"), anchor="w", activebackground=WHITE).pack(anchor="w")
        self.checked_box = tk.Checkbutton(body, text="Count only the images the QC person marked as checked", variable=self.only_checked,
                       bg=WHITE, font=(FONT, 10), anchor="w", activebackground=WHITE)
        self.checked_box.pack(anchor="w", pady=(4, 0))
        self.setup_message = tk.Label(card, text="", font=(FONT, 10), bg=WHITE, fg=ORANGE, wraplength=700,
                                      justify="left")
        self.setup_message.pack(padx=40, pady=(6, 0), anchor="w")
        buttons = tk.Frame(card, bg=WHITE)
        buttons.pack(pady=(8, 18))
        tk.Button(buttons, text="Show accuracy  ▶", command=self.analyse, bg=DARK_BLUE, fg=WHITE, relief="flat",
                  font=(FONT, 11, "bold"), padx=26, pady=8, cursor="hand2").pack(side="left")
        tk.Button(buttons, text="Exit", command=self.close, bg=WHITE, relief="solid", bd=1, font=(FONT, 11), padx=22,
                  pady=7, cursor="hand2").pack(side="left", padx=(12, 0))
        tk.Label(card, text=f"{cfg.COMPANY_NAME}  ·  Everything stays on this PC", font=(FONT, 8), bg=WHITE,
                 fg=MUTED).pack(pady=(0, 12))
        self.refresh_batches()
        return frame

    def pick_images(self):
        from tkinter import filedialog

        folder = filedialog.askdirectory(parent=self.root, title="Images folder", initialdir=self.images_var.get())
        if folder:
            self.images_var.set(folder)
            self.refresh_batches()

    def refresh_batches(self):
        phase = phases.get(self.phase_var.get())
        self.mode_buttons["final"].configure(state="normal")    # the Final output record holds the fields of every phase
        final = self.mode_var.get() == "final"
        self.entries = {e["batch"]: e for e in ac.available_pairs(cfg.PRODUCTION_CSV_DIR, cfg.QC_OVER_DIR,
                                                                  Path(self.images_var.get().strip()),
                                                                  cfg.FINAL_OUTPUT_DIR, phase)}
        self.batch_table.heading("qc", text="Final output file" if final else "QC Over date", anchor="w")
        self.where_label.configure(text=(
            f"{phase.name} OCR CSVs:  {cfg.PRODUCTION_CSV_DIR}\\<date>\\{phase.folder}        Final output:  {cfg.FINAL_OUTPUT_DIR}\\<batch>.txt "
            "(for 20261207_2506SC the file is 2506SC.txt)" if final else
            f"{phase.name} OCR CSVs:  {cfg.PRODUCTION_CSV_DIR}\\<date>\\{phase.folder}        QC Over CSVs:  {cfg.QC_OVER_DIR}\\<date>"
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
        self.setup_message.configure(text="" if self.entries else
                                     "No OCR or QC Over CSV was found yet in the Citations_new folders.")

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
        self.index_cache = {}
        self.setup_frame.pack_forget()
        self._review_screen()

    def back_to_main(self):
        if self.review_frame is not None:
            self.review_frame.destroy()
            self.review_frame = None
        self.setup_message.configure(text="")
        self.refresh_batches()
        self.setup_frame.pack(fill="both", expand=True)

    # ================================================================ analysis page
    def _review_screen(self):
        tk, ttk = self.tk, self.ttk
        frame = tk.Frame(self.root, bg=BG)
        frame.pack(fill="both", expand=True)
        self.review_frame = frame
        bar = tk.Frame(frame, bg=PANEL, highlightbackground=LINE, highlightthickness=1)
        bar.pack(fill="x")
        # the buttons are placed first, so that a long title (many batches) is cut short and never pushes them off the window
        self._btn(bar, "Exit", self.close, pady=3, fg=RED).pack(side="right", padx=(4, 8))
        self._btn(bar, "◀  Back to main page", self.back_to_main, pady=3).pack(side="right", padx=4)
        self._btn(bar, "⬇  Save accuracy report", self.save_report, pady=3, fg=DARK_BLUE).pack(side="right", padx=4)
        self._btn(bar, "⬇  Save changed images only", self.save_changes_report, pady=3, fg=DARK_BLUE).pack(side="right", padx=4)
        self._btn(bar, "How is it worked out?", self.show_help, relief="flat", bg=PANEL, pady=3).pack(side="right")
        self._logo(bar, 110, PANEL).pack(side="left", padx=10, pady=4)
        names = list(self.stats_by_batch)
        title = "BATCH: " + (names[0] if len(names) == 1 else f"{len(names)} batches ({', '.join(names[:4])}"
                                                              + (", …)" if len(names) > 4 else ")"))
        title += f"   |   {self.phase_name}   |   OCR output compared with " + ("the FINAL OUTPUT" if self.mode == "final" else "the QC'D DATA")
        tk.Label(bar, text=title.upper(), font=(FONT, 10, "bold"), bg=PANEL, fg=INK, anchor="w").pack(side="left", padx=8)

        panes = tk.PanedWindow(frame, orient="horizontal", sashwidth=6, bg=BG, bd=0)
        panes.pack(fill="both", expand=True)
        left = ttk.Notebook(panes)
        panes.add(left, minsize=480, width=700)
        accuracy_tab, images_tab = tk.Frame(left, bg=WHITE), tk.Frame(left, bg=WHITE)
        left.add(accuracy_tab, text="  Accuracy  ")
        left.add(images_tab, text="  Discrepancy Details  ")
        self.notebook = left
        self._accuracy_tab(accuracy_tab)
        self._images_tab(images_tab)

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
        self.viewer.message("Open the Discrepancy Details tab and choose an image to see it here.")
        self.fill_images()

    def _accuracy_tab(self, tab):
        tk, ttk = self.tk, self.ttk
        head = ac.summary(self.total_stats, self.pairs)
        tiles = tk.Frame(tab, bg=WHITE)
        tiles.pack(fill="x", padx=10, pady=(10, 4))
        tiles.columnconfigure((0, 1, 2, 3), weight=1, uniform="t")
        for col, (value, caption) in enumerate((
                (f"{head['images']}", "Images compared"),
                (f"{head['changed_images']}", "Images with a change"),
                (f"{head['average_field_accuracy']}%", "Average field accuracy"),
                (f"{head['average_char_accuracy']}%", "Average character accuracy"))):
            card = tk.Frame(tiles, bg=PANEL, highlightbackground=LINE, highlightthickness=1)
            card.grid(row=0, column=col, sticky="nsew", padx=3)
            tk.Label(card, text=value, font=(FONT, 16, "bold"), bg=PANEL, fg=INK).pack(anchor="w", padx=8, pady=(6, 0))
            tk.Label(card, text=caption, font=(FONT, 8), bg=PANEL, fg=MUTED).pack(anchor="w", padx=8, pady=(0, 6))
        text = ""
        if len(self.stats_by_batch) > 1:
            text = "All chosen batches added together.  "
        if self.notes:
            text += "  ".join(self.notes)
        if text:
            tk.Label(tab, text=text, font=(FONT, 9), bg=WHITE, fg=ORANGE, wraplength=640, justify="left").pack(
                anchor="w", padx=12)
        self.view_var = tk.StringVar(value="together")
        if len(self.stats_by_batch) > 1:
            choice = tk.Frame(tab, bg=WHITE)
            choice.pack(fill="x", padx=12)
            tk.Label(choice, text="Show:", font=(FONT, 10, "bold"), bg=WHITE, fg=INK).pack(side="left")
            for value, label in (("together", "All batches together"), ("batchwise", "Batch-wise (one column per batch)")):
                tk.Radiobutton(choice, text=label, variable=self.view_var, value=value, bg=WHITE, font=(FONT, 10),
                               activebackground=WHITE, command=self._draw_accuracy_table).pack(side="left", padx=(10, 0))
        self.accuracy_box = tk.Frame(tab, bg=WHITE)
        self.accuracy_box.pack(fill="both", expand=True, padx=10, pady=8)
        self._draw_accuracy_table()
        left_out = (f"  Not compared (no matching field in the Final output): {', '.join(ac.not_in_final(self.phase_name))}."
                    if self.mode == "final" else "")
        tk.Label(tab, text=f"Red = below the {TARGET:.0f}% target.  Changed on the AVERAGE line = all changed values."
                           + left_out, wraplength=650, justify="left",
                 font=(FONT, 8), bg=WHITE, fg=MUTED).pack(anchor="w", padx=12, pady=(0, 6))

    def _draw_accuracy_table(self):
        """The field table: all chosen batches added together, or one accuracy column per batch (plus the combined one)."""
        ttk = self.ttk
        for child in self.accuracy_box.winfo_children():
            child.destroy()
        head = ac.summary(self.total_stats, self.pairs)
        batchwise = self.view_var.get() == "batchwise" and len(self.stats_by_batch) > 1
        if batchwise:
            names = list(self.stats_by_batch)
            columns = ["field"] + [f"b{n}" for n in range(len(names))] + ["all"]
            heads = [("field", "Field (field accuracy)", 150, "w")]
            heads += [(f"b{n}", name, 105, "e") for n, name in enumerate(names)] + [("all", "ALL TOGETHER", 110, "e")]
        else:
            columns = ["field", "compared", "changed", "field_acc", "value_acc", "char_acc"]
            heads = [("field", "Field", 130, "w"), ("compared", "Images", 70, "e"), ("changed", "Changed", 75, "e"),
                     ("field_acc", "Field accuracy", 110, "e"), ("value_acc", "Where a value exists", 140, "e"),
                     ("char_acc", "Character accuracy", 130, "e")]
        table = ttk.Treeview(self.accuracy_box, columns=columns, show="headings", selectmode="browse")
        for key, title, width, anchor in heads:
            table.heading(key, text=title, anchor=anchor)
            table.column(key, width=width, anchor=anchor, stretch=not batchwise or key == "field")
        table.tag_configure("low", foreground=RED)
        table.tag_configure("average", background="#e3ecfb", font=(FONT, 10, "bold"))
        if batchwise:
            counts = {name: sum(1 for p in self.pairs if p["batch"] == name) for name in names}
            table.insert("", "end", values=("Images compared", *[counts[n] for n in names], len(self.pairs)), tags=("average",))
            for i, total in enumerate(self.total_stats):
                values = [self.stats_by_batch[n][i]["field_accuracy"] for n in names] + [total["field_accuracy"]]
                table.insert("", "end", values=(total["field"], *[f"{v:.2f} %" for v in values]),
                             tags=("low",) if min(values) < TARGET else ())
            averages = [ac.summary(self.stats_by_batch[n], [p for p in self.pairs if p["batch"] == n])
                        ["average_field_accuracy"] for n in names] + [head["average_field_accuracy"]]
            table.insert("", "end", values=("AVERAGE", *[f"{v:.2f} %" for v in averages]), tags=("average",))
        else:
            for s in self.total_stats:
                table.insert("", "end", values=(s["field"], s["compared"], s["changed"], f"{s['field_accuracy']:.2f} %",
                                                f"{s['value_accuracy']:.2f} %", f"{s['char_accuracy']:.2f} %"),
                             tags=("low",) if s["field_accuracy"] < TARGET else ())
            table.insert("", "end", values=("AVERAGE", "", head["changed_values"],
                                            f"{head['average_field_accuracy']:.2f} %",
                                            f"{head['average_value_accuracy']:.2f} %",
                                            f"{head['average_char_accuracy']:.2f} %"), tags=("average",))
        scroll = ttk.Scrollbar(self.accuracy_box, orient="vertical", command=table.yview)
        table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        if batchwise:
            across = ttk.Scrollbar(self.accuracy_box, orient="horizontal", command=table.xview)
            table.configure(xscrollcommand=across.set)
            across.pack(side="bottom", fill="x")
        table.pack(side="left", fill="both", expand=True)
        self.accuracy_table = table

    def _images_tab(self, tab):
        tk, ttk = self.tk, self.ttk
        choice = tk.Frame(tab, bg=WHITE)
        choice.pack(fill="x", padx=10, pady=(10, 4))
        self.all_radio = tk.Radiobutton(choice, text="", variable=self.only_changed, value=False, bg=WHITE,
                                        font=(FONT, 10), command=self.fill_images, activebackground=WHITE)
        self.all_radio.pack(side="left")
        self.changed_radio = tk.Radiobutton(choice, text="", variable=self.only_changed, value=True, bg=WHITE,
                                            font=(FONT, 10), command=self.fill_images, activebackground=WHITE)
        self.changed_radio.pack(side="left", padx=(18, 0))
        box = tk.Frame(tab, bg=WHITE, highlightbackground=LINE, highlightthickness=1)
        box.pack(fill="both", expand=True, padx=10)
        self.image_table = ttk.Treeview(box, columns=("image", "count", "fields"), show="headings", height=8,
                                        selectmode="browse")
        for key, title, width in (("image", "Image", 190), ("count", "Changes", 70), ("fields", "Changed fields", 360)):
            self.image_table.heading(key, text=title, anchor="w",
                                     command=lambda k=key: self.sort_clicked(self.image_table, k))
            self.image_table.column(key, width=width, anchor="w")
        self.image_table.tag_configure("changed", foreground=RED)
        scroll = ttk.Scrollbar(box, orient="vertical", command=self.image_table.yview)
        self.image_table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.image_table.pack(side="left", fill="both", expand=True)
        self.image_table.bind("<<TreeviewSelect>>", self.image_selected)
        tk.Label(tab, text=f"OCR value and {self.other_name} value of the chosen image (values that differ in red)", font=(FONT, 9),
                 bg=WHITE, fg=MUTED).pack(anchor="w", padx=12, pady=(8, 0))
        box2 = tk.Frame(tab, bg=WHITE, highlightbackground=LINE, highlightthickness=1)
        box2.pack(fill="both", expand=True, padx=10, pady=(2, 10))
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
        self.sorting = {}   # table name -> (column, descending); a click on a heading sorts, a second click reverses
        self.headings = {str(t): {k: t.heading(k, "text") for k in t["columns"]} for t in (self.image_table, self.compare_table)}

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
    AccuracyApp(root)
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
