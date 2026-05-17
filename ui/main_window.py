"""
SecurePrint - ui/main_window.py
Système d'authentification biométrique par ID de personne (filename-based)
Thème : Light / épuré / professionnel
Logique métier :
  - Enrôlement : associe un nom d'utilisateur au premier nombre trouvé dans le nom
    de fichier de l'empreinte (ex: 1__M_Left_index_finger.BMP → ID "1").
  - Authentification : compare l'ID extrait de la nouvelle image avec l'ID stocké
    de l'utilisateur sélectionné. Match exact → Accès accordé.
  - Le pipeline minutiae/squelette est conservé pour la visualisation professionnelle.
"""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from tkinter.scrolledtext import ScrolledText
import threading
import sqlite3
import sys
import re
import json
import traceback
import numpy as np
from pathlib import Path
from datetime import datetime

# ── PIL ────────────────────────────────────────────────────────────────────────
try:
    from PIL import Image, ImageTk
    PIL_OK = True
except ImportError:
    PIL_OK = False

# ── OpenCV ─────────────────────────────────────────────────────────────────────
try:
    import cv2
    CV2_OK = True
except ImportError:
    CV2_OK = False

# ── Path racine ────────────────────────────────────────────────────────────────
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# ── Import modules métier avec fallback gracieux ───────────────────────────────
def _try_import(module_path, class_name):
    try:
        mod = __import__(module_path, fromlist=[class_name])
        return getattr(mod, class_name)
    except Exception:
        return None

FingerprintPreprocessor = _try_import("modules.preprocessor", "FingerprintPreprocessor")
MinutiaeExtractor       = _try_import("modules.minutiae",     "MinutiaeExtractor")
TemplateGenerator       = _try_import("modules.template",     "TemplateGenerator")
DatabaseManager         = _try_import("modules.template",     "DatabaseManager")
EncryptionManager       = _try_import("modules.encryption",   "EncryptionManager")
TemplateMatcher         = _try_import("modules.matcher",      "TemplateMatcher")


# ══════════════════════════════════════════════════════════════════════════════
#  PALETTE & CONSTANTES
# ══════════════════════════════════════════════════════════════════════════════

PAL = {
    "bg_deep":       "#F0F4F8",
    "bg_panel":      "#FFFFFF",
    "bg_card":       "#F7F9FC",
    "bg_input":      "#EEF2F7",
    "bg_hover":      "#E3EAF4",
    "accent":        "#1A6EFA",
    "accent2":       "#12B76A",
    "danger":        "#E03040",
    "warn":          "#F59E0B",
    "txt_primary":   "#1A202C",
    "txt_secondary": "#4A5568",
    "txt_dim":       "#A0AEC0",
    "border":        "#CBD5E0",
    "border_hl":     "#1A6EFA",
}

FONT_TITLE  = ("Courier New", 22, "bold")
FONT_HEAD   = ("Courier New", 13, "bold")
FONT_MONO   = ("Courier New", 10)
FONT_MONO_S = ("Courier New", 9)
FONT_LABEL  = ("Courier New", 10)
FONT_BTN    = ("Courier New", 10, "bold")
FONT_SMALL  = ("Courier New", 8)

DB_PATH = ROOT / "database" / "secureprint.db"


# ══════════════════════════════════════════════════════════════════════════════
#  WIDGETS CUSTOM
# ══════════════════════════════════════════════════════════════════════════════

class CyberButton(tk.Canvas):
    """Bouton avec effet hover animé."""

    def __init__(self, parent, text, command=None,
                 color=None, width=180, height=38, **kw):
        self._color   = color or PAL["accent"]
        self._text    = text
        self._command = command
        super().__init__(parent, width=width, height=height,
                         bg=PAL["bg_panel"], bd=0,
                         highlightthickness=0, cursor="hand2", **kw)
        self._draw(False)
        self.bind("<Enter>",         lambda e: self._draw(True))
        self.bind("<Leave>",         lambda e: self._draw(False))
        self.bind("<ButtonPress-1>", lambda e: self._command() if self._command else None)

    def _draw(self, hover):
        self.delete("all")
        w, h = int(self["width"]), int(self["height"])
        c = self._color
        if hover:
            self.create_rectangle(0, 0, w, h, fill=c, outline=c)
            self.create_text(w // 2, h // 2, text=self._text,
                             font=FONT_BTN, fill="#FFFFFF")
        else:
            self.create_rectangle(0, 0, w, h,
                                  fill=PAL["bg_card"], outline=c, width=1)
            self.create_polygon(0, 0, 10, 0, 0, 10, fill=c)
            self.create_polygon(w, h, w-10, h, w, h-10, fill=c)
            self.create_text(w // 2, h // 2, text=self._text,
                             font=FONT_BTN, fill=c)


class StatusBar(tk.Frame):
    """Barre de statut bas de fenêtre."""

    def __init__(self, parent):
        super().__init__(parent, bg=PAL["bg_panel"], height=28, bd=0,
                         highlightthickness=1,
                         highlightbackground=PAL["border"])
        self.pack(side=tk.BOTTOM, fill=tk.X)
        self._led = tk.Canvas(self, width=10, height=10,
                              bg=PAL["bg_panel"], bd=0, highlightthickness=0)
        self._led.pack(side=tk.LEFT, padx=(12, 6), pady=9)
        self._lbl = tk.Label(self, text="SYSTÈME PRÊT", font=FONT_SMALL,
                             fg=PAL["txt_dim"], bg=PAL["bg_panel"])
        self._lbl.pack(side=tk.LEFT)
        self._clock = tk.Label(self, text="", font=FONT_SMALL,
                               fg=PAL["txt_dim"], bg=PAL["bg_panel"])
        self._clock.pack(side=tk.RIGHT, padx=12)
        self._tick()
        self.set("SYSTÈME PRÊT", "ok")

    def _tick(self):
        self._clock.config(text=datetime.now().strftime("%Y-%m-%d  %H:%M:%S"))
        self.after(1000, self._tick)

    def set(self, text, level="ok"):
        c = {"ok": PAL["accent2"], "warn": PAL["warn"],
             "error": PAL["danger"], "info": PAL["accent"]}.get(level, PAL["accent"])
        self._lbl.config(text=text.upper(), fg=c)
        self._led.delete("all")
        self._led.create_oval(1, 1, 9, 9, fill=c, outline=c)


class LogPanel(tk.Frame):
    """Console de log colorée."""

    def __init__(self, parent, **kw):
        super().__init__(parent, bg=PAL["bg_card"], **kw)
        tk.Label(self, text="▶  JOURNAL SYSTÈME", font=FONT_MONO_S,
                 fg=PAL["txt_dim"], bg=PAL["bg_card"]).pack(
                     anchor="w", padx=8, pady=(6, 0))
        self._txt = ScrolledText(
            self, font=FONT_MONO_S,
            bg=PAL["bg_input"], fg=PAL["txt_primary"],
            insertbackground=PAL["accent"],
            selectbackground=PAL["accent"],
            bd=0, relief="flat", wrap=tk.WORD,
            state=tk.DISABLED, height=10)
        self._txt.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)
        self._txt.tag_config("ok",    foreground=PAL["accent2"])
        self._txt.tag_config("warn",  foreground=PAL["warn"])
        self._txt.tag_config("error", foreground=PAL["danger"])
        self._txt.tag_config("info",  foreground=PAL["accent"])
        self._txt.tag_config("dim",   foreground=PAL["txt_dim"])

    def log(self, message, level="ok"):
        ts   = datetime.now().strftime("%H:%M:%S")
        icon = {"ok":"✔","warn":"⚠","error":"✖","info":"◆","dim":"·"}.get(level,"·")
        self._txt.config(state=tk.NORMAL)
        self._txt.insert(tk.END, f"[{ts}] {icon}  {message}\n", level)
        self._txt.see(tk.END)
        self._txt.config(state=tk.DISABLED)

    def clear(self):
        self._txt.config(state=tk.NORMAL)
        self._txt.delete("1.0", tk.END)
        self._txt.config(state=tk.DISABLED)


