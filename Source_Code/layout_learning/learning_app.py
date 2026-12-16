"""Prodocs Citation Learning - learns the form layouts and field-box positions from the images. No OCR is run.

A team leader picks the folder with the batch images, presses one button and gets learned_layouts.json (the layouts, the
positions of the printed rules and check boxes) and a short report. The OCR application reads the learned file when it is
rebuilt (weekly). Images are only read, never changed. Nothing leaves this PC: there is no network code.
"""
import sys
import threading
import traceback
from datetime import datetime
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
SRC = HERE.parent
sys.path[:0] = [str(SRC / "core"), str(SRC / "image_processing"), str(HERE)]
import app_config as cfg  # noqa: E402
import layout_learner as ll  # noqa: E402

INK, MUTED, LINE, BG, WHITE, PANEL = "#1f2328", "#6b7480", "#dcdfe4", "#efede6", "#ffffff", "#f5f3ec"
DARK_BLUE, GREEN, ORANGE, RED = "#0b2e6f", "#16a34a", "#c2410c", "#d0342c"
FONT = "Segoe UI"
LEARNING_DIR = cfg.CITATIONS_ROOT / "Learning"
DEFAULT_IMAGES = LEARNING_DIR / "Print" / "Images"
DEFAULT_OUT = LEARNING_DIR / "Learned"
HELP_TEXT = (
    "What this program does\n\n"
    "It looks at the images only (no OCR is run) and measures the printed structure of each form: the long horizontal "
    "and vertical rules and the small check boxes. Images with the same structure form one layout. For every layout it "
    "stores the position of each rule and box in inches (so 300 and 500 DPI scans compare) and how far the positions move "
    "from scan to scan.\n\n"
    "How to use it\n"
    "1. Images folder: the folder that holds the batch folders of the week (one sub-folder per batch, with the TIFFs).\n"
    "2. Output folder: where learned_layouts.json and the report are saved. An earlier learned_layouts.json is kept as a "
    "dated backup (.bak.json).\n"
    "3. Press Start learning. The window shows the progress. Stop ends the run and saves nothing.\n"
    "4. Read the table. 'New' in the Review column means a layout that the earlier file did not have: look at it before "
    "the weekly rebuild. 'Known' means the earlier file already had it.\n\n"
    "The OCR application reads learned_layouts.json when it is rebuilt. This program does not change the OCR by itself, "
    "does not learn any written-to-code mapping, never changes an image, and sends nothing outside this PC."
)


def write_crash_log(text):
    try:
        path = cfg.APP_DIR / "learning_crash_log.txt"
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(f"--- {datetime.now():%Y-%m-%d %H:%M:%S} ---\n{text}\n")
        return path
    except OSError:
        return None


def resource(name):
    base = Path(getattr(sys, "_MEIPASS", SRC / "accuracy_analysis"))
    return base / "assets" / name


def run_learning(images_dir, out_dir, progress=None, should_stop=None):
    """Learn from the images folder and save the result. Returns (result, saved json path, report path, review status).
    Returns (None, None, None, {}) when the run was stopped (nothing is saved) and raises ValueError when there is nothing
    to learn from."""
    paths = ll.collect_paths(images_dir)
    if not paths:
        raise ValueError("No TIFF images were found in that folder (or in its batch folders).")
    previous = ll.load_previous(out_dir)
    result = ll.learn(paths, progress, should_stop)
    if should_stop and should_stop():
        return None, None, None, {}
    status = ll.compare(previous, result)
    saved = ll.save(result, out_dir)
    lines = [f"Citation Learning report {datetime.now():%Y-%m-%d %H:%M}", f"Images folder: {images_dir}", ll.report(result), ""]
    for item in result["layouts"]:
        lines.append(f"{item['id']}: {status[item['id']].upper()} layout, {item['images']} images")
    if result["unreadable"]:
        lines += ["", "Images not usable (no form structure found):"] + [f"  {name}" for name in result["unreadable"]]
    report_path = Path(out_dir) / f"learning_report_{datetime.now():%Y%m%d_%H%M%S}.txt"
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return result, saved, report_path, status


