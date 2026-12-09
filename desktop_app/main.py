"""Affiliate Alpha Lab Desktop V0.5 — interface gráfica (Tkinter/stdlib).

Uso: pythonw.exe desktop_app/main.py (sem terminal). O atalho da Área de
Trabalho aponta para este arquivo. Toda escrita vai para as funções reais
de commercial_intelligence/affiliate; dados demonstrativos são rotulados.
"""

import io
import os
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

try:
    from .radar_service import RadarService
except ImportError:  # execução como script (pythonw desktop_app/main.py)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from radar_service import RadarService

import tkinter as tk  # noqa: E402
from tkinter import filedialog, messagebox, ttk  # noqa: E402

APP_TITLE = "Affiliate Alpha Lab — Desktop V0.5"
SIDEBAR_BG = "#172638"
ACCENT = "#177e70"
SHORT = {"amazon": "Amazon", "mercadolivre": "Mercado Livre", "shopee": "Shopee",
         "hotmart": "Hotmart", "kiwify": "Kiwify"}

MODULES = [
    ("dashboard", "Painel geral"),
    ("radar", "Affiliate Radar"),
    ("intelligence", "Affiliate Intelligence"),
    ("wan", "WAN Studio"),
    ("pages", "Affiliate Pages"),
    ("distribution", "Affiliate Distribution"),
    ("analytics", "Affiliate Analytics"),
]

PLACEHOLDER_INFO = {
    "intelligence": "Ranking econômico (comissão, conversão, custo de produção), "
                    "apelo audiovisual e seleção Top 5 já existem no núcleo "
                    "(commercial_intelligence). A tela dedicada entra na próxima etapa.",
    "wan": "Produção de vídeos (roteiros, narração, legendas e exportação) já existe "
           "no WAN Studio/Factory. A tela dedicada entra na próxima etapa.",
    "pages": "Páginas comerciais já são geradas pelo núcleo e pela Factory. "
             "A tela dedicada entra na próxima etapa.",
    "distribution": "Manifesto e textos por canal (Shorts, Reels, TikTok, Facebook) "
                    "já são gerados pelo núcleo/Factory. A tela dedicada entra na próxima etapa.",
    "analytics": "Comissões, estornos, custos e ROI já são calculados pelo núcleo "
                 "sobre o SQLite. A tela dedicada entra na próxima etapa.",
}


def brl(cents):
    if cents is None:
        return "—"
    value = cents / 100
    text = f"{value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return "R$ " + text


def num(value):
    return "—" if value is None else str(value)