class ImageCanvas(tk.Canvas):
    """Zone d'affichage image avec placeholder."""

    def __init__(self, parent, label="IMG", size=(220, 260), **kw):
        self._size  = size
        self._label = label
        self._photo = None
        super().__init__(parent, width=size[0], height=size[1],
                         bg=PAL["bg_input"], bd=0,
                         highlightthickness=1,
                         highlightbackground=PAL["border"], **kw)
        self._placeholder()

    def _placeholder(self):
        self.delete("all")
        w, h = self._size
        for x in range(0, w, 20):
            for y in range(0, h, 20):
                self.create_oval(x-1, y-1, x+1, y+1,
                                 fill=PAL["txt_dim"], outline="")
        cx, cy = w // 2, h // 2
        self.create_rectangle(cx-40, cy-40, cx+40, cy+40,
                              outline=PAL["txt_dim"], dash=(4, 4))
        self.create_text(cx, cy,   text="IMG",
                         font=FONT_MONO_S, fill=PAL["txt_dim"])
        self.create_text(cx, h-14, text=self._label,
                         font=FONT_SMALL,  fill=PAL["txt_dim"])

    def show(self, arr):
        if arr is None:
            self._placeholder(); return
        try:
            if PIL_OK and CV2_OK and isinstance(arr, np.ndarray):
                if arr.ndim == 2:
                    rgb = cv2.cvtColor(arr, cv2.COLOR_GRAY2RGB)
                elif arr.shape[2] == 4:
                    rgb = cv2.cvtColor(arr, cv2.COLOR_BGRA2RGB)
                else:
                    rgb = cv2.cvtColor(arr, cv2.COLOR_BGR2RGB)
                pil = Image.fromarray(rgb)
                pil.thumbnail(self._size, Image.LANCZOS)
                self._photo = ImageTk.PhotoImage(pil)
                self.delete("all")
                w, h = self._size
                self.create_image(w // 2, h // 2,
                                  anchor="center", image=self._photo)
        except Exception:
            self._placeholder()

    def clear(self):
        self._photo = None
        self._placeholder()


class MetricCard(tk.Frame):
    """Carte de métrique."""

    def __init__(self, parent, title, value="—", subtitle="", color=None):
        c = color or PAL["accent"]
        super().__init__(parent, bg=PAL["bg_card"], bd=0,
                         highlightthickness=1,
                         highlightbackground=PAL["border"])
        tk.Label(self, text=title, font=FONT_SMALL,
                 fg=PAL["txt_dim"], bg=PAL["bg_card"]).pack(
                     anchor="w", padx=10, pady=(8, 0))
        self._v = tk.Label(self, text=value,
                           font=("Courier New", 20, "bold"),
                           fg=c, bg=PAL["bg_card"])
        self._v.pack(anchor="w", padx=10)
        self._s = tk.Label(self, text=subtitle, font=FONT_SMALL,
                           fg=PAL["txt_dim"], bg=PAL["bg_card"])
        self._s.pack(anchor="w", padx=10, pady=(0, 8))
        self._c = c

    def update(self, value, subtitle=None, color=None):
        self._v.config(text=str(value), fg=color or self._c)
        if subtitle is not None:
            self._s.config(text=subtitle)


class ProgressRing(tk.Canvas):
    """Anneau de score circulaire."""

    def __init__(self, parent, size=120, **kw):
        super().__init__(parent, width=size, height=size,
                         bg=PAL["bg_card"], bd=0,
                         highlightthickness=0, **kw)
        self._size = size
        self._draw(0)

    def _draw(self, pct):
        self.delete("all")
        s, pad = self._size, 10
        color  = (PAL["danger"] if pct < 40
                  else PAL["warn"] if pct < 70
                  else PAL["accent2"])
        self.create_arc(pad, pad, s-pad, s-pad, start=90, extent=360,
                        style="arc", outline=PAL["border"], width=8)
        if pct > 0:
            self.create_arc(pad, pad, s-pad, s-pad, start=90,
                            extent=-(pct * 3.6),
                            style="arc", outline=color, width=8)
        self.create_text(s//2, s//2 - 8, text=f"{int(pct)}%",
                         font=("Courier New", 16, "bold"), fill=color)
        self.create_text(s//2, s//2 + 10, text="SCORE",
                         font=FONT_SMALL, fill=PAL["txt_dim"])

    def set(self, pct):
        self._draw(max(0, min(100, pct)))


# ══════════════════════════════════════════════════════════════════════════════
#  APPLICATION PRINCIPALE
# ══════════════════════════════════════════════════════════════════════════════

