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

GREEN, BLUE, INK, MUTED, LINE, BG, WHITE = "#12c28b", "#1769e0", "#1f2328", "#5d6672", "#dfe4ea", "#f3f6fa", "#ffffff"
OK_BG, OK_FG, WARN_BG, WARN_FG, BAD_FG = "#e0f6ec", "#0a7a54", "#fff1d6", "#9a5f00", "#d0342c"
FONT = "Segoe UI"
HELP_TEXT = (
    "1. The INPUT folder starts as C:\\Citations_new\\Images. Choose either a batch folder that holds the TIFF\n"
    "   images (its name is the batch number), or a folder that holds several batch folders: every batch folder\n"
    "   inside is read, one after the other. The batch header image 00000000.tif is not read; it gets a blank row.\n"
    "   All data is written in capitals.\n"
    "2. The OUTPUT folder starts as C:\\Citations_new\\OCR Output. The CSV is saved inside a folder named with\n"
    "   today's date (created if missing), e.g. C:\\Citations_new\\OCR Output\\2026-12-08\\<BatchName>.csv.\n"
    "   An existing CSV is never overwritten.\n"
    "3. Press Start and keep the window open. Reading takes roughly 15-30 seconds per image.\n"
    "4. When it is finished, a time report (one line per batch) is saved next to the CSV files and can be\n"
    "   downloaded with the 'Download time report' button.\n\n"
    "'Need a look' counts images with a warning, for example the two citation numbers differ or none was read.\n"
    "Commercial is read from its Y / N check boxes (Y only when Y is checked and N is not). Traffic and NonTraffic are left blank. Date of Violation is 999999 when not found.\n"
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
        root.geometry("1060x720")
        root.minsize(900, 640)
        root.configure(bg=BG)
        self.input_var = tk.StringVar(value=first_folder or str(cfg.IMAGES_DIR))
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
                        lightcolor=BLUE, darkcolor=BLUE, thickness=12)
        style.configure("Treeview", rowheight=26, font=(FONT, 10), background=WHITE, fieldbackground=WHITE,
                        borderwidth=0)
        style.configure("Treeview.Heading", font=(FONT, 10, "bold"), background=WHITE, foreground=MUTED,
                        relief="flat")
        style.map("Treeview", background=[("selected", "#e8f6f1")], foreground=[("selected", INK)])

    def _card(self, parent):
        return self.tk.Frame(parent, bg=WHITE, highlightbackground=LINE, highlightthickness=1)

    def _sidebar(self):
        tk = self.tk
        side = tk.Frame(self.root, bg=WHITE, width=210, highlightbackground=LINE, highlightthickness=1)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        try:
            from PIL import Image, ImageTk

            logo = Image.open(resource("prodocs_logo.jpg"))
            logo = logo.resize((182, round(182 * logo.height / logo.width)), Image.LANCZOS)
            self.logo = ImageTk.PhotoImage(logo)  # kept so it is not garbage collected
            tk.Label(side, image=self.logo, bg=WHITE).pack(padx=14, pady=(18, 18))
        except Exception:
            tk.Label(side, text="prodocs", font=(FONT, 20, "bold"), bg=WHITE, fg=INK).pack(pady=18)
        items = (("▶  New batch", None, True), ("📄  Open output folder", self.open_output, False),
                 ("🕘  Open logs folder", lambda: open_folder(cfg.LOG_DIR), False), ("❓  Help", self.show_help, False))
        for text, command, selected in items:
            label = tk.Label(side, text=text, font=(FONT, 11, "bold" if selected else "normal"), anchor="w",
                             bg="#e8f6f1" if selected else WHITE, fg=OK_FG if selected else MUTED,
                             padx=12, pady=9, cursor="hand2" if command else "arrow")
            label.pack(fill="x", padx=10, pady=1)
            if command:
                label.bind("<Button-1>", lambda _e, c=command: c())
        tk.Label(side, text=f"Citation OCR\n{cfg.COMPANY_NAME}\nRuns offline on this PC.", justify="left",
                 font=(FONT, 8), bg=WHITE, fg=MUTED).pack(side="bottom", anchor="w", padx=14, pady=14)

    def _main(self):
        tk, ttk = self.tk, self.ttk
        main = tk.Frame(self.root, bg=BG)
        main.pack(side="left", fill="both", expand=True, padx=22, pady=18)
        head = tk.Frame(main, bg=BG)
        head.pack(fill="x")
        tk.Label(head, text="New batch", font=(FONT, 17, "bold"), bg=BG, fg=INK).pack(side="left")

        paths = tk.Frame(main, bg=BG)
        paths.pack(fill="x", pady=(14, 0))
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
            tk.Button(line, text="Browse…", command=command, font=(FONT, 10), bg=WHITE, relief="solid", bd=1,
                      padx=10, cursor="hand2").pack(side="left", padx=(6, 0))
            tk.Label(card, textvariable=hint, font=(FONT, 9), bg=WHITE, fg=MUTED, wraplength=400, justify="left",
                     anchor="w").pack(anchor="w", padx=12, pady=(0, 10))
        self.input_var.trace_add("write", lambda *_: self.refresh_hints())
        self.output_var.trace_add("write", lambda *_: self.refresh_hints())

        actions = tk.Frame(main, bg=BG)
        actions.pack(fill="x", pady=(12, 0))
        self.start_button = tk.Button(actions, text="▶  Start", command=self.start, font=(FONT, 11, "bold"), bg=BLUE,
                                      fg=WHITE, activebackground="#1356b8", activeforeground=WHITE, relief="flat",
                                      padx=26, pady=7, cursor="hand2", disabledforeground="#cfd8e8")
        self.start_button.pack(side="left")
        self.report_button = tk.Button(actions, text="⬇  Download time report", command=self.download_report,
                                       font=(FONT, 10), bg=WHITE, relief="solid", bd=1, padx=14, pady=6,
                                       cursor="hand2", state="disabled")
        self.report_button.pack(side="left", padx=(10, 0))
        self.refresh_button = tk.Button(actions, text="↻  Refresh", command=self.refresh_all, font=(FONT, 10), bg=WHITE,
                                        relief="solid", bd=1, padx=14, pady=6, cursor="hand2")
        self.refresh_button.pack(side="left", padx=(10, 0))
        self.handwriting_var = tk.BooleanVar(value=False)
        available = (cfg.APP_DIR / "Models" / "trocr-small-handwritten" / "config.json").is_file()
        self.handwriting_check = tk.Checkbutton(
            actions, text="Handwritten forms (slower)" if available else "Handwritten forms (model not installed)",
            variable=self.handwriting_var, bg=BG, font=(FONT, 10), activebackground=BG, anchor="w",
            state="normal" if available else "disabled")
        self.handwriting_check.pack(side="left", padx=(18, 0))

        tiles = tk.Frame(main, bg=BG)
        tiles.pack(fill="x", pady=12)
        tiles.columnconfigure((0, 1, 2, 3), weight=1, uniform="t")
        self.tile = {}
        for col, (key, caption, colour) in enumerate((("total", "Images in batch", INK), ("done", "Finished", OK_FG),
                                                      ("warn", "Need a look (warnings)", WARN_FG),
                                                      ("left", "Time left (estimate)", INK))):
            card = self._card(tiles)
            card.grid(row=0, column=col, sticky="nsew", padx=4)
            value = tk.Label(card, text="–", font=(FONT, 22, "bold"), bg=WHITE, fg=colour)
            value.pack(anchor="w", padx=12, pady=(8, 0))
            tk.Label(card, text=caption, font=(FONT, 9), bg=WHITE, fg=MUTED).pack(anchor="w", padx=12, pady=(0, 8))
            self.tile[key] = value

        self._overlay(main)
        self.status = tk.Label(main, text="Choose the input and output folders, then press Start.", bg=BG, fg=MUTED,
                               font=(FONT, 10), anchor="w", justify="left", wraplength=760)
        self.status.pack(fill="x", pady=(6, 6))

        table_card = self._card(main)
        table_card.pack(fill="both", expand=True)
        self.table = ttk.Treeview(table_card, columns=("image", "status", "citation"), show="headings", height=8)
        for key, title, width in (("image", "Image", 220), ("status", "Status", 140), ("citation", "Citation number log", 300)):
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
        self.text.pack(fill="x", pady=(8, 0))
        self.say("Everything stays on this PC. Images are never changed. The CSV is saved in a folder named with "
                 "today's date.")
        self.refresh_hints()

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
        for key in ("done", "warn", "left"):
            self.tile[key].configure(text="–")
        self.tile["total"].configure(text="–")
        self.report, self.report_saved = [], None
        self.report_button.configure(state="disabled")
        self.start_button.configure(state="normal")
        self.hide_overlay()
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.configure(state="disabled")
        self.status.configure(text="Choose the input and output folders, then press Start.", fg=MUTED)
        self.say("Everything stays on this PC. Images are never changed. The CSV is saved in a folder named with "
                 "today's date.")
        self.refresh_hints()

    def say(self, text):
        self.text.configure(state="normal")
        self.text.insert("end", text + "\n")
        self.text.see("end")
        self.text.configure(state="disabled")

    def find_batches(self):
        text = self.input_var.get().strip()
        try:
            return run_batch.find_batches(Path(text)) if text and Path(text).is_dir() else []
        except OSError:
            return []

    def refresh_hints(self):
        text = self.input_var.get().strip()
        batches = self.find_batches()
        count = sum(len(run_batch.list_tiffs(b)) for b in batches)
        if not batches:
            self.input_hint.set("Choose the folder that holds the TIFF images, or a folder of batch folders")
        elif len(batches) == 1:
            self.input_hint.set(f"{count} TIFF images found")
        else:
            self.input_hint.set(f"{len(batches)} batch folders found ({count} TIFF images). They are read one by one.")
        if batches and not self.running:
            self.tile["total"].configure(text=str(count))
        name = batches[0].name if len(batches) == 1 else "<BatchName>"
        self.output_hint.set(f"Saved as: {self.output_var.get().strip()}\\{datetime.now().strftime(cfg.DATE_FOLDER_FORMAT)}"
                             f"\\{name}.csv")

    def pick_input(self):
        from tkinter import filedialog

        folder = filedialog.askdirectory(parent=self.root, title="Choose the input folder (TIFF images)")
        if folder:
            self.input_var.set(os.path.normpath(folder))

    def pick_output(self):
        from tkinter import filedialog

        folder = filedialog.askdirectory(parent=self.root, title="Choose the output folder for the CSV")
        if folder:
            self.output_var.set(os.path.normpath(folder))

    def open_output(self):
        root = Path(self.output_var.get().strip() or cfg.PRODUCTION_CSV_DIR)
        today = run_batch.dated_folder(root)
        open_folder(today if today.is_dir() else root)

    def show_help(self):
        from tkinter import messagebox

        messagebox.showinfo("Help - Prodocs Citation OCR", HELP_TEXT, parent=self.root)

    def close(self):
        from tkinter import messagebox

        if self.running and not messagebox.askyesno(
                "Stop?", "A batch is still being read. If you close now, no CSV is written for it. Close anyway?",
                parent=self.root):
            return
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
        elif self.batch_seen:
            self.offset += self.batch_total
        else:   # nothing was read (for example its CSV already exists): do not count its images
            self.grand_total = max(0, self.grand_total - self.batch_sizes.get(name, 0))

    def on_report(self, rows, saved):
        self.report = rows
        self.report_saved = saved
        self.report_button.configure(state="normal" if rows else "disabled")
        for r in time_report.report_rows(rows):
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
        self.start_button.configure(state="normal")
        self.hide_overlay()
        self.tile["left"].configure(text="0 min" if code == 0 else "–")
        if code == 0:
            self.status.configure(text="Finished. The CSV is saved in the dated folder shown in the messages below.",
                                  fg=OK_FG)
            messagebox.showinfo("Finished", f"{self.done} images processed in {self.batch_count} batch(es).\n"
                                            "The CSV files are saved in the output folder, inside a folder named "
                                            "with today's date.\nThe time report is ready: use 'Download time report'.",
                                parent=self.root)
        elif "STOPPED" not in self.status.cget("text") and "UNEXPECTED" not in self.status.cget("text"):
            self.status.configure(text="Finished with problems. Read the messages below.", fg=BAD_FG)

    # ---- running
    def start(self):
        from tkinter import messagebox

        if self.running:
            return
        out_dir = self.output_var.get().strip()
        if not self.input_var.get().strip() or not Path(self.input_var.get().strip()).is_dir():
            messagebox.showwarning("Input folder", "Please choose an input folder that exists.", parent=self.root)
            return
        if not out_dir:
            messagebox.showwarning("Output folder", "Please choose an output folder.", parent=self.root)
            return
        batches = self.find_batches()
        if not batches:
            messagebox.showwarning("Input folder", "No TIFF images were found in that folder or in the folders "
                                                   "inside it.", parent=self.root)
            return
        self.batch_sizes = {b.name: len(run_batch.list_tiffs(b)) for b in batches}
        total = sum(self.batch_sizes.values())
        self.running, self.started, self.done, self.warned, self.total = True, time.time(), 0, 0, total
        self.offset, self.grand_total, self.batch_count, self.batch_name = 0, total, len(batches), ""
        self.report, self.report_saved = [], None
        self.use_handwriting = bool(self.handwriting_var.get())
        self.start_button.configure(state="disabled")
        self.report_button.configure(state="disabled")
        for row in self.table.get_children():
            self.table.delete(row)
        self.show_overlay(total)
        for key, text in (("total", str(total)), ("done", "0"), ("warn", "0"), ("left", "–")):
            self.tile[key].configure(text=text)
        self.status.configure(text="Loading the OCR models (the first image takes longer)…", fg=MUTED)
        self.say(f"{len(batches)} batch(es), {total} images. Batches are read one by one.")
        threading.Thread(target=self.work, args=(batches, Path(out_dir)), daemon=True).start()

    def work(self, batches, out_dir):
        sys.stdout = sys.stderr = QueueWriter(self.messages)
        code = 2
        try:
            code, summaries = run_batch.execute_all(
                batches, out_dir, progress=lambda *info: self.messages.put(("progress", info)),
                batch_event=lambda *info: self.messages.put(("batch", info)),
                handwriting=self.use_handwriting)
            saved = None
            if summaries:
                stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                try:
                    saved = time_report.write_report(
                        run_batch.dated_folder(out_dir) / f"OCR_Time_Report_{stamp}.csv", summaries)
                except OSError:
                    saved = None
                self.messages.put(("report", (summaries, saved)))
        except BaseException:  # shown in the window and saved, never silently lost
            path = write_crash_log(traceback.format_exc())
            self.messages.put(("log", "UNEXPECTED ERROR. " + (f"Details saved in {path}" if path else "")))
            self.messages.put(("log", traceback.format_exc().strip().splitlines()[-1]))
        self.messages.put(("done", code))


def main():
    import tkinter as tk

    first = sys.argv[1] if len(sys.argv) > 1 else ""
    root = tk.Tk()
    App(root, first)
    root.mainloop()
    return 0


if __name__ == "__main__":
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