class App(tk.Tk):
    def __init__(self, service=None):
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("1280x800")
        self.minsize(1024, 640)
        self.configure(bg="#f3f5f8")
        self.service = service or RadarService()
        self._rows = []
        self._sort = {"column": None, "reverse": False}
        self._build_ui()
        self.refresh_all()

    # ------------------------------------------------------------- layout --
    def _build_ui(self):
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except Exception:
            pass
        style.configure("Treeview", rowheight=24, font=("Segoe UI", 10))
        style.configure("Treeview.Heading", font=("Segoe UI", 10, "bold"))
        style.configure("TButton", padding=6)
        style.configure("Accent.TButton", background=ACCENT, foreground="white", padding=6)
        style.configure("TLabel", background="#f3f5f8", font=("Segoe UI", 10))

        side = tk.Frame(self, bg=SIDEBAR_BG, width=224)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        tk.Label(side, text="Affiliate Alpha Lab", bg=SIDEBAR_BG, fg="white",
                 font=("Segoe UI", 15, "bold"), anchor="w").pack(fill="x", padx=16, pady=(18, 2))
        tk.Label(side, text="Desktop V0.5", bg=SIDEBAR_BG, fg="#9db2c8",
                 font=("Segoe UI", 10), anchor="w").pack(fill="x", padx=16, pady=(0, 16))
        self._nav = {}
        for key, label in MODULES:
            btn = tk.Button(side, text=label, bg=SIDEBAR_BG, fg="#d7e3f0", activebackground=ACCENT,
                            activeforeground="white", relief="flat", anchor="w",
                            font=("Segoe UI", 11), padx=14, pady=9,
                            command=lambda k=key: self.show(k))
            btn.pack(fill="x", padx=8, pady=2)
            self._nav[key] = btn
        tk.Label(side, text="Dados reais e demonstrativos\nsão mostrados separados.",
                 bg=SIDEBAR_BG, fg="#7f96ad", font=("Segoe UI", 9), anchor="w",
                 justify="left").pack(side="bottom", fill="x", padx=16, pady=14)

        self._content = tk.Frame(self, bg="#f3f5f8")
        self._content.pack(side="left", fill="both", expand=True)
        self._frames = {}
        self._build_dashboard()
        self._build_radar()
        self._build_intelligence()
        for key, _label in MODULES:
            if key not in ("dashboard", "radar", "intelligence"):
                self._build_placeholder(key)
        self._status = tk.Label(self, text="Pronto.", anchor="w", relief="sunken",
                                bg="#e8eef4", fg="#33475e", font=("Segoe UI", 9))
        self._status.pack(side="bottom", fill="x")
        self.show("dashboard")

    def show(self, key):
        for name, frame in self._frames.items():
            frame.pack_forget()
        self._frames[key].pack(fill="both", expand=True)
        for name, btn in self._nav.items():
            btn.configure(bg=ACCENT if name == key else SIDEBAR_BG)
        if key == "intelligence":
            self._load_premises_form()
            self._calculate_ranking()

    def set_status(self, text):
        self._status.configure(text=text)

    def run_safe(self, fn, success=None):
        try:
            result = fn()
        except Exception as exc:
            messagebox.showerror("Erro", str(exc), parent=self)
            self.set_status(f"Erro: {exc}")
            return None
        if success:
            self.set_status(success)
        return result

    # ---------------------------------------------------------- dashboard --
    def _card(self, parent, title):
        card = tk.Frame(parent, bg="white", highlightbackground="#d5dee8", highlightthickness=1)
        tk.Label(card, text=title, bg="white", fg="#596777", font=("Segoe UI", 10)).pack(anchor="w", padx=12, pady=(10, 0))
        value = tk.Label(card, text="—", bg="white", fg="#172638", font=("Segoe UI", 20, "bold"))
        value.pack(anchor="w", padx=12, pady=(2, 2))
        sub = tk.Label(card, text="", bg="white", fg="#7f96ad", font=("Segoe UI", 9))
        sub.pack(anchor="w", padx=12, pady=(0, 10))
        return card, value, sub

    def _build_dashboard(self):
        frame = tk.Frame(self._content, bg="#f3f5f8")
        self._frames["dashboard"] = frame
        tk.Label(frame, text="Painel geral", bg="#f3f5f8", fg="#172638",
                 font=("Segoe UI", 18, "bold")).pack(anchor="w", padx=18, pady=(14, 4))
        tk.Label(frame, text="Indicadores calculados sobre o SQLite do projeto. "
                             "Produtos demonstrativos nunca são contados como reais.",
                 bg="#f3f5f8", fg="#596777", font=("Segoe UI", 10)).pack(anchor="w", padx=18)
        row = tk.Frame(frame, bg="#f3f5f8")
        row.pack(fill="x", padx=18, pady=12)
        self._card_real = self._card(row, "Produtos reais")
        self._card_demo = self._card(row, "Demonstrações")
        self._card_sources = self._card(row, "Fontes configuradas")
        self._card_best = self._card(row, "Maior comissão real/venda")
        for card, _v, _s in (self._card_real, self._card_demo, self._card_sources, self._card_best):
            card.pack(side="left", fill="both", expand=True, padx=5)
        mid = tk.Frame(frame, bg="#f3f5f8")
        mid.pack(fill="both", expand=True, padx=18, pady=6)
        left = tk.LabelFrame(mid, text="Produtos por fonte (mais recentes)", bg="white",
                             fg="#33475e", font=("Segoe UI", 11, "bold"))
        left.pack(side="left", fill="both", expand=True, padx=(0, 8))
        self._chart = tk.Canvas(left, bg="white", height=230)
        self._chart.pack(fill="both", expand=True, padx=10, pady=8)
        self._chart.bind("<Configure>", lambda _e: self._draw_chart(getattr(self, "_last_by_source", {})))
        right = tk.LabelFrame(mid, text="Operação", bg="white", fg="#33475e",
                              font=("Segoe UI", 11, "bold"))
        right.pack(side="left", fill="both", expand=True)
        self._dash_info = tk.Label(right, text="", bg="white", fg="#33475e",
                                   font=("Segoe UI", 10), anchor="nw", justify="left")
        self._dash_info.pack(fill="both", expand=True, padx=12, pady=10)
        ttk.Button(frame, text="Atualizar painel", command=self.refresh_all).pack(anchor="e", padx=18, pady=8)

    def _draw_chart(self, by_source):
        canvas = self._chart
        canvas.delete("all")
        width = max(canvas.winfo_width(), 320)
        height = 230
        sources = list(SHORT)
        maxv = max([by_source.get(s, {}).get("real", 0) + by_source.get(s, {}).get("demo", 0)
                    for s in sources] + [1])
        base_y = height - 38
        slot = width / max(len(sources), 1)
        for i, source in enumerate(sources):
            counts = by_source.get(source, {"real": 0, "demo": 0})
            x0 = i * slot + slot * 0.18
            bw = slot * 0.28
            real_h = (height - 70) * counts["real"] / maxv
            demo_h = (height - 70) * counts["demo"] / maxv
            canvas.create_rectangle(x0, base_y, x0 + bw, base_y - real_h, fill="#177e70", outline="")
            canvas.create_rectangle(x0 + bw + 3, base_y, x0 + 2 * bw + 3, base_y - demo_h,
                                    fill="#9db2c8", outline="")
            canvas.create_text(x0 + bw, base_y - real_h - 10, text=str(counts["real"]),
                               fill="#177e70", font=("Segoe UI", 9, "bold"))
            canvas.create_text(x0 + bw + 3 + bw / 2, base_y - demo_h - 10, text=str(counts["demo"]),
                               fill="#7f96ad", font=("Segoe UI", 9))
            canvas.create_text(x0 + bw, base_y + 14, text=SHORT[source],
                               fill="#33475e", font=("Segoe UI", 9))
        canvas.create_line(10, base_y, width - 10, base_y, fill="#c6d2df")
        canvas.create_text(width - 180, 16, text="■ real   ■ demonstrativo", fill="#33475e",
                           font=("Segoe UI", 9))

    # --------------------------------------------------------------- radar --
    def _build_radar(self):
        frame = tk.Frame(self._content, bg="#f3f5f8")
        self._frames["radar"] = frame
        tk.Label(frame, text="Affiliate Radar", bg="#f3f5f8", fg="#172638",
                 font=("Segoe UI", 18, "bold")).pack(anchor="w", padx=18, pady=(14, 4))
        tk.Label(frame, text="Busque, importe e filtre produtos reais das fontes comerciais. "
                             "Demonstrações aparecem rotuladas e separadas.",
                 bg="#f3f5f8", fg="#596777", font=("Segoe UI", 10)).pack(anchor="w", padx=18)

        filters = tk.LabelFrame(frame, text="Filtros e busca", bg="white", fg="#33475e",
                                font=("Segoe UI", 11, "bold"))
        filters.pack(fill="x", padx=18, pady=10)
        labels = self.service.source_labels()
        cells = []
        for col in range(8):
            cell = tk.Frame(filters, bg="white")
            cell.grid(row=0, column=col, padx=6, pady=(8, 2), sticky="w")
            cells.append(cell)
        self._f_source = ttk.Combobox(cells[0], width=18, state="readonly",
                                      values=["Todas"] + [labels[s] for s in SHORT])
        self._f_kind = ttk.Combobox(cells[1], width=14, state="readonly",
                                    values=["Todos", "Físico", "Digital"])
        self._f_data = ttk.Combobox(cells[2], width=16, state="readonly",
                                    values=["Todos", "Real", "Demonstrativo"])
        self._f_query = ttk.Entry(cells[3], width=28)
        self._f_min_price = ttk.Entry(cells[4], width=11)
        self._f_max_price = ttk.Entry(cells[5], width=11)
        self._f_min_demand = ttk.Entry(cells[6], width=9)
        self._f_min_commission = ttk.Entry(cells[7], width=11)
        self._f_source.set("Todas"); self._f_kind.set("Todos"); self._f_data.set("Todos")
        widgets = [
            ("Fonte", self._f_source), ("Categoria", self._f_kind),
            ("Proveniência", self._f_data), ("Buscar nome/ID", self._f_query),
            ("Preço mín (R$)", self._f_min_price), ("Preço máx (R$)", self._f_max_price),
            ("Demanda mín", self._f_min_demand), ("Comissão mín (R$)", self._f_min_commission),
        ]
        for (label, widget), cell in zip(widgets, cells):
            tk.Label(cell, text=label, bg="white", fg="#596777", font=("Segoe UI", 9)).pack(anchor="w")
            widget.pack(anchor="w")
        actions = tk.Frame(filters, bg="white")
        actions.grid(row=1, column=0, columnspan=len(widgets), padx=6, pady=(2, 8), sticky="w")
        ttk.Button(actions, text="Aplicar filtros", style="Accent.TButton",
                   command=self.refresh_radar).pack(side="left", padx=3)
        ttk.Button(actions, text="Limpar", command=self._clear_filters).pack(side="left", padx=3)
        tk.Label(actions, text="ID Mercado Livre:", bg="white", fg="#596777").pack(side="left", padx=(14, 3))
        self._f_ml_id = ttk.Entry(actions, width=18)
        self._f_ml_id.pack(side="left", padx=3)
        ttk.Button(actions, text="Buscar ID", command=self._fetch_ml).pack(side="left", padx=3)

        toolbar = tk.Frame(frame, bg="#f3f5f8")
        toolbar.pack(fill="x", padx=18, pady=(0, 8))
        row1 = tk.Frame(toolbar, bg="#f3f5f8"); row1.pack(fill="x")
        tk.Label(row1, text="Buscar termo:", bg="#f3f5f8", fg="#596777").pack(side="left", padx=(0, 4))
        self._f_search = ttk.Entry(row1, width=26)
        self._f_search.pack(side="left", padx=3)
        ttk.Button(row1, text="Pesquisar", style="Accent.TButton",
                   command=self._search_marketplace).pack(side="left", padx=3)
        for text, cmd in [
            ("Cadastrar produto", self._open_register),
            ("Importar JSON", self._import_json),
            ("Importar CSV (núcleo)", self._import_csv),
            ("Conexões das plataformas", self._open_connections),
        ]:
            ttk.Button(row1, text=text, command=cmd).pack(side="left", padx=3)
        row2 = tk.Frame(toolbar, bg="#f3f5f8"); row2.pack(fill="x", pady=(4, 0))
        for text, cmd in [
            ("Exportar CSV", lambda: self._export("csv")),
            ("Exportar JSON", lambda: self._export("json")),
            ("Enviar ao Intelligence", self._send_intelligence),
            ("Ranking Top 5", self._open_ranking),
            ("Atualizar", self.refresh_radar),
        ]:
            ttk.Button(row2, text=text, command=cmd).pack(side="left", padx=3)

        body = tk.PanedWindow(frame, bg="#f3f5f8")
        body.pack(fill="both", expand=True, padx=18, pady=(0, 12))
        left = tk.Frame(body, bg="white")
        body.add(left, stretch="always")
        cols = ("source", "name", "kind", "price", "commission", "rating",
                "demand", "sold", "available", "collected", "data_kind")
        self._tree = ttk.Treeview(left, columns=cols, show="headings", selectmode="extended")
        headings = {"source": "Fonte", "name": "Produto", "kind": "Tipo", "price": "Preço",
                    "commission": "Comissão/venda", "rating": "Avaliação",
                    "demand": "Demanda", "sold": "Vendidos", "available": "Disponível",
                    "collected": "Coleta", "data_kind": "Proveniência"}
        widths = {"source": 88, "name": 210, "kind": 58, "price": 82, "commission": 98,
                  "rating": 88, "demand": 68, "sold": 72, "available": 78,
                  "collected": 88, "data_kind": 95}
        for col in cols:
            self._tree.heading(col, text=headings[col],
                               command=lambda c=col: self._sort_by(c))
            self._tree.column(col, width=widths[col], anchor="w")
        scroll = ttk.Scrollbar(left, orient="vertical", command=self._tree.yview)
        hscroll = ttk.Scrollbar(left, orient="horizontal", command=self._tree.xview)
        self._tree.configure(yscrollcommand=scroll.set, xscrollcommand=hscroll.set)
        self._tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        hscroll.pack(side="bottom", fill="x")
        self._tree.tag_configure("demo", foreground="#8a9bb0")
        self._tree.bind("<<TreeviewSelect>>", lambda _e: self._on_select())

        right = tk.LabelFrame(body, text="Histórico comercial", bg="white", fg="#33475e",
                              font=("Segoe UI", 11, "bold"))
        body.add(right, stretch="never")
        self._img_label = tk.Label(right, text="Imagem do produto selecionado aparece aqui.",
                                   bg="white", fg="#7f96ad", font=("Segoe UI", 9))
        self._img_label.pack(fill="x", padx=10, pady=(8, 0))
        self._preview_img = None
        self._evo_label = tk.Label(right, text="Selecione um produto para ver a evolução.",
                                   bg="white", fg="#596777", font=("Segoe UI", 9),
                                   justify="left", wraplength=330)
        self._evo_label.pack(fill="x", padx=10, pady=8)
        hcols = ("collected", "price", "commission", "rating", "available")
        self._history = ttk.Treeview(right, columns=hcols, show="headings", height=10)
        for col, text, wdt in zip(hcols, ("Data", "Preço", "Comissão", "Avaliação", "Disponível"),
                                  (66, 62, 66, 64, 62)):
            self._history.heading(col, text=text)
            self._history.column(col, width=wdt, anchor="w")
        self._history.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        def _place_sash():
            try:
                body.sash_place(0, int(body.winfo_width() * 0.70), 0)
            except Exception:
                pass
        self.after(120, _place_sash)

    def _clear_filters(self):
        self._f_source.set("Todas"); self._f_kind.set("Todos"); self._f_data.set("Todos")
        for entry in (self._f_query, self._f_min_price, self._f_max_price,
                      self._f_min_demand, self._f_min_commission, self._f_ml_id, self._f_search):
            entry.delete(0, "end")
        self.refresh_radar()

    @staticmethod
    def _parse_brl(text, field):
        text = (text or "").strip().replace("R$", "").strip()
        if not text:
            return None
        cleaned = text.replace(".", "").replace(",", ".") if "," in text else text
        try:
            return int(round(float(cleaned) * 100))
        except ValueError:
            raise ValueError(f"{field}: valor monetário inválido ({text!r})")

    def _filters(self):
        rev = {v: k for k, v in SHORT.items()}
        source_label = self._f_source.get()
        return {
            "source": None if source_label == "Todas" else rev.get(source_label),
            "product_kind": {"Todos": None, "Físico": "physical", "Digital": "digital"}.get(self._f_kind.get()),
            "data_kind": {"Todos": None, "Real": "real", "Demonstrativo": "demo"}.get(self._f_data.get()),
            "query": self._f_query.get(),
            "min_price_cents": self._parse_brl(self._f_min_price.get(), "Preço mínimo"),
            "max_price_cents": self._parse_brl(self._f_max_price.get(), "Preço máximo"),
            "min_demand": (int(self._f_min_demand.get()) if self._f_min_demand.get().strip() else None),
            "min_commission_cents": self._parse_brl(self._f_min_commission.get(), "Comissão mínima"),
        }

    def _row_values(self, o):
        import commercial_intelligence as ci
        return (SHORT.get(o["source"], o["source"]), o["name"],
                "Físico" if o.get("product_kind") == "physical" else
                "Digital" if o.get("product_kind") == "digital" else "—",
                brl(o.get("price_cents_brl")), brl(ci.effective_commission_cents(o)),
                (f"{o.get('rating'):g} ({o.get('reviews_count')})"
                 if o.get("rating") is not None and o.get("reviews_count") is not None
                 else num(o.get("rating"))),
                num(o.get("demand_signal")), num(o.get("sold_quantity")),
                "sim" if o.get("available") is True else "não" if o.get("available") is False else "—",
                str(o.get("collected_at", ""))[:10],
                "Real" if o["data_kind"] == "real" else "Demonstrativo")

    def refresh_radar(self):
        def load():
            return self.service.list_products(self._filters())
        rows = self.run_safe(load)
        if rows is None:
            return
        col = self._sort["column"]
        if col:
            idx = self._tree["columns"].index(col)
            def sort_val(o):
                text = str(self._row_values(o)[idx]).replace("R$", "").strip()
                try:
                    return (0, float(text.replace(".", "").replace(",", ".")))
                except ValueError:
                    return (1, text.lower())
            rows = sorted(rows, key=sort_val, reverse=self._sort["reverse"])
        self._rows = rows
        for iid in self._tree.get_children():
            self._tree.delete(iid)
        for i, o in enumerate(rows):
            tags = ("demo",) if o["data_kind"] != "real" else ()
            self._tree.insert("", "end", iid=str(i), values=self._row_values(o), tags=tags)
        self.set_status(f"{len(rows)} produto(s) exibido(s).")

    def _sort_by(self, column):
        if self._sort["column"] == column:
            self._sort["reverse"] = not self._sort["reverse"]
        else:
            self._sort = {"column": column, "reverse": False}
        self.refresh_radar()

    def _selected_rows(self):
        return [self._rows[int(i)] for i in self._tree.selection()]

    def _on_select(self):
        rows = self._selected_rows()
        if not rows:
            return
        o = rows[0]
        def load():
            hist = self.service.history(o["source"], o["source_product_id"])
            evo = self.service.evolution(o["source"], o["source_product_id"])
            return hist, evo
        got = self.run_safe(load)
        if not got:
            return
        hist, evo = got
        import commercial_intelligence as ci
        for iid in self._history.get_children():
            self._history.delete(iid)
        for h in hist:
            self._history.insert("", "end", values=(
                str(h.get("collected_at", ""))[:10], brl(h.get("price_cents_brl")),
                brl(ci.effective_commission_cents(h)), num(h.get("rating")),
                "sim" if h.get("available") is True else "não" if h.get("available") is False else "—"))
        price = evo.get("price_cents_brl") or {}
        comm = evo.get("commission_cents_brl") or {}
        self._load_preview(o)
        availability_txt = "sim" if o.get("available") is True else "não" if o.get("available") is False else "não informada"
        self._evo_label.configure(
            text=(f"{o['name']}\nSnapshots: {evo['snapshots']} | "
                  f"Preço: {brl(price.get('first'))} → {brl(price.get('last'))}"
                  f"{(' (' + ('+' if (price.get('change') or 0) > 0 else '') + brl(price.get('change')).replace('R$ ', '') + ')') if price.get('change') is not None else ''}\n"
                  f"Comissão disponível: {brl(ci.effective_commission_cents(o))} | "
                  f"Disponível: {availability_txt}\n"
                  f"Avaliação: {num(o.get('rating'))} ({num(o.get('reviews_count'))} avaliações) | "
                  f"Vendidos: {num(o.get('sold_quantity'))} | Demanda: {num(o.get('demand_signal'))}\n"
                  f"Link original: {o.get('url') or 'não informado'}\n"
                  f"Mudanças de disponibilidade: {evo['available_transitions']}"))

    def _load_preview(self, o):
        url = o.get("image_url")
        self._preview_img = None
        if not url:
            self._img_label.configure(image="", text="Imagem: não informada pela fonte.")
            return
        try:
            with urllib.request.urlopen(url, timeout=10) as resp:
                raw = resp.read(3 * 1024 * 1024)
            from PIL import Image
            img = Image.open(io.BytesIO(raw)).convert("RGB")
            img.thumbnail((330, 200))
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            self._preview_img = tk.PhotoImage(data=buf.getvalue())
            self._img_label.configure(image=self._preview_img, text="")
        except Exception:
            self._img_label.configure(image="", text="Imagem: indisponível (link na fonte).")

    # ------------------------------------------------------------ ações --
    def _fetch_ml(self):
        item_id = self._f_ml_id.get().strip()
        if not item_id:
            messagebox.showwarning("Buscar ID", "Informe o ID do produto no Mercado Livre.", parent=self)
            return
        def go():
            return self.service.fetch_ml_item(item_id)
        obs = self.run_safe(go)
        if obs:
            self.refresh_radar()
            self.refresh_dashboard()
            messagebox.showinfo("Produto importado", f"{obs['name']} foi importado da fonte.", parent=self)

    def _search_marketplace(self):
        term = self._f_search.get().strip()
        if not term:
            messagebox.showwarning("Pesquisar", "Digite um termo de busca.", parent=self)
            return
        rev = {v: k for k, v in SHORT.items()}
        source_label = self._f_source.get()
        source = "mercadolivre" if source_label == "Todas" else rev.get(source_label, "mercadolivre")
        rows = self.run_safe(lambda: self.service.search_marketplace(source, term, limit=20))
        if rows is None:
            return
        rows = sorted(rows, key=lambda o: (o.get("sold_quantity") is None,
                                           -(o.get("sold_quantity") or 0)))
        win = tk.Toplevel(self)
        win.title(f"Resultados — {term} ({SHORT.get(source, source)})")
        win.geometry("900x430")
        tk.Label(win, text="Ordenados por vendidos (campo sold_quantity da fonte). "
                           "Salvar é uma ação explícita: nada é gravado só pela busca.",
                 font=("Segoe UI", 9), fg="#596777").pack(anchor="w", padx=10, pady=6)
        cols = ("name", "price", "sold", "rating", "commission", "link")
        tree = ttk.Treeview(win, columns=cols, show="headings", selectmode="extended")
        for col, text in zip(cols, ("Produto", "Preço", "Vendidos", "Avaliação", "Comissão", "Link original")):
            tree.heading(col, text=text)
        tree.column("name", width=340); tree.column("price", width=95)
        tree.column("sold", width=85); tree.column("rating", width=105)
        tree.column("commission", width=110); tree.column("link", width=220)
        import commercial_intelligence as ci
        for i, o in enumerate(rows):
            link = o.get("url") or "não informado"
            tree.insert("", "end", iid=str(i), values=(
                o["name"], brl(o.get("price_cents_brl")), num(o.get("sold_quantity")),
                (f"{o.get('rating'):g} ({o.get('reviews_count')})"
                 if o.get("rating") is not None else "—"),
                brl(ci.effective_commission_cents(o)), link[:70]))
        tree.pack(fill="both", expand=True, padx=10, pady=6)
        def save_selected():
            picked = [rows[int(i)] for i in tree.selection()]
            if not picked:
                messagebox.showwarning("Salvar", "Selecione ao menos um resultado.", parent=win)
                return
            def go():
                return self.service.save_search_results(picked)
            n = self.run_safe(go)
            if n is not None:
                self.refresh_radar(); self.refresh_dashboard()
                messagebox.showinfo("Salvo no banco",
                                   f"{n} produto(s) salvos no histórico comercial.", parent=win)
        def open_link():
            picked = [rows[int(i)] for i in tree.selection()]
            url = picked[0].get("url") if picked else None
            if url:
                webbrowser.open(url)
            else:
                messagebox.showwarning("Link", "O produto selecionado não tem link original informado.", parent=win)
        bar = tk.Frame(win)
        bar.pack(fill="x", padx=10, pady=8)
        ttk.Button(bar, text="Salvar selecionados no banco", style="Accent.TButton",
                   command=save_selected).pack(side="left", padx=3)
        ttk.Button(bar, text="Abrir link original", command=open_link).pack(side="left", padx=3)
        ttk.Button(bar, text="Fechar", command=win.destroy).pack(side="left", padx=3)
        self._search_dialog = win
        self._search_tree = tree
        self._search_rows = rows

    def _import_json(self):
        path = filedialog.askopenfilename(parent=self, title="Importar payload de fonte (JSON)",
                                          filetypes=[("JSON", "*.json")])
        if not path:
            return
        def go():
            return self.service.import_json_payload(path)
        r = self.run_safe(go)
        if r:
            self.refresh_radar(); self.refresh_dashboard()
            msg = f"Importados: {r['imported']} (fonte {r['source']})."
            if r["errors"]:
                msg += "\nErros por item:\n" + "\n".join(r["errors"][:8])
            messagebox.showinfo("Importação concluída", msg, parent=self)

    def _import_csv(self):
        path = filedialog.askopenfilename(parent=self, title="Importar CSV (Radar do núcleo)",
                                          filetypes=[("CSV", "*.csv")])
        if not path:
            return
        def go():
            return self.service.import_csv_core(path)
        n = self.run_safe(go)
        if n is not None:
            self.refresh_dashboard()
            messagebox.showinfo("CSV importado", f"{n} produto(s) importados para o núcleo (Radar).", parent=self)

    def _export(self, kind):
        if kind == "csv":
            path = filedialog.asksaveasfilename(parent=self, title="Exportar CSV",
                                                defaultextension=".csv", filetypes=[("CSV", "*.csv")])
            if not path:
                return
            n = self.run_safe(lambda: self.service.export_csv(self._rows, path))
        else:
            path = filedialog.asksaveasfilename(parent=self, title="Exportar JSON",
                                                defaultextension=".json", filetypes=[("JSON", "*.json")])
            if not path:
                return
            n = self.run_safe(lambda: self.service.export_json(self._rows, path))
        if n is not None:
            messagebox.showinfo("Exportado", f"{n} produto(s) exportados para:\n{path}", parent=self)

    def _send_intelligence(self):
        keys = [(o["source"], o["source_product_id"]) for o in self._selected_rows()]
        def go():
            return self.service.send_to_intelligence(keys)
        r = self.run_safe(go)
        if r:
            messagebox.showinfo("Enviado ao Intelligence",
                                 f"{r['count']} produto(s) registrados para a inteligência comercial:\n{r['path']}",
                                 parent=self)

    def _open_ranking(self):
        got = self.run_safe(lambda: self.service.ranking_preview())
        if not got:
            return
        win = tk.Toplevel(self)
        win.title("Intelligence — prévia do Top 5")
        win.geometry("820x420")
        cols = ("pos", "name", "commission", "stress", "audio", "kind")
        tree = ttk.Treeview(win, columns=cols, show="headings")
        for col, text in zip(cols, ("#", "Produto", "Comissão/venda", "Lucro estresse", "Audiovisual", "Dado")):
            tree.heading(col, text=text)
        for i, c in enumerate(got["candidates"], 1):
            tree.insert("", "end", values=(i, c["name"], brl(c["gross_commission_per_sale_cents"]),
                                           brl(c["stress_net_cents"]), c["audiovisual"]["score"],
                                           "Real" if c["data_kind"] == "real" else "Demonstrativo"))
        tree.pack(fill="both", expand=True, padx=10, pady=10)
        note = "Somente demonstrações na base atual." if got["demo_only"] else \
            "Candidatos reais primeiro; demonstrações excluídas havendo reais."
        if not got["assumptions_file_used"]:
            note += " Sem premissas.json: lucro esperado/estresse só com comissão+premissas."
        tk.Label(win, text=note, font=("Segoe UI", 9), fg="#596777").pack(pady=6)

    def _open_connections(self):
        win = tk.Toplevel(self)
        win.title("Conexões das plataformas")
        win.geometry("860x380")
        cols = ("source", "configured", "present", "missing", "fetch")
        tree = ttk.Treeview(win, columns=cols, show="headings")
        for col, text in zip(cols, ("Fonte", "Configurada", "Variáveis presentes", "Faltantes", "Busca ao vivo")):
            tree.heading(col, text=text)
        statuses = self.service.sources_status()
        for s in statuses:
            tree.insert("", "end", values=(SHORT.get(s["source"], s["source"]),
                                           "Sim" if s["configured"] else "Não",
                                           ", ".join(s["env_present"]) or "—",
                                           ", ".join(s["env_missing"]) or "—",
                                           s["live_fetch"]))
        tree.pack(fill="both", expand=True, padx=10, pady=10)
        guidance = "\n".join(f"{SHORT.get(s['source'], s['source'])}: {s['notes']}" for s in statuses)
        tk.Label(win, text=guidance + "\nMercado Livre: crie um app gratuito em "
                                      "developers.mercadolibre.com.br e defina MERCADOLIBRE_ACCESS_TOKEN "
                                      "no ambiente para busca/item ao vivo (sem token a API retorna 403).",
                 font=("Segoe UI", 9), fg="#33475e", justify="left", wraplength=820).pack(pady=4, padx=10, anchor="w")
        tk.Label(win, text="As chaves ficam no ambiente/Credential Manager do usuário; "
                           "esta tela nunca recebe nem mostra valores de credenciais.",
                 font=("Segoe UI", 9), fg="#596777").pack(pady=6)
        ttk.Button(win, text="Atualizar status", command=lambda: self._open_connections_refresh(win)).pack(pady=4)

    def _open_connections_refresh(self, win):
        win.destroy()
        self._open_connections()

    def _open_register(self):
        win = tk.Toplevel(self)
        win.title("Cadastrar produto manualmente")
        win.geometry("620x640")
        labels = self.service.source_labels()
        fields = {}
        def add(label, widget):
            row = len(fields)
            tk.Label(win, text=label, font=("Segoe UI", 10)).grid(row=row, column=0, sticky="e", padx=8, pady=4)
            widget.grid(row=row, column=1, sticky="we", padx=8, pady=4)
            win.columnconfigure(1, weight=1)
            return widget
        combo_source = ttk.Combobox(win, state="readonly", values=[labels[s] for s in SHORT])
        combo_source.set(labels["mercadolivre"])
        add("Fonte *", combo_source); fields["source"] = combo_source
        for key, label in [
            ("source_product_id", "ID na fonte *"), ("name", "Nome *"),
            ("price_brl", "Preço (R$)"), ("commission_brl", "Comissão fixa (R$)"),
            ("commission_percent", "Comissão (%) — ou fixe o valor acima"),
            ("benefit", "Benefício informado"), ("rating", "Avaliação (0–5)"),
            ("reviews_count", "Nº de avaliações"), ("demand_signal", "Demanda (sinal)"),
            ("url", "URL do produto"), ("affiliate_url", "URL de afiliado"),
            ("image_url", "URL imagem"),
        ]:
            fields[key] = add(label, ttk.Entry(win))
        combo_kind = ttk.Combobox(win, state="readonly", values=["Físico", "Digital"])
        combo_kind.set("Físico"); add("Categoria", combo_kind); fields["product_kind"] = combo_kind
        combo_data = ttk.Combobox(win, state="readonly", values=["Real", "Demonstrativo"])
        combo_data.set("Real"); add("Classificação", combo_data); fields["data_kind"] = combo_data
        var_avail = tk.BooleanVar(value=True)
        add("Disponível", ttk.Checkbutton(win, variable=var_avail))
        def parse_float(text):
            text = (text or "").strip()
            return None if not text else float(text.replace(".", "").replace(",", ".") if "," in text else text)
        def parse_int(text):
            text = (text or "").strip()
            return None if not text else int(float(text))
        def save():
            rev = {v: k for k, v in labels.items()}
            form = {
                "source": rev.get(combo_source.get()),
                "source_product_id": fields["source_product_id"].get().strip(),
                "name": fields["name"].get().strip(),
                "product_kind": "physical" if combo_kind.get() == "Físico" else "digital",
                "data_kind": "real" if combo_data.get() == "Real" else "demo",
                "benefit": fields["benefit"].get().strip(),
                "url": fields["url"].get().strip(),
                "affiliate_url": fields["affiliate_url"].get().strip(),
                "image_url": fields["image_url"].get().strip(),
                "available": bool(var_avail.get()),
                "price_brl": parse_float(fields["price_brl"].get()),
                "commission_brl": parse_float(fields["commission_brl"].get()),
                "commission_percent": parse_float(fields["commission_percent"].get()),
                "rating": parse_float(fields["rating"].get()),
                "reviews_count": parse_int(fields["reviews_count"].get()),
                "demand_signal": parse_int(fields["demand_signal"].get()),
            }
            def go():
                return self.service.register_manual(form)
            obs = self.run_safe(go)
            if obs:
                win.destroy()
                self.refresh_radar(); self.refresh_dashboard()
                messagebox.showinfo("Produto cadastrado", f"{obs['name']} salvo no histórico comercial.", parent=self)
        ttk.Button(win, text="Salvar produto", style="Accent.TButton", command=save).grid(
            row=len(fields) + 1, column=1, sticky="e", padx=8, pady=10)

    # ------------------------------------------------------- intelligence --
    def _build_intelligence(self):
        frame = tk.Frame(self._content, bg="#f3f5f8")
        self._frames["intelligence"] = frame
        self._intel_ranked = []
        self._intel_by_key = {}
        tk.Label(frame, text="Affiliate Intelligence", bg="#f3f5f8", fg="#172638",
                 font=("Segoe UI", 18, "bold")).pack(anchor="w", padx=18, pady=(14, 4))
        tk.Label(frame, text="Ranking econômico por lucro sob estresse, com premissas do operador "
                             "(estimativas) separadas dos dados reais das fontes.",
                 bg="#f3f5f8", fg="#596777", font=("Segoe UI", 10)).pack(anchor="w", padx=18)

        prem = tk.LabelFrame(frame, text="Premissas de conversão e custo (estimativas do operador)",
                             bg="white", fg="#33475e", font=("Segoe UI", 11, "bold"))
        prem.pack(fill="x", padx=18, pady=10)
        cells = []
        for col in range(5):
            cell = tk.Frame(prem, bg="white")
            cell.grid(row=0, column=col, padx=6, pady=(8, 2), sticky="w")
            cells.append(cell)
        self._p_views = ttk.Entry(cells[0], width=14)
        self._p_ctr = ttk.Entry(cells[1], width=10)
        self._p_cvr = ttk.Entry(cells[2], width=10)
        self._p_approval = ttk.Entry(cells[3], width=11)
        self._p_cost = ttk.Entry(cells[4], width=13)
        for (label, widget), cell in zip([
                ("Views esperadas", self._p_views), ("CTR (%)", self._p_ctr),
                ("CVR (%)", self._p_cvr), ("Aprovação (%)", self._p_approval),
                ("Custo de produção (R$)", self._p_cost)], cells):
            tk.Label(cell, text=label, bg="white", fg="#596777", font=("Segoe UI", 9)).pack(anchor="w")
            widget.pack(anchor="w")
        actions = tk.Frame(prem, bg="white")
        actions.grid(row=1, column=0, columnspan=5, padx=6, pady=(2, 8), sticky="w")
        ttk.Button(actions, text="Salvar premissas e calcular", style="Accent.TButton",
                   command=self._save_premises_and_calc).pack(side="left", padx=3)
        self._intel_only_eligible = tk.BooleanVar(value=False)
        self._intel_include_demo = tk.BooleanVar(value=False)
        tk.Checkbutton(actions, text="Somente elegíveis", variable=self._intel_only_eligible,
                       bg="white", font=("Segoe UI", 10)).pack(side="left", padx=8)
        tk.Checkbutton(actions, text="Incluir demonstrativos", variable=self._intel_include_demo,
                       bg="white", font=("Segoe UI", 10)).pack(side="left", padx=8)
        tk.Label(actions, text="Buscar:", bg="white", fg="#596777").pack(side="left", padx=(10, 3))
        self._intel_query = ttk.Entry(actions, width=22)
        self._intel_query.pack(side="left", padx=3)
        ttk.Button(actions, text="Calcular ranking", command=self._calculate_ranking).pack(side="left", padx=3)

        self._intel_summary = tk.Label(frame, text="", bg="white", fg="#33475e",
                                       font=("Segoe UI", 10), anchor="w", justify="left",
                                       highlightbackground="#d5dee8", highlightthickness=1)
        self._intel_summary.pack(fill="x", padx=18, pady=(0, 8))
        if not hasattr(self, "_placeholder_metrics"):
            self._placeholder_metrics = {}
        self._placeholder_metrics["intelligence"] = self._intel_summary

        body = tk.PanedWindow(frame, bg="#f3f5f8")
        body.pack(fill="both", expand=True, padx=18, pady=(0, 10))
        left = tk.LabelFrame(body, text="Ranking econômico", bg="white", fg="#33475e",
                             font=("Segoe UI", 11, "bold"))
        body.add(left, stretch="always")
        cols = ("pos", "name", "source", "data_kind", "commission", "expected",
                "stress", "audio", "eligible")
        self._intel_tree = ttk.Treeview(left, columns=cols, show="headings")
        for col, text, wdt in zip(cols, ("#", "Produto", "Fonte", "Dado", "Comissão/venda",
                                         "Lucro esperado", "Lucro estresse", "Audiovisual", "Elegível"),
                                  (36, 320, 110, 95, 105, 115, 115, 90, 80)):
            self._intel_tree.heading(col, text=text)
            self._intel_tree.column(col, width=wdt, anchor="w")
        vscroll = ttk.Scrollbar(left, orient="vertical", command=self._intel_tree.yview)
        hscroll = ttk.Scrollbar(left, orient="horizontal", command=self._intel_tree.xview)
        self._intel_tree.configure(yscrollcommand=vscroll.set, xscrollcommand=hscroll.set)
        self._intel_tree.pack(side="left", fill="both", expand=True)
        vscroll.pack(side="right", fill="y")
        hscroll.pack(side="bottom", fill="x")
        self._intel_tree.tag_configure("demo", foreground="#8a9bb0")
        self._intel_tree.bind("<<TreeviewSelect>>", lambda _e: self._on_intel_select())

        bottom = tk.Frame(body, bg="#f3f5f8")
        body.add(bottom, stretch="never")
        top5_frame = tk.LabelFrame(bottom, text="Top 5 candidatos", bg="white", fg="#33475e",
                                   font=("Segoe UI", 11, "bold"))
        top5_frame.pack(fill="x", pady=(0, 8))
        tcols = ("pos", "name", "commission", "stress", "audio")
        self._top5_tree = ttk.Treeview(top5_frame, columns=tcols, show="headings", height=5)
        for col, text, wdt in zip(tcols, ("#", "Produto", "Comissão/venda", "Estresse", "Audiovisual"),
                                  (36, 280, 110, 110, 90)):
            self._top5_tree.heading(col, text=text)
            self._top5_tree.column(col, width=wdt, anchor="w")
        self._top5_tree.pack(fill="x", padx=8, pady=8)
        btns = tk.Frame(bottom, bg="#f3f5f8")
        btns.pack(fill="x", pady=(0, 8))
        ttk.Button(btns, text="Gerar briefing do selecionado", style="Accent.TButton",
                   command=self._generate_brief).pack(side="left", padx=3)
        ttk.Button(btns, text="Salvar seleção Top 5", command=self._save_top5_selection).pack(side="left", padx=3)
        details = tk.LabelFrame(bottom, text="Detalhes e motivos", bg="white", fg="#33475e",
                                font=("Segoe UI", 11, "bold"))
        details.pack(fill="both", expand=True)
        self._intel_details = tk.Label(details, text="Calcule o ranking e selecione um produto.",
                                       bg="white", fg="#596777", font=("Segoe UI", 9),
                                       justify="left", anchor="nw", wraplength=420)
        self._intel_details.pack(fill="both", expand=True, padx=10, pady=8)

    def _premises_from_form(self):
        def pct(text):
            text = (text or "").strip()
            return None if not text else float(text.replace(".", "").replace(",", ".")
                                                if "," in text else text) / 100.0
        def plain_float(text):
            text = (text or "").strip()
            return None if not text else float(text.replace(".", "").replace(",", ".")
                                                if "," in text else text)
        def plain_int(text):
            text = (text or "").strip()
            return None if not text else int(float(text))
        return {
            "expected_views": plain_int(self._p_views.get()),
            "ctr": pct(self._p_ctr.get()),
            "cvr": pct(self._p_cvr.get()),
            "approval": pct(self._p_approval.get()),
            "production_cost_brl": plain_float(self._p_cost.get()),
        }

    def _load_premises_form(self):
        raw = (self.service.load_premises_raw() or {}).get("default") or {}
        def fmt_pct(v):
            return "" if v is None else f"{(v * 100 if v <= 1 else v):g}".replace(".", ",")
        def set_entry(widget, text):
            widget.delete(0, "end")
            if text not in (None, ""):
                widget.insert(0, str(text))
        set_entry(self._p_views, raw.get("expected_views", ""))
        set_entry(self._p_ctr, fmt_pct(raw.get("ctr")))
        set_entry(self._p_cvr, fmt_pct(raw.get("cvr")))
        set_entry(self._p_approval, fmt_pct(raw.get("approval")))
        set_entry(self._p_cost, raw.get("production_cost_brl", ""))

    def _save_premises_and_calc(self):
        def go():
            return self.service.save_premises(self._premises_from_form())
        saved = self.run_safe(go)
        if saved is None:
            return
        self.set_status("Premissas salvas em premissas.json (estimativas do operador).")
        self._calculate_ranking()

    def _calculate_ranking(self):
        def go():
            return self.service.intelligence_ranking(
                include_demo=bool(self._intel_include_demo.get()))
        ranked = self.run_safe(go)
        if ranked is None:
            return
        self._intel_ranked = ranked
        self._intel_by_key = {r["key"]: r for r in ranked}
        query = self._intel_query.get().strip().lower()
        shown = [r for r in ranked
                 if (not self._intel_only_eligible.get() or r["eligible"])
                 and (not query or query in r["name"].lower())]
        for iid in self._intel_tree.get_children():
            self._intel_tree.delete(iid)
        for r in shown:
            tags = ("demo",) if r["data_kind"] != "real" else ()
            self._intel_tree.insert("", "end", iid=r["key"], values=(
                r["position"], r["name"], SHORT.get(r["source"], r["source"]),
                "Real" if r["data_kind"] == "real" else "Demonstrativo",
                brl(r["gross_commission_per_sale_cents"]), brl(r["expected_net_cents"]),
                brl(r["stress_net_cents"]), r["audiovisual"]["score"],
                "sim" if r["eligible"] else "não"), tags=tags)
        top5 = self.run_safe(lambda: self.service.intelligence_top5())
        if top5 is not None:
            for iid in self._top5_tree.get_children():
                self._top5_tree.delete(iid)
            for i, c in enumerate(top5["candidates"], 1):
                self._top5_tree.insert("", "end", values=(
                    i, c["name"], brl(c["gross_commission_per_sale_cents"]),
                    brl(c["stress_net_cents"]), c["audiovisual"]["score"]))
            self._top5_candidates = top5["candidates"]
            self._top5_demo_only = top5["demo_only"]
        else:
            self._top5_candidates = []
        eligible = sum(1 for r in ranked if r["eligible"])
        self._intel_summary.configure(
            text=(f"Produtos ranqueados: {len(ranked)} | Elegíveis: {eligible} | "
                  f"Exibidos: {len(shown)} | "
                  f"Premissas: {'premissas.json em uso' if self.service.assumptions_path.exists() else 'não definidas (lucro projetado indisponível)'}"))
        self.set_status(f"Ranking calculado: {len(shown)} produto(s) exibido(s).")

    def _selected_intel(self):
        sel = self._intel_tree.selection()
        return self._intel_by_key.get(sel[0]) if sel else None

    def _on_intel_select(self):
        r = self._selected_intel()
        if not r:
            return
        a = r["audiovisual"]
        self._intel_details.configure(
            text=(f"{r['name']} ({r['key']})\n"
                  f"Comissão/venda: {brl(r['gross_commission_per_sale_cents'])} | "
                  f"Esperado: {brl(r['expected_net_cents'])} | Estresse: {brl(r['stress_net_cents'])}\n"
                  f"Audiovisual: {a['score']} (confiança {a['confidence']}, forte: {'sim' if a['strong'] else 'não'})\n"
                  f"Componentes: {a['components']}\n"
                  f"Motivos/lacunas: {'; '.join(r['reasons']) if r['reasons'] else 'nenhum'}"))

    def _generate_brief(self):
        r = self._selected_intel()
        if not r:
            messagebox.showwarning("Briefing", "Selecione um produto no ranking primeiro.", parent=self)
            return
        path = filedialog.asksaveasfilename(parent=self, title="Salvar briefing comercial",
                                            defaultextension=".md", filetypes=[("Markdown", "*.md")],
                                            initialfile=f"briefing-{r['key'].replace(':', '-')}.md")
        if not path:
            return
        def go():
            return self.service.brief_for(r["source"], r["source_product_id"])
        text = self.run_safe(go)
        if text is None:
            return
        Path(path).write_text(text, encoding="utf-8")
        messagebox.showinfo("Briefing gerado", f"Briefing salvo em:\n{path}", parent=self)

    def _save_top5_selection(self):
        candidates = getattr(self, "_top5_candidates", [])
        if not candidates:
            messagebox.showwarning("Top 5", "Calcule o ranking primeiro — nenhum candidato disponível.", parent=self)
            return
        keys = [(c["source"], c["source_product_id"]) for c in candidates]
        res = self.run_safe(lambda: self.service.send_to_intelligence(keys))
        if res:
            messagebox.showinfo("Seleção salva",
                                f"{res['count']} candidato(s) do Top 5 registrados em:\n{res['path']}", parent=self)

    # -------------------------------------------------------- placeholders --
    def _build_placeholder(self, key):
        frame = tk.Frame(self._content, bg="#f3f5f8")
        self._frames[key] = frame
        title = dict(MODULES)[key]
        tk.Label(frame, text=title, bg="#f3f5f8", fg="#172638",
                 font=("Segoe UI", 18, "bold")).pack(anchor="w", padx=18, pady=(16, 6))
        tk.Label(frame, text=PLACEHOLDER_INFO[key], bg="#f3f5f8", fg="#596777",
                 font=("Segoe UI", 11), wraplength=760, justify="left").pack(anchor="w", padx=18)
        metric = tk.Label(frame, text="", bg="white", fg="#33475e", font=("Segoe UI", 11),
                          highlightbackground="#d5dee8", highlightthickness=1)
        metric.pack(anchor="w", padx=18, pady=14)
        if not hasattr(self, "_placeholder_metrics"):
            self._placeholder_metrics = {}
        self._placeholder_metrics[key] = metric

    # ------------------------------------------------------------ refresh --
    def refresh_dashboard(self):
        def load():
            return self.service.dashboard()
        d = self.run_safe(load)
        if not d:
            return
        self._last_by_source = d["by_source"]
        self._card_real[1].configure(text=str(d["real_count"]))
        self._card_real[2].configure(text="somente dados reais observados")
        self._card_demo[1].configure(text=str(d["demo_count"]))
        self._card_demo[2].configure(text="nunca contados como reais")
        self._card_sources[1].configure(text=f"{d['configured_sources']}/{d['sources_total']}")
        self._card_sources[2].configure(text="status das conexões com as plataformas")
        self._card_best[1].configure(text=brl(d["best_commission_cents"]))
        self._card_best[2].configure(text=d["best_commission_product"] or "sem comissão real observada")
        self._dash_info.configure(
            text=(f"Última coleta: {str(d['last_collected_at'])[:10] if d['last_collected_at'] else '—'}\n"
                  f"Candidatos elegíveis (reais): {d['eligible_real_count']}\n"
                  f"Premissas (premissas.json): {'em uso' if d['assumptions_file_used'] else 'não encontradas — lucro projetado indisponível'}\n"
                  f"Campanhas no núcleo: {d['core_campaigns']} | Eventos: {d['core_events']}\n\n"
                  "Fontes:\n" + "\n".join(
                      f"• {SHORT.get(s, s)}: {d['by_source'].get(s, {}).get('real', 0)} real(is), "
                      f"{d['by_source'].get(s, {}).get('demo', 0)} demo" for s in SHORT)))
        self._draw_chart(d["by_source"])
        metrics = getattr(self, "_placeholder_metrics", {})
        if "analytics" in metrics:
            metrics["analytics"].configure(
                text=f"Campanhas registradas: {d['core_campaigns']}  |  Eventos (views/cliques/comissões/custos): {d['core_events']}")
        if "intelligence" in metrics:
            metrics["intelligence"].configure(
                text=f"Candidatos reais elegíveis agora: {d['eligible_real_count']} "
                     f"(use Radar → Ranking Top 5 para a prévia atual)")
        return d

    def refresh_all(self):
        d = self.refresh_dashboard()
        self.refresh_radar()
        if d:
            self.set_status(
                f"Painel atualizado às {time.strftime('%H:%M:%S')} — "
                f"{d['real_count']} produto(s) real(is), {d['demo_count']} demonstrativo(s), "
                f"{d['configured_sources']}/{d['sources_total']} fonte(s) configurada(s).")


def main():
    try:
        import truststore
        truststore.inject_into_ssl()
    except Exception:
        pass
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()