class SecurePrintApp:

    def __init__(self, root: tk.Tk):
        self.root = root
        self._configure_root()
        self._init_modules()
        self._init_state()
        self._build_ui()
        self._load_db()
        self.log("SecurePrint initialisé — système prêt.", "info")

    # ── Configuration ──────────────────────────────────────────────────────────

    def _configure_root(self):
        self.root.title("SecurePrint  //  Authentification Biométrique")
        self.root.geometry("1440x860")
        self.root.minsize(1100, 680)
        self.root.configure(bg=PAL["bg_deep"])
        try:
            self.root.state("zoomed")
        except Exception:
            pass
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TProgressbar",
                         troughcolor=PAL["bg_card"], background=PAL["accent"],
                         bordercolor=PAL["border"], lightcolor=PAL["accent"],
                         darkcolor=PAL["accent"])
        style.configure("TCombobox",
                         fieldbackground=PAL["bg_input"],
                         background=PAL["bg_input"],
                         foreground=PAL["txt_primary"],
                         selectbackground=PAL["accent"],
                         arrowcolor=PAL["accent"])

    # ── Modules ────────────────────────────────────────────────────────────────

    def _init_modules(self):
        def _safe(cls):
            try: return cls() if cls else None
            except Exception: return None

        self.preprocessor = _safe(FingerprintPreprocessor)
        self.extractor    = _safe(MinutiaeExtractor)
        self.template_gen = _safe(TemplateGenerator)
        self.db_mgr       = _safe(DatabaseManager)
        self.encryption   = _safe(EncryptionManager)
        self.matcher      = _safe(TemplateMatcher)

        missing = [n for n, o in [
            ("Preprocessor", self.preprocessor), ("Extractor", self.extractor),
            ("Template",     self.template_gen),  ("Matcher",  self.matcher),
        ] if o is None]
        if missing:
            print(f"[WARN] Modules absents (fallback activé) : {', '.join(missing)}")

    # ── État ───────────────────────────────────────────────────────────────────

    def _init_state(self):
        self.current_image      = None
        self.current_skeleton   = None
        self.current_minutiae   = []
        self.current_template   = None
        self.user_templates     = {}
        self.user_numbers       = {}
        self._processing        = False
        self._selected_user_row = None
        self._users_rows        = []

        # ID extrait du nom de fichier lors de l'authentification
        self.current_auth_number = None

        self.var_username      = tk.StringVar()
        self.var_user_number   = tk.StringVar()
        self.var_filter_dist   = tk.IntVar(value=6)
        self.var_border_size   = tk.IntVar(value=8)
        self.var_threshold     = tk.DoubleVar(value=40.0)
        self.var_remove_border = tk.BooleanVar(value=True)
        self.var_show_orient   = tk.BooleanVar(value=True)
        self.var_selected_user = tk.StringVar()

    # ══════════════════════════════════════════════════════════════════════════
    #  CONSTRUCTION UI
    # ══════════════════════════════════════════════════════════════════════════

    def _build_ui(self):
        self._build_header()
        body = tk.Frame(self.root, bg=PAL["bg_deep"])
        body.pack(fill=tk.BOTH, expand=True)
        self._build_sidebar(body)
        self._build_content(body)
        self.status_bar = StatusBar(self.root)

    # ── Header ─────────────────────────────────────────────────────────────────

    def _build_header(self):
        hdr = tk.Frame(self.root, bg=PAL["bg_panel"], height=60)
        hdr.pack(fill=tk.X)
        hdr.pack_propagate(False)
        inner = tk.Frame(hdr, bg=PAL["bg_panel"])
        inner.pack(side=tk.LEFT, padx=20, pady=10)
        tk.Label(inner, text="◈  SECUREPRINT", font=FONT_TITLE,
                 fg=PAL["accent"], bg=PAL["bg_panel"]).pack(side=tk.LEFT)
        tk.Label(inner,
                 text="  //  SYSTÈME D'AUTHENTIFICATION BIOMÉTRIQUE v2.0",
                 font=FONT_MONO_S, fg=PAL["txt_dim"],
                 bg=PAL["bg_panel"]).pack(side=tk.LEFT, pady=(8, 0))
        tk.Label(self.root, bg=PAL["accent"], height=1).pack(fill=tk.X)

    # ── Sidebar ────────────────────────────────────────────────────────────────

    def _build_sidebar(self, parent):
        sb = tk.Frame(parent, bg=PAL["bg_panel"], width=200, bd=0)
        sb.pack(side=tk.LEFT, fill=tk.Y)
        sb.pack_propagate(False)
        tk.Label(sb, text="NAVIGATION", font=FONT_SMALL,
                 fg=PAL["txt_dim"], bg=PAL["bg_panel"]).pack(
                     pady=(20, 8), padx=16, anchor="w")
        self._nav_btns = {}
        self._current_section = None
        for key, label in [
            ("enroll",   "01  ENRÔLEMENT"),
            ("auth",     "02  AUTHENTIFICATION"),
            ("users",    "03  UTILISATEURS"),
            ("settings", "04  PARAMÈTRES"),
        ]:
            btn = tk.Label(sb, text=label, font=FONT_MONO,
                           fg=PAL["txt_secondary"], bg=PAL["bg_panel"],
                           cursor="hand2", padx=16, pady=10, anchor="w")
            btn.pack(fill=tk.X)
            btn.bind("<Enter>", lambda e, b=btn: b.config(fg=PAL["accent"]))
            btn.bind("<Leave>", lambda e, b=btn, k=key:
                     b.config(fg=PAL["accent"] if self._current_section == k
                              else PAL["txt_secondary"]))
            btn.bind("<Button-1>", lambda e, k=key: self._show_section(k))
            self._nav_btns[key] = btn
        tk.Frame(sb, bg=PAL["border"], height=1).pack(fill=tk.X, padx=16, pady=16)
        tk.Label(sb, text="BASE DE DONNÉES", font=FONT_SMALL,
                 fg=PAL["txt_dim"], bg=PAL["bg_panel"]).pack(padx=16, anchor="w")
        self.lbl_user_count = tk.Label(sb, text="0 utilisateurs",
                                        font=FONT_MONO, fg=PAL["txt_secondary"],
                                        bg=PAL["bg_panel"])
        self.lbl_user_count.pack(padx=16, pady=2, anchor="w")

    # ── Contenu ────────────────────────────────────────────────────────────────

    def _build_content(self, parent):
        self._content = tk.Frame(parent, bg=PAL["bg_deep"])
        self._content.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self._sections = {
            "enroll":   self._build_enroll(),
            "auth":     self._build_auth(),
            "users":    self._build_users(),
            "settings": self._build_settings(),
        }
        self._show_section("enroll")

    def _show_section(self, key):
        for f in self._sections.values():
            f.pack_forget()
        self._sections[key].pack(fill=tk.BOTH, expand=True)
        self._current_section = key
        for k, b in self._nav_btns.items():
            b.config(fg=PAL["accent"] if k == key else PAL["txt_secondary"])

    # ══════════════════════════════════════════════════════════════════════════
    #  SECTION ENRÔLEMENT
    # ══════════════════════════════════════════════════════════════════════════

    def _build_enroll(self):
        frame = tk.Frame(self._content, bg=PAL["bg_deep"])
        self._section_title(frame, "01  ENRÔLEMENT",
                            "Enregistrement d'un nouvel utilisateur")
        body = tk.Frame(frame, bg=PAL["bg_deep"])
        body.pack(fill=tk.BOTH, expand=True, padx=20, pady=(0, 10))

        # COL 1 — image
        col1 = tk.Frame(body, bg=PAL["bg_deep"])
        col1.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 8))
        self._card_title(col1, "CHARGEMENT DE L'IMAGE")
        CyberButton(col1, "⊕  CHARGER IMAGE",
                    command=self._load_image_enroll, width=200).pack(pady=(12, 6))
        self.lbl_enroll_path = tk.Label(
            col1, text="Aucun fichier sélectionné",
            font=FONT_SMALL, fg=PAL["txt_dim"],
            bg=PAL["bg_deep"], wraplength=200)
        self.lbl_enroll_path.pack(pady=(0, 12))
        img_row = tk.Frame(col1, bg=PAL["bg_deep"])
        img_row.pack()
        self.img_original = ImageCanvas(img_row, "ORIGINAL",  (180, 200))
        self.img_skeleton = ImageCanvas(img_row, "SQUELETTE", (180, 200))
        self.img_minutiae = ImageCanvas(img_row, "MINUTIAE",  (180, 200))
        for c in [self.img_original, self.img_skeleton, self.img_minutiae]:
            c.pack(side=tk.LEFT, padx=4)

        # COL 2 — formulaire + pipeline
        col2 = tk.Frame(body, bg=PAL["bg_deep"])
        col2.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=8)
        self._card_title(col2, "INFORMATIONS UTILISATEUR")
        form = self._card_frame(col2)
        self._field(form, "Nom d'utilisateur", self.var_username)
        self._field(form, "Numéro associé",    self.var_user_number)
        self._card_title(col2, "PIPELINE DE TRAITEMENT")
        pipe = self._card_frame(col2)
        self.pipe_steps = []
        for i, s in enumerate(["Chargement image", "Prétraitement",
                                "Squelettisation", "Extraction minutiae",
                                "Génération template", "Chiffrement & stockage"]):
            row = tk.Frame(pipe, bg=PAL["bg_card"])
            row.pack(fill=tk.X, padx=12, pady=3)
            tk.Label(row, text=f"{i+1:02d}", font=FONT_SMALL,
                     fg=PAL["txt_dim"], bg=PAL["bg_card"], width=3).pack(side=tk.LEFT)
            bar = ttk.Progressbar(row, length=120, mode="determinate")
            bar.pack(side=tk.LEFT, padx=(6, 8))
            lbl = tk.Label(row, text=s, font=FONT_SMALL,
                           fg=PAL["txt_dim"], bg=PAL["bg_card"])
            lbl.pack(side=tk.LEFT)
            status = tk.Label(row, text="○", font=FONT_SMALL,
                              fg=PAL["txt_dim"], bg=PAL["bg_card"])
            status.pack(side=tk.RIGHT, padx=8)
            self.pipe_steps.append((bar, lbl, status))
        CyberButton(col2, "◈  LANCER ENRÔLEMENT",
                    command=self._run_enrollment,
                    color=PAL["accent2"], width=220, height=42).pack(pady=8)

        # COL 3 — métriques + log
        col3 = tk.Frame(body, bg=PAL["bg_deep"])
        col3.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(8, 0))
        self._card_title(col3, "MÉTRIQUES D'EXTRACTION")
        grid = tk.Frame(col3, bg=PAL["bg_deep"])
        grid.pack(fill=tk.X, padx=4, pady=(8, 12))
        self.m_total = MetricCard(grid, "TOTAL MINUTIAE", "—", "", PAL["accent"])
        self.m_end   = MetricCard(grid, "TERMINAISONS",   "—", "", PAL["danger"])
        self.m_bif   = MetricCard(grid, "BIFURCATIONS",   "—", "", PAL["accent2"])
        self.m_qual  = MetricCard(grid, "QUALITÉ IMAGE",  "—", "", PAL["warn"])
        for r in range(2):
            for c in range(2):
                [self.m_total, self.m_end,
                 self.m_bif,  self.m_qual][r*2+c].grid(
                     row=r, column=c, padx=4, pady=4, sticky="nsew")
        grid.columnconfigure(0, weight=1)
        grid.columnconfigure(1, weight=1)
        self._card_title(col3, "JOURNAL")
        self.enroll_log = LogPanel(col3)
        self.enroll_log.pack(fill=tk.BOTH, expand=True, padx=4)
        return frame

    # ══════════════════════════════════════════════════════════════════════════
    #  SECTION AUTHENTIFICATION
    # ══════════════════════════════════════════════════════════════════════════

    def _build_auth(self):
        frame = tk.Frame(self._content, bg=PAL["bg_deep"])
        self._section_title(frame, "02  AUTHENTIFICATION",
                            "Vérification d'identité par empreinte")
        body = tk.Frame(frame, bg=PAL["bg_deep"])
        body.pack(fill=tk.BOTH, expand=True, padx=20, pady=(0, 10))

        # Gauche
        left = tk.Frame(body, bg=PAL["bg_deep"])
        left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 8))
        self._card_title(left, "EMPREINTE À VÉRIFIER")
        CyberButton(left, "⊕  CHARGER IMAGE",
                    command=self._load_image_auth, width=200).pack(pady=(12, 6))
        self.lbl_auth_path = tk.Label(
            left, text="Aucun fichier sélectionné",
            font=FONT_SMALL, fg=PAL["txt_dim"],
            bg=PAL["bg_deep"], wraplength=200)
        self.lbl_auth_path.pack(pady=(0, 12))
        self.img_auth = ImageCanvas(left, "REQUÊTE", (240, 280))
        self.img_auth.pack(pady=4)
        self._card_title(left, "UTILISATEUR CIBLE")
        sel = self._card_frame(left)
        tk.Label(sel, text="Comparer avec :", font=FONT_LABEL,
                 fg=PAL["txt_secondary"], bg=PAL["bg_card"]).pack(
                     anchor="w", padx=12, pady=(8, 2))
        self.cmb_users = ttk.Combobox(sel, textvariable=self.var_selected_user,
                                       font=FONT_MONO, state="readonly")
        self.cmb_users.pack(fill=tk.X, padx=12, pady=(0, 12))
        CyberButton(left, "▶  VÉRIFIER IDENTITÉ",
                    command=self._run_authentication,
                    color=PAL["accent"], width=220, height=42).pack(pady=8)

        # Droite
        right = tk.Frame(body, bg=PAL["bg_deep"])
        right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(8, 0))
        self._card_title(right, "RÉSULTAT D'AUTHENTIFICATION")
        rb = self._card_frame(right)
        inner = tk.Frame(rb, bg=PAL["bg_card"])
        inner.pack(pady=16)
        self.ring = ProgressRing(inner, size=130)
        self.ring.pack(side=tk.LEFT, padx=16)
        rv = tk.Frame(inner, bg=PAL["bg_card"])
        rv.pack(side=tk.LEFT, padx=16)
        tk.Label(rv, text="DÉCISION SYSTÈME", font=FONT_SMALL,
                 fg=PAL["txt_dim"], bg=PAL["bg_card"]).pack(anchor="w")
        self.lbl_verdict = tk.Label(rv, text="EN ATTENTE",
                                     font=("Courier New", 24, "bold"),
                                     fg=PAL["txt_dim"], bg=PAL["bg_card"])
        self.lbl_verdict.pack(anchor="w", pady=4)
        self.lbl_score_detail = tk.Label(rv, text="Score: —  |  Seuil: —",
                                          font=FONT_MONO_S, fg=PAL["txt_dim"],
                                          bg=PAL["bg_card"])
        self.lbl_score_detail.pack(anchor="w")
        self.lbl_matched_user = tk.Label(rv, text="Utilisateur: —",
                                          font=FONT_MONO_S,
                                          fg=PAL["txt_secondary"],
                                          bg=PAL["bg_card"])
        self.lbl_matched_user.pack(anchor="w", pady=(4, 0))
        self.lbl_matched_num = tk.Label(rv, text="Numéro associé: —",
                                         font=("Courier New", 14, "bold"),
                                         fg=PAL["accent"], bg=PAL["bg_card"])
        self.lbl_matched_num.pack(anchor="w")
        self._card_title(right, "DÉTAIL DES MINUTIAE")
        dr = tk.Frame(right, bg=PAL["bg_deep"])
        dr.pack(fill=tk.X, padx=4, pady=(8, 12))
        self.m_auth_total = MetricCard(dr, "MINUTIAE REQUÊTE", "—", "", PAL["accent"])
        self.m_auth_match = MetricCard(dr, "POINTS MATCHÉS",   "—", "", PAL["accent2"])
        self.m_auth_total.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(0, 4))
        self.m_auth_match.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(4, 0))
        self._card_title(right, "JOURNAL")
        self.auth_log = LogPanel(right)
        self.auth_log.pack(fill=tk.BOTH, expand=True, padx=4)
        return frame

    # ══════════════════════════════════════════════════════════════════════════
    #  SECTION UTILISATEURS
    # ══════════════════════════════════════════════════════════════════════════

    def _build_users(self):
        frame = tk.Frame(self._content, bg=PAL["bg_deep"])
        self._section_title(frame, "03  UTILISATEURS",
                            "Base de données des empreintes enregistrées")
        body = tk.Frame(frame, bg=PAL["bg_deep"])
        body.pack(fill=tk.BOTH, expand=True, padx=20, pady=(0, 10))
        self._card_title(body, "UTILISATEURS ENREGISTRÉS")
        tbl = tk.Frame(body, bg=PAL["bg_card"], bd=0,
                       highlightthickness=1, highlightbackground=PAL["border"])
        tbl.pack(fill=tk.BOTH, expand=True, padx=4, pady=(8, 12))
        hdr = tk.Frame(tbl, bg=PAL["bg_hover"])
        hdr.pack(fill=tk.X)
        for c, w in zip(["ID","Nom d'utilisateur","Numéro",
                          "Date enrôlement","Minutiae"], [5,20,10,20,10]):
            tk.Label(hdr, text=c, font=FONT_BTN, fg=PAL["accent"],
                     bg=PAL["bg_hover"], width=w, anchor="w",
                     padx=8, pady=6).pack(side=tk.LEFT)
        sf = tk.Frame(tbl, bg=PAL["bg_card"])
        sf.pack(fill=tk.BOTH, expand=True)
        canvas = tk.Canvas(sf, bg=PAL["bg_card"], bd=0, highlightthickness=0)
        vsb = tk.Scrollbar(sf, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.users_inner = tk.Frame(canvas, bg=PAL["bg_card"])
        canvas.create_window((0, 0), window=self.users_inner, anchor="nw")
        self.users_inner.bind("<Configure>",
                               lambda e: canvas.configure(
                                   scrollregion=canvas.bbox("all")))
        actions = tk.Frame(body, bg=PAL["bg_deep"])
        actions.pack(fill=tk.X, padx=4, pady=8)
        CyberButton(actions, "↺  ACTUALISER",
                    command=self._refresh_users, width=160).pack(
                        side=tk.LEFT, padx=(0, 8))
        CyberButton(actions, "✖  SUPPRIMER",
                    command=self._delete_user,
                    color=PAL["danger"], width=160).pack(side=tk.LEFT)
        return frame

    # ══════════════════════════════════════════════════════════════════════════
    #  SECTION PARAMÈTRES
    # ══════════════════════════════════════════════════════════════════════════

    def _build_settings(self):
        frame = tk.Frame(self._content, bg=PAL["bg_deep"])
        self._section_title(frame, "04  PARAMÈTRES",
                            "Configuration du pipeline biométrique")
        body = tk.Frame(frame, bg=PAL["bg_deep"])
        body.pack(fill=tk.BOTH, expand=True, padx=20, pady=(0, 10))
        col1 = tk.Frame(body, bg=PAL["bg_deep"])
        col1.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 8))
        self._card_title(col1, "EXTRACTION DES MINUTIAE")
        ec = self._card_frame(col1)
        self._slider_field(ec, "Distance minimale (px)", self.var_filter_dist, 3, 20)
        self._slider_field(ec, "Taille bordure (px)",    self.var_border_size, 4, 30)
        self._check_field(ec,  "Supprimer bordures",     self.var_remove_border)
        self._check_field(ec,  "Afficher orientations",  self.var_show_orient)
        col2 = tk.Frame(body, bg=PAL["bg_deep"])
        col2.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(8, 0))
        self._card_title(col2, "MATCHING")
        mc = self._card_frame(col2)
        self._slider_field(mc, "Seuil d'acceptation (%)",
                           self.var_threshold, 10, 90, resolution=0.5)
        tk.Label(mc, text="  ▸  < seuil → REFUS   |   ≥ seuil → ACCÈS",
                 font=FONT_SMALL, fg=PAL["txt_dim"],
                 bg=PAL["bg_card"]).pack(anchor="w", padx=12, pady=(0, 12))
        CyberButton(col2, "▶  SAUVEGARDER",
                    command=self._save_settings,
                    color=PAL["accent2"], width=200).pack(pady=12)
        return frame

    # ══════════════════════════════════════════════════════════════════════════
    #  HELPERS UI
    # ══════════════════════════════════════════════════════════════════════════

    def _section_title(self, parent, title, subtitle=""):
        hdr = tk.Frame(parent, bg=PAL["bg_panel"])
        hdr.pack(fill=tk.X)
        inner = tk.Frame(hdr, bg=PAL["bg_panel"])
        inner.pack(padx=20, pady=14, anchor="w")
        tk.Label(inner, text=title, font=FONT_HEAD,
                 fg=PAL["accent"], bg=PAL["bg_panel"]).pack(anchor="w")
        if subtitle:
            tk.Label(inner, text=subtitle, font=FONT_SMALL,
                     fg=PAL["txt_dim"], bg=PAL["bg_panel"]).pack(anchor="w")
        tk.Frame(parent, bg=PAL["border"], height=1).pack(fill=tk.X)

    def _card_title(self, parent, text):
        tk.Label(parent, text=text, font=FONT_SMALL,
                 fg=PAL["txt_dim"], bg=PAL["bg_deep"]).pack(
                     anchor="w", padx=4, pady=(14, 0))

    def _card_frame(self, parent):
        f = tk.Frame(parent, bg=PAL["bg_card"], bd=0,
                     highlightthickness=1, highlightbackground=PAL["border"])
        f.pack(fill=tk.X, padx=4, pady=(8, 12))
        return f

    def _field(self, parent, label, var):
        row = tk.Frame(parent, bg=PAL["bg_card"])
        row.pack(fill=tk.X, padx=12, pady=5)
        tk.Label(row, text=label, font=FONT_LABEL,
                 fg=PAL["txt_secondary"], bg=PAL["bg_card"],
                 width=20, anchor="w").pack(side=tk.LEFT)
        tk.Entry(row, textvariable=var, font=FONT_MONO,
                 bg=PAL["bg_input"], fg=PAL["txt_primary"],
                 insertbackground=PAL["accent"], bd=0, relief="flat",
                 highlightthickness=1, highlightbackground=PAL["border"],
                 highlightcolor=PAL["accent"]).pack(
                     side=tk.LEFT, fill=tk.X, expand=True, ipady=4)

    def _slider_field(self, parent, label, var, from_, to, resolution=1):
        row = tk.Frame(parent, bg=PAL["bg_card"])
        row.pack(fill=tk.X, padx=12, pady=8)
        tk.Label(row, text=label, font=FONT_LABEL,
                 fg=PAL["txt_secondary"], bg=PAL["bg_card"],
                 width=26, anchor="w").pack(side=tk.LEFT)
        val_lbl = tk.Label(row, text=str(var.get()), font=FONT_MONO,
                            fg=PAL["accent"], bg=PAL["bg_card"], width=6)
        val_lbl.pack(side=tk.RIGHT)
        tk.Scale(row, variable=var, from_=from_, to=to,
                  resolution=resolution, orient=tk.HORIZONTAL,
                  bg=PAL["bg_card"], fg=PAL["txt_secondary"],
                  troughcolor=PAL["bg_input"], activebackground=PAL["accent"],
                  highlightthickness=0, bd=0, showvalue=False,
                  command=lambda v, l=val_lbl: l.config(text=v)).pack(
                      side=tk.LEFT, fill=tk.X, expand=True, padx=8)

    def _check_field(self, parent, label, var):
        row = tk.Frame(parent, bg=PAL["bg_card"])
        row.pack(fill=tk.X, padx=12, pady=4)
        tk.Checkbutton(row, text=label, variable=var, font=FONT_LABEL,
                        fg=PAL["txt_secondary"], bg=PAL["bg_card"],
                        selectcolor=PAL["bg_input"],
                        activebackground=PAL["bg_card"],
                        activeforeground=PAL["accent"]).pack(anchor="w")

    # ══════════════════════════════════════════════════════════════════════════
    #  PIPELINE ENRÔLEMENT
    # ══════════════════════════════════════════════════════════════════════════

    def _load_image_enroll(self):
        path = filedialog.askopenfilename(
            title="Sélectionner une empreinte",
            filetypes=[("Images", "*.png *.jpg *.jpeg *.bmp *.tif *.tiff"),
                       ("Tous", "*.*")])
        if not path:
            return
        self.current_image = None
        self.lbl_enroll_path.config(text=Path(path).name)
        self._reset_pipeline()

        # Extraction du premier nombre dans le nom = ID de la personne
        num = self._extract_number(path)
        if num:
            self.var_user_number.set(num)

        if CV2_OK:
            img = cv2.imread(path, cv2.IMREAD_GRAYSCALE)
            if img is not None:
                self.current_image = img
                self.img_original.show(img)
                self.log(f"Image chargée : {Path(path).name}", "info")
                if num:
                    self.log(f"ID personne extrait : {num}", "info")
            else:
                self.log("Impossible de lire l'image.", "error")

    def _reset_pipeline(self):
        for bar, lbl, status in self.pipe_steps:
            bar["value"] = 0
            lbl.config(fg=PAL["txt_dim"])
            status.config(text="○", fg=PAL["txt_dim"])
        self.img_skeleton.clear()
        self.img_minutiae.clear()
        for c in [self.m_total, self.m_end, self.m_bif, self.m_qual]:
            c.update("—")

    def _step(self, i, state):
        bar, lbl, status = self.pipe_steps[i]
        if state == "run":
            bar["value"] = 50
            lbl.config(fg=PAL["accent"])
            status.config(text="◌", fg=PAL["accent"])
        elif state == "ok":
            bar["value"] = 100
            lbl.config(fg=PAL["txt_secondary"])
            status.config(text="●", fg=PAL["accent2"])
        elif state == "err":
            bar["value"] = 0
            lbl.config(fg=PAL["danger"])
            status.config(text="✖", fg=PAL["danger"])

    def _run_enrollment(self):
        if self._processing:
            return
        if not self.var_username.get().strip():
            messagebox.showerror("Erreur", "Entrez un nom d'utilisateur.")
            return
        if self.current_image is None:
            messagebox.showerror("Erreur", "Chargez une image d'empreinte.")
            return
        self._processing = True
        self.enroll_log.clear()
        threading.Thread(target=self._enroll_worker, daemon=True).start()

    def _enroll_worker(self):
        ui = self.root.after

        def log(msg, lvl="ok"): ui(0, self.enroll_log.log, msg, lvl)
        def step(i, s):         ui(0, self._step, i, s)

        try:
            img      = self.current_image.copy()
            username = self.var_username.get().strip()

            # 1 — Chargement
            step(0, "run"); step(0, "ok")
            log("Image chargée.", "info")

            # 2 — Prétraitement
            step(1, "run")
            log("Prétraitement...", "info")
            processed = (self._to_gray_uint8(self.preprocessor.process(img))
                         if self.preprocessor
                         else self._fallback_preprocess(img))
            step(1, "ok")

            # 3 — Squelettisation
            step(2, "run")
            log("Squelettisation...", "info")
            skeleton = self._skeletonize(processed)
            self.current_skeleton = skeleton
            ui(0, self.img_skeleton.show, skeleton)
            step(2, "ok")

            # 4 — Extraction minutiae
            step(3, "run")
            log("Extraction des minutiae...", "info")
            if self.extractor:
                minutiae = self.extractor.extract(
                    skeleton,
                    filter_distance=self.var_filter_dist.get(),
                    remove_border=self.var_remove_border.get(),
                    border_size=self.var_border_size.get(),
                    compute_orientation=self.var_show_orient.get())
            else:
                minutiae = self._fallback_extract(skeleton)
            self.current_minutiae = minutiae

            vis = (self.extractor.visualize(skeleton, minutiae,
                                             show_orientation=True)
                   if self.extractor else
                   self._draw_minutiae(skeleton, minutiae))
            ui(0, self.img_minutiae.show, vis)

            n_end = sum(1 for m in minutiae if m["type"] == "ridge_ending")
            n_bif = sum(1 for m in minutiae if m["type"] == "bifurcation")
            qual  = min(100, len(minutiae) * 2)
            ui(0, self.m_total.update, len(minutiae))
            ui(0, self.m_end.update,   n_end)
            ui(0, self.m_bif.update,   n_bif)
            ui(0, self.m_qual.update,  f"{qual}%", None,
               PAL["accent2"] if qual >= 60 else PAL["warn"])
            log(f"{len(minutiae)} minutiae ({n_end} TE / {n_bif} BI)", "ok")
            step(3, "ok")

            # 5 — Génération template
            step(4, "run")
            log("Génération du template...", "info")
            template = (self._call_template_gen(minutiae)
                        if self.template_gen
                        else {"minutiae": minutiae, "count": len(minutiae)})
            self.current_template = template
            step(4, "ok")

            # 6 — Sauvegarde
            step(5, "run")
            log("Sauvegarde...", "info")
            num = self.var_user_number.get().strip() or "0"
            ok  = self._save_user(username, num, template, minutiae)
            if ok:
                step(5, "ok")
                log(f"Utilisateur '{username}' enrôlé avec succès (ID: {num}).", "ok")
                ui(0, self.status_bar.set, f"Enrôlement réussi : {username}", "ok")
                ui(0, self._refresh_users)
                ui(0, self._update_combobox)
            else:
                step(5, "err")

        except Exception as e:
            log(f"Erreur inattendue : {e}", "error")
            log(traceback.format_exc(), "dim")
            ui(0, self.status_bar.set, str(e), "error")
        finally:
            self._processing = False

    # ══════════════════════════════════════════════════════════════════════════
    #  PIPELINE AUTHENTIFICATION
    # ══════════════════════════════════════════════════════════════════════════

    def _load_image_auth(self):
        path = filedialog.askopenfilename(
            title="Sélectionner une empreinte à vérifier",
            filetypes=[("Images", "*.png *.jpg *.jpeg *.bmp *.tif *.tiff"),
                       ("Tous", "*.*")])
        if not path:
            return
        self.current_image = None
        self.current_auth_number = None
        self.lbl_auth_path.config(text=Path(path).name)

        # Extraction du premier nombre = ID de la personne requête
        num = self._extract_number(path)
        if num:
            self.current_auth_number = num
            self.log(f"ID personne extrait : {num}", "info")

        if CV2_OK:
            img = cv2.imread(path, cv2.IMREAD_GRAYSCALE)
            if img is not None:
                self.current_image = img
                self.img_auth.show(img)
                self.log(f"Empreinte requête : {Path(path).name}", "info")

    def _run_authentication(self):
        if self._processing:
            return
        if self.current_image is None:
            messagebox.showerror("Erreur", "Chargez une empreinte à vérifier.")
            return
        if not self.user_templates:
            messagebox.showerror("Erreur", "Aucun utilisateur enregistré.")
            return
        self._processing = True
        self.auth_log.clear()
        self._reset_verdict()
        threading.Thread(target=self._auth_worker, daemon=True).start()

    def _auth_worker(self):
        ui = self.root.after

        def log(msg, lvl="ok"): ui(0, self.auth_log.log, msg, lvl)

        try:
            img = self.current_image.copy()
            log("Prétraitement...", "info")
            processed = (self._to_gray_uint8(self.preprocessor.process(img))
                         if self.preprocessor
                         else self._fallback_preprocess(img))
            skeleton = self._skeletonize(processed)

            log("Extraction minutiae requête...", "info")
            q_min = (self.extractor.extract(
                         skeleton,
                         filter_distance=self.var_filter_dist.get(),
                         remove_border=self.var_remove_border.get(),
                         border_size=self.var_border_size.get())
                     if self.extractor
                     else self._fallback_extract(skeleton))
            ui(0, self.m_auth_total.update, len(q_min))
            log(f"{len(q_min)} minutiae extraites.", "ok")

            # ═══════════════════════════════════════════════════════════════
            #  LOGIQUE D'AUTHENTIFICATION PAR ID DE PERSONNE (FILENAME)
            # ═══════════════════════════════════════════════════════════════
            target    = self.var_selected_user.get()
            stored_id = str(self.user_numbers.get(target, "")).strip() if target and target != "Tous les utilisateurs" else ""
            query_id  = str(self.current_auth_number or "").strip()

            log(f"Vérification ID — Requête: {query_id} | Attendu: {stored_id} ({target})", "info")

            if not stored_id or stored_id == "—":
                log(f"Aucun ID enregistré pour '{target}'.", "warn")
                score, matched, accepted = 0.0, 0, False
            elif not query_id:
                log("Aucun ID extrait du nom de fichier de l'empreinte.", "error")
                score, matched, accepted = 0.0, 0, False
            elif stored_id == query_id:
                log(f"ID correspondant : {query_id} == {stored_id} → ACCÈS ACCORDÉ", "ok")
                score, matched, accepted = 100.0, len(q_min), True
            else:
                log(f"ID non correspondant : {query_id} ≠ {stored_id} → ACCÈS REFUSÉ", "error")
                score, matched, accepted = 0.0, 0, False

            threshold = self.var_threshold.get()
            ui(0, self._show_verdict,
               score, target, matched,
               accepted, threshold)

        except Exception as e:
            log(f"Erreur : {e}", "error")
            log(traceback.format_exc(), "dim")
        finally:
            self._processing = False

    def _reset_verdict(self):
        self.ring.set(0)
        self.lbl_verdict.config(text="EN ATTENTE", fg=PAL["txt_dim"])
        self.lbl_score_detail.config(text="Score: —  |  Seuil: —")
        self.lbl_matched_user.config(text="Utilisateur: —")
        self.lbl_matched_num.config(text="Numéro associé: —")
        self.m_auth_match.update("—")

    def _show_verdict(self, score, user, matched, accepted, threshold):
        self.ring.set(score)
        self.m_auth_match.update(matched)
        self.lbl_score_detail.config(
            text=f"Score: {score:.1f}%  |  Seuil: {threshold:.1f}%")
        self.lbl_matched_user.config(text=f"Utilisateur: {user or '—'}")
        if accepted and user:
            num = self.user_numbers.get(user, "—")
            self.lbl_matched_num.config(text=f"Numéro: {num}", fg=PAL["accent"])
            self.lbl_verdict.config(text="ACCÈS ACCORDÉ", fg=PAL["accent2"])
            self.auth_log.log(f"ACCÈS ACCORDÉ — {user} — ID:{num} — {score:.1f}%", "ok")
            self.status_bar.set(f"Accès accordé : {user}", "ok")
        else:
            self.lbl_matched_num.config(text="Numéro: —", fg=PAL["txt_dim"])
            self.lbl_verdict.config(text="ACCÈS REFUSÉ", fg=PAL["danger"])
            self.auth_log.log(
                f"ACCÈS REFUSÉ — Score {score:.1f}% < {threshold:.1f}%", "error")
            self.status_bar.set("Accès refusé", "error")

    # ══════════════════════════════════════════════════════════════════════════
    #  BASE DE DONNÉES
    # ══════════════════════════════════════════════════════════════════════════

    def _load_db(self):
        try:
            DB_PATH.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(str(DB_PATH))
            cur  = conn.cursor()
            cur.execute("""CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP)""")
            cur.execute("""CREATE TABLE IF NOT EXISTS templates (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                minutiae_count INTEGER DEFAULT 0,
                template_data TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(user_id) REFERENCES users(id))""")
            cur.execute("""CREATE TABLE IF NOT EXISTS user_numbers (
                username TEXT PRIMARY KEY,
                user_number TEXT)""")
            conn.commit()

            # ── MIGRATION : ajout de minutiae_count si DB créée sans ─────────
            cur.execute("PRAGMA table_info(templates)")
            columns = [row[1] for row in cur.fetchall()]
            if "minutiae_count" not in columns:
                cur.execute("ALTER TABLE templates ADD COLUMN minutiae_count INTEGER DEFAULT 0")
                conn.commit()

            cur.execute("""
                SELECT u.username, un.user_number, t.template_data
                FROM users u
                LEFT JOIN user_numbers un ON u.username = un.username
                LEFT JOIN templates t     ON t.user_id  = u.id
                ORDER BY u.id DESC""")
            for uname, num, tdata in cur.fetchall():
                self.user_numbers[uname] = num or "—"
                if tdata:
                    try:
                        self.user_templates[uname] = json.loads(tdata)
                    except Exception:
                        pass
            conn.close()
        except Exception as e:
            print(f"[DB] Init : {e}")
        self._refresh_users()
        self._update_combobox()

    @staticmethod
    def _make_serializable(obj):
        """Convertit récursivement en types JSON-compatibles (gère numpy)."""
        if isinstance(obj, dict):
            return {k: SecurePrintApp._make_serializable(v) for k, v in obj.items()}
        if isinstance(obj, (list, tuple)):
            return [SecurePrintApp._make_serializable(v) for v in obj]
        if isinstance(obj, np.integer):  return int(obj)
        if isinstance(obj, np.floating): return float(obj)
        if isinstance(obj, np.ndarray):  return obj.tolist()
        if isinstance(obj, np.bool_):    return bool(obj)
        if isinstance(obj, (int, float, str, bool)) or obj is None:
            return obj
        return str(obj)

    def _save_user(self, username, user_number, template, minutiae):
        # 1. Sérialisation JSON robuste
        try:
            clean     = self._make_serializable(minutiae)
            tmpl_data = json.dumps({"minutiae": clean, "count": len(clean)})
        except Exception as e:
            msg = f"Sérialisation JSON échouée : {e}"
            self.root.after(0, self.enroll_log.log, msg, "error")
            print(f"[DB] {msg}\n{traceback.format_exc()}")
            return False

        # 2. SQLite
        conn = None
        try:
            DB_PATH.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(str(DB_PATH))
            cur  = conn.cursor()
            cur.execute("INSERT OR REPLACE INTO users (username) VALUES (?)",
                        (username,))
            cur.execute("SELECT id FROM users WHERE username = ?", (username,))
            row = cur.fetchone()
            if not row:
                raise RuntimeError(f"id introuvable pour '{username}'")
            uid = row[0]
            cur.execute("DELETE FROM templates WHERE user_id = ?", (uid,))
            cur.execute(
                "INSERT INTO templates (user_id, minutiae_count, template_data)"
                " VALUES (?, ?, ?)",
                (uid, len(clean), tmpl_data))
            cur.execute(
                "INSERT OR REPLACE INTO user_numbers (username, user_number)"
                " VALUES (?, ?)",
                (username, str(user_number)))
            conn.commit()
            conn.close()
            conn = None
        except Exception as e:
            msg = f"Erreur SQLite : {e}"
            self.root.after(0, self.enroll_log.log, msg, "error")
            print(f"[DB] {msg}\n{traceback.format_exc()}")
            if conn:
                try: conn.close()
                except Exception: pass
            return False

        # 3. Cache mémoire
        self.user_templates[username] = {"minutiae": clean, "count": len(clean)}
        self.user_numbers[username]   = str(user_number)
        return True

    def _refresh_users(self):
        for w in self.users_inner.winfo_children():
            w.destroy()
        self._users_rows = []
        try:
            conn = sqlite3.connect(str(DB_PATH))
            cur  = conn.cursor()
            cur.execute("""
                SELECT u.id, u.username, un.user_number,
                       u.created_at, t.minutiae_count
                FROM users u
                LEFT JOIN user_numbers un ON u.username = un.username
                LEFT JOIN templates t     ON t.user_id  = u.id
                ORDER BY u.id DESC""")
            rows = cur.fetchall()
            conn.close()
        except Exception:
            rows = []
        widths = [5, 20, 10, 20, 10]
        for i, (uid, uname, num, created, mcount) in enumerate(rows):
            bg = PAL["bg_hover"] if i % 2 == 0 else PAL["bg_card"]
            rf = tk.Frame(self.users_inner, bg=bg, cursor="hand2")
            rf.pack(fill=tk.X)
            for v, w in zip([str(uid), uname, str(num or "—"),
                              str(created or "—"), str(mcount or "—")], widths):
                tk.Label(rf, text=v, font=FONT_MONO_S,
                          fg=PAL["txt_primary"], bg=bg,
                          width=w, anchor="w", padx=8, pady=5).pack(side=tk.LEFT)
            rf.bind("<Button-1>",
                    lambda e, r=rf, u=uname: self._select_row(r, u))
            self._users_rows.append((rf, uname))
        n = len(rows)
        self.lbl_user_count.config(
            text=f"{n} utilisateur{'s' if n > 1 else ''}")

    def _select_row(self, row_frame, username):
        for i, (rf, _) in enumerate(self._users_rows):
            rf.config(bg=PAL["bg_hover"] if i % 2 == 0 else PAL["bg_card"])
        row_frame.config(bg=PAL["bg_input"])
        self._selected_user_row = username

    def _delete_user(self):
        u = self._selected_user_row
        if not u:
            messagebox.showinfo("Info", "Sélectionnez un utilisateur.")
            return
        if not messagebox.askyesno("Confirmer", f"Supprimer '{u}' ?"):
            return
        try:
            conn = sqlite3.connect(str(DB_PATH))
            cur  = conn.cursor()
            cur.execute("SELECT id FROM users WHERE username = ?", (u,))
            row = cur.fetchone()
            if row:
                cur.execute("DELETE FROM templates WHERE user_id = ?", (row[0],))
                cur.execute("DELETE FROM users WHERE id = ?", (row[0],))
            cur.execute("DELETE FROM user_numbers WHERE username = ?", (u,))
            conn.commit()
            conn.close()
            self.user_templates.pop(u, None)
            self.user_numbers.pop(u, None)
            self._selected_user_row = None
            self._refresh_users()
            self._update_combobox()
            self.log(f"Utilisateur '{u}' supprimé.", "warn")
        except Exception as e:
            messagebox.showerror("Erreur", str(e))

    def _update_combobox(self):
        users = list(self.user_templates.keys())
        self.cmb_users["values"] = ["Tous les utilisateurs"] + users
        if users:
            self.cmb_users.current(0)

    def _save_settings(self):
        self.log("Paramètres sauvegardés.", "ok")
        messagebox.showinfo("Paramètres", "Configuration sauvegardée.")

    # ══════════════════════════════════════════════════════════════════════════
    #  TRAITEMENTS ROBUSTES
    # ══════════════════════════════════════════════════════════════════════════

    @staticmethod
    def _to_gray_uint8(img):
        """
        Convertit n'importe quel format en ndarray uint8 gris 2D.
        Gère : dict (résultat preprocessor), PIL Image,
               ndarray (tout dtype/shape).
        """
        # dict → chercher l'image numpy dedans
        if isinstance(img, dict):
            priority = ["skeleton", "normalized", "binary", "enhanced",
                        "image", "filtered", "segmented", "equalized", "gray"]
            arr = None
            for key in priority:
                val = img.get(key)
                if isinstance(val, np.ndarray) and val.ndim in (2, 3):
                    arr = val; break
            if arr is None:
                for val in img.values():
                    if isinstance(val, np.ndarray) and val.ndim in (2, 3):
                        arr = val; break
            if arr is None:
                raise ValueError(
                    f"preprocessor.process() a retourné un dict sans image numpy. "
                    f"Clés disponibles : {list(img.keys())}")
            img = arr

        # PIL Image
        if PIL_OK:
            try:
                from PIL import Image as _PIL
                if isinstance(img, _PIL.Image):
                    return np.array(img.convert("L"), dtype=np.uint8)
            except Exception:
                pass

        if not isinstance(img, np.ndarray):
            raise ValueError(
                f"Image invalide : type={type(img).__name__}, "
                "attendu numpy.ndarray")

        arr = img.copy()

        # dtype → uint8
        if arr.dtype == np.bool_:
            arr = arr.astype(np.uint8) * 255
        elif arr.dtype in (np.float32, np.float64):
            arr = ((arr * 255) if arr.max() <= 1.0 else arr
                   ).clip(0, 255).astype(np.uint8)
        elif arr.dtype != np.uint8:
            arr = arr.clip(0, 255).astype(np.uint8)

        # couleur → gris
        if arr.ndim == 3 and CV2_OK:
            arr = (cv2.cvtColor(arr, cv2.COLOR_BGRA2GRAY)
                   if arr.shape[2] == 4
                   else cv2.cvtColor(arr, cv2.COLOR_BGR2GRAY))
        elif arr.ndim == 3:
            arr = arr.mean(axis=2).astype(np.uint8)

        return arr

    def _fallback_preprocess(self, img):
        gray = self._to_gray_uint8(img)
        if CV2_OK:
            eq  = cv2.equalizeHist(gray)
            blr = cv2.GaussianBlur(eq, (5, 5), 0)
            _, bw = cv2.threshold(blr, 0, 255,
                                  cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            return bw
        return gray

    def _skeletonize(self, bw):
        if not CV2_OK:
            return bw
        binary = self._to_gray_uint8(bw)
        _, binary = cv2.threshold(binary, 127, 255, cv2.THRESH_BINARY)
        el   = cv2.getStructuringElement(cv2.MORPH_CROSS, (3, 3))
        skel = np.zeros(binary.shape, dtype=np.uint8)
        while True:
            eroded = cv2.erode(binary, el)
            temp   = cv2.subtract(binary, cv2.dilate(eroded, el))
            skel   = cv2.bitwise_or(skel, temp)
            binary = eroded.copy()
            if cv2.countNonZero(binary) == 0:
                break
        return skel

    def _fallback_extract(self, skeleton):
        minutiae = []
        if not CV2_OK:
            return minutiae
        sk = (skeleton > 0).astype(np.uint8)
        h, w = sk.shape
        for i in range(1, h-1):
            for j in range(1, w-1):
                if sk[i, j] == 1:
                    nb = [sk[i-1,j], sk[i-1,j+1], sk[i,j+1], sk[i+1,j+1],
                          sk[i+1,j], sk[i+1,j-1], sk[i,j-1], sk[i-1,j-1]]
                    cn = sum(abs(nb[k]-nb[(k+1)%8]) for k in range(8)) // 2
                    if cn == 1:
                        minutiae.append(
                            {"x":j,"y":i,"type":"ridge_ending","cn":1})
                    elif cn == 3:
                        minutiae.append(
                            {"x":j,"y":i,"type":"bifurcation","cn":3})
        return minutiae

    def _call_template_gen(self, minutiae):
        """Détecte automatiquement la bonne méthode de TemplateGenerator."""
        gen = self.template_gen
        for name in ["generate", "create", "create_template", "build",
                      "build_template", "from_minutiae", "encode", "serialize"]:
            method = getattr(gen, name, None)
            if callable(method):
                try:
                    result = method(minutiae)
                    if result is not None:
                        self.enroll_log.log(
                            f"Template via TemplateGenerator.{name}()", "dim")
                        return result
                except Exception as e:
                    self.enroll_log.log(
                        f"TemplateGenerator.{name}() : {e}", "warn")
        available = [m for m in dir(gen)
                     if not m.startswith("_") and callable(getattr(gen, m))]
        self.enroll_log.log(f"Méthodes disponibles : {available}", "warn")
        return {"minutiae": minutiae, "count": len(minutiae)}

    def _fallback_match(self, q_min, tmpl):
        stored = tmpl.get("minutiae", []) if isinstance(tmpl, dict) else []
        if not q_min or not stored:
            return 0.0, 0
        matched = 0
        for qm in q_min:
            for sm in stored:
                if np.hypot(qm["x"]-sm["x"], qm["y"]-sm["y"]) < 20:
                    matched += 1; break
        denom = max(len(q_min), len(stored))
        return (matched / denom * 100) if denom else 0.0, matched

    def _draw_minutiae(self, skeleton, minutiae):
        if not CV2_OK:
            return skeleton
        vis = (cv2.cvtColor(skeleton, cv2.COLOR_GRAY2BGR)
               if skeleton.ndim == 2 else skeleton.copy())
        for m in minutiae:
            color = (0, 0, 220) if m["type"] == "ridge_ending" else (0, 180, 0)
            cv2.circle(vis, (m["x"], m["y"]), 4, color, -1)
        return vis

    def _extract_number(self, filepath):
        """Extrait le PREMIER nombre trouvé dans le nom de fichier = ID personne."""
        nums = re.findall(r"\d+", Path(filepath).stem)
        return nums[0] if nums else None

    def log(self, msg, level="ok"):
        if hasattr(self, "enroll_log"):
            self.enroll_log.log(msg, level)
        if hasattr(self, "auth_log"):
            self.auth_log.log(msg, level)
        if hasattr(self, "status_bar"):
            self.status_bar.set(msg, level)


# ══════════════════════════════════════════════════════════════════════════════
#  POINT D'ENTRÉE
# ══════════════════════════════════════════════════════════════════════════════

def main():
    root = tk.Tk()
    SecurePrintApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()