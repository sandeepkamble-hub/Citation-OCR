"""Style B ("3D" look) for the tkinter windows: glossy rounded buttons and figure cards drawn with Pillow.

Used by the Citation OCR window. (The Quality Analysis window has its own copy of the same drawing code.)
Every helper falls back to a flat widget when Pillow is not available.
"""
_GLOSS = {}


def _hex(colour):
    colour = colour.lstrip("#")
    return tuple(int(colour[i:i + 2], 16) for i in (0, 2, 4))


def gloss_image(width, height, top, bottom, border=None, radius=10, shadow=0):
    """A rounded picture with a top-to-bottom gradient, a white shine line and an optional soft shadow (a PhotoImage, or None)."""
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
    ImageDraw.Draw(card).line((radius, 1, w - radius, 1), fill=(255, 255, 255, 190))   # the shine along the top edge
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


def gloss_button(tk, parent, text, command, pri=False, font=("Segoe UI", 10), fg=None, pady=5, min_width=0):
    """A glossy rounded button. pri=True: the blue main button. A disabled button keeps its shape and greys its text."""
    import tkinter.font as tkfont

    fg = fg or ("#ffffff" if pri else "#1f2328")
    width = max(min_width, tkfont.Font(font=font).measure(text) + 34)
    height = 20 + 2 * pady
    picture = gloss_image(width, height + 4, "#3b7be8" if pri else "#ffffff", "#0f46a8" if pri else "#d9dfeb",
                          border="#0b3a8c" if pri else "#8c96a8", radius=height // 2, shadow=4)
    if picture is None:
        return tk.Button(parent, text=text, command=command, font=font, bg="#ffffff", fg="#1f2328", relief="solid", bd=1,
                         padx=12, pady=pady, cursor="hand2")
    bg = parent["bg"]
    return tk.Button(parent, text=text, command=command, image=picture, compound="center", fg=fg, font=font, bd=0,
                     highlightthickness=0, relief="flat", bg=bg, activebackground=bg, activeforeground=fg, cursor="hand2",
                     padx=0, pady=0, width=width, height=height + 4, disabledforeground="#8793a8")


class TileText:
    """The value or caption of a figure card. It behaves like a label (configure, cget) and redraws the card."""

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


class FigureCard:
    """A glossy rounded card with a coloured top edge, a big figure (value) and a caption, drawn on one canvas."""

    def __init__(self, tk, parent, caption, colour, font="Segoe UI", muted="#5d6672", value_colour=None, height=82):
        self.canvas = tk.Canvas(parent, bg=parent["bg"], highlightthickness=0, height=height)
        self.colour, self.font = colour, font
        self.value = TileText(self, "–", value_colour or colour)
        self.caption = TileText(self, caption, muted)
        self.canvas.bind("<Configure>", lambda _e: self.draw())

    def grid(self, **kw):
        self.canvas.grid(**kw)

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
            canvas.create_rectangle(1, 1, width - 2, height - 4, fill="#ffffff", outline="#b9c2d3")
        canvas.create_rectangle(10, 3, width - 10, 6, fill=self.colour, outline="")
        canvas.create_text(14, 30, anchor="w", text=self.value.text, font=(self.font, 18, "bold"), fill=self.value.fg)
        canvas.create_text(14, 58, anchor="w", text=self.caption.text, font=(self.font, 9), fill=self.caption.fg)