class LearningApp:
    def __init__(self, root):
        import tkinter as tk
        from tkinter import ttk

        self.tk, self.ttk, self.root = tk, ttk, root
        root.title(f"Prodocs Citation Learning  -  {cfg.COMPANY_NAME}")
        root.geometry(f"{min(1100, root.winfo_screenwidth() - 20)}x{min(720, root.winfo_screenheight() - 80)}+20+10")
        root.minsize(900, 560)
        root.configure(bg=BG)
        self.images_var = tk.StringVar(value=str(DEFAULT_IMAGES))
        self.out_var = tk.StringVar(value=str(DEFAULT_OUT))
        self.state_var = tk.StringVar(value="Choose the images folder, then press Start learning.")
        self.stop_flag, self.worker, self.outcome, self.done_count, self.total_count = False, None, None, 0, 1
        root.protocol("WM_DELETE_WINDOW", self.close)
        self._build()

    # ----------------------------------------------------------------- window
    def _build(self):
        tk, ttk = self.tk, self.ttk
        bar = tk.Frame(self.root, bg=PANEL, highlightbackground=LINE, highlightthickness=1)
        bar.pack(fill="x")
        tk.Label(bar, text="Citation Learning", bg=PANEL, fg=DARK_BLUE, font=(FONT, 16, "bold")).pack(side="left", padx=14, pady=8)
        tk.Label(bar, text="learns form layouts and box positions from the images (no OCR)", bg=PANEL, fg=MUTED,
                 font=(FONT, 10)).pack(side="left")
        self._logo(bar, 110).pack(side="right", padx=10, pady=4)

        card = tk.Frame(self.root, bg=WHITE, highlightbackground=LINE, highlightthickness=1)
        card.pack(fill="x", padx=14, pady=(12, 6))
        for row, (label, var, command) in enumerate((("Images folder", self.images_var, self.pick_images),
                                                     ("Output folder", self.out_var, self.pick_out))):
            tk.Label(card, text=label, bg=WHITE, fg=INK, font=(FONT, 10, "bold"), width=14, anchor="w").grid(row=row, column=0, padx=10, pady=6)
            ttk.Entry(card, textvariable=var, width=90).grid(row=row, column=1, sticky="we", pady=6)
            ttk.Button(card, text="Browse", command=command).grid(row=row, column=2, padx=10)
        card.columnconfigure(1, weight=1)

        buttons = tk.Frame(self.root, bg=BG)
        buttons.pack(fill="x", padx=14, pady=4)
        self.start_btn = ttk.Button(buttons, text="Start learning", command=self.start)
        self.stop_btn = ttk.Button(buttons, text="Stop", command=self.stop, state="disabled")
        self.start_btn.pack(side="left")
        self.stop_btn.pack(side="left", padx=6)
        ttk.Button(buttons, text="Open output folder", command=self.open_out).pack(side="left", padx=6)
        ttk.Button(buttons, text="Help", command=self.show_help).pack(side="left", padx=6)
        ttk.Button(buttons, text="Exit", command=self.close).pack(side="right")

        self.progress = ttk.Progressbar(self.root, mode="determinate")
        self.progress.pack(fill="x", padx=14, pady=(6, 2))
        tk.Label(self.root, textvariable=self.state_var, bg=BG, fg=INK, font=(FONT, 10), anchor="w").pack(fill="x", padx=14)

        columns = ("layout", "images", "batches", "dpi", "rules", "boxes", "shift", "review")
        heads = ("Layout", "Images", "Batches", "DPI", "Rules (horizontal / vertical)", "Check boxes", "Scan shift (in)", "Review")
        widths = (70, 70, 260, 60, 170, 90, 120, 80)
        self.table = ttk.Treeview(self.root, columns=columns, show="headings", height=9)
        for column, head, width in zip(columns, heads, widths):
            self.table.heading(column, text=head)
            self.table.column(column, width=width, anchor="w")
        self.table.tag_configure("new", foreground=ORANGE)
        self.table.pack(fill="both", expand=True, padx=14, pady=8)
        self.report_box = tk.Text(self.root, height=7, bg=WHITE, fg=INK, font=("Consolas", 9), relief="flat",
                                  highlightbackground=LINE, highlightthickness=1)
        self.report_box.pack(fill="x", padx=14, pady=(0, 12))

    def _logo(self, parent, width):
        tk = self.tk
        try:
            from PIL import Image, ImageTk

            logo = Image.open(resource("prodocs_logo.jpg"))
            logo = logo.resize((width, round(width * logo.height / logo.width)), Image.LANCZOS)
            self._photo = ImageTk.PhotoImage(logo)
            return tk.Label(parent, image=self._photo, bg=PANEL)
        except Exception:
            return tk.Label(parent, text=cfg.COMPANY_NAME, bg=PANEL, fg=DARK_BLUE, font=(FONT, 10, "bold"))

    # ----------------------------------------------------------------- actions
    def pick_images(self):
        from tkinter import filedialog

        folder = filedialog.askdirectory(parent=self.root, title="Folder with the batch image folders",
                                         initialdir=self.images_var.get() if Path(self.images_var.get()).is_dir() else str(LEARNING_DIR))
        if folder:
            self.images_var.set(folder)

    def pick_out(self):
        from tkinter import filedialog

        folder = filedialog.askdirectory(parent=self.root, title="Folder for learned_layouts.json", initialdir=str(LEARNING_DIR))
        if folder:
            self.out_var.set(folder)

    def open_out(self):
        import os

        folder = Path(self.out_var.get().strip())
        folder.mkdir(parents=True, exist_ok=True)
        os.startfile(folder)  # noqa: S606 (Windows: opens the folder in Explorer)

    def show_help(self):
        from tkinter import messagebox

        messagebox.showinfo("Citation Learning - help", HELP_TEXT, parent=self.root)

    def start(self):
        from tkinter import messagebox

        images = Path(self.images_var.get().strip())
        if not images.is_dir():
            messagebox.showerror("Images folder", "The images folder does not exist. Choose it with Browse.", parent=self.root)
            return
        for item in self.table.get_children():
            self.table.delete(item)
        self.report_box.delete("1.0", "end")
        self.stop_flag, self.outcome, self.done_count, self.total_count = False, None, 0, 1
        self.progress.configure(value=0, maximum=1)
        self.start_btn.configure(state="disabled")
        self.stop_btn.configure(state="normal")
        self.state_var.set("Looking for the images ...")
        out = Path(self.out_var.get().strip())
        self.worker = threading.Thread(target=self._work, args=(images, out), daemon=True)
        self.worker.start()
        self.root.after(300, self._poll)

    def close(self):
        self.stop_flag = True   # a run in progress ends after its current image and saves nothing
        self.root.destroy()

    def stop(self):
        self.stop_flag = True
        self.state_var.set("Stopping after the current image ...")

    def _work(self, images, out):
        def progress(done, total):
            self.done_count, self.total_count = done, total

        try:
            self.outcome = ("ok", run_learning(images, out, progress, lambda: self.stop_flag))
        except ValueError as error:
            self.outcome = ("message", str(error))
        except Exception:
            self.outcome = ("error", traceback.format_exc())

    def _poll(self):
        if self.worker is not None and self.worker.is_alive():
            self.progress.configure(maximum=max(1, self.total_count), value=self.done_count)
            if not self.stop_flag:
                self.state_var.set(f"Learning: image {self.done_count} of {self.total_count if self.done_count else '...'}")
            self.root.after(300, self._poll)
            return
        self.start_btn.configure(state="normal")
        self.stop_btn.configure(state="disabled")
        kind, payload = self.outcome or ("message", "The run did not finish.")
        if kind == "message":
            self.state_var.set(payload)
        elif kind == "error":
            path = write_crash_log(payload)
            self.state_var.set(f"The learning stopped because of an error. Details: {path}")
        else:
            self._show(*payload)

    def _show(self, result, saved, report_path, status):
        if result is None:
            self.state_var.set("Stopped. Nothing was saved.")
            return
        self.progress.configure(value=self.progress["maximum"])
        for item in result["layouts"]:
            rules = f"{len(item['horizontal_rules'])} / {len(item['vertical_rules'])}"
            shift = f"{item['scan_shift_in']['min']} to {item['scan_shift_in']['max']}"
            batches = ", ".join(f"{name} ({count})" for name, count in item["batches"].items())
            review = "New" if status.get(item["id"]) == "new" else "Known"
            self.table.insert("", "end", values=(item["id"], item["images"], batches, f"{item['dpi']:.0f}", rules,
                                                 len(item["boxes"]), shift, review), tags=("new",) if review == "New" else ())
        new = sum(1 for value in status.values() if value == "new")
        self.report_box.insert("1.0", Path(report_path).read_text(encoding="utf-8"))
        self.state_var.set(f"Done: {result['images']} images, {len(result['layouts'])} layouts ({new} new). "
                           f"Saved {saved.name} and {Path(report_path).name} in {saved.parent}")


def main():
    import tkinter as tk

    try:
        root = tk.Tk()
        LearningApp(root)
        root.mainloop()
    except Exception:
        write_crash_log(traceback.format_exc())
        raise

    return 0


if __name__ == "__main__":
    sys.exit(main())
