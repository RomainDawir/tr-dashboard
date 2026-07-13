"""Palette et template Plotly centralisés pour un rendu cohérent."""

import plotly.graph_objects as go
import plotly.io as pio

# ─── Palette (optimisée fond sombre #0f172a) ─────────────────────
PROFIT = "#22c55e"      # vert : gains
LOSS = "#ef4444"        # rouge : pertes
NEUTRAL = "#a3a3a3"     # gris neutre
BENCHMARK = "#fbbf24"   # ambre : indice de référence
ACCENT = "#3b82f6"      # bleu : portefeuille / séries principales
INK = "#e5e5e5"         # texte (clair sur fond gris foncé)
GRID = "rgba(163,163,163,0.15)"

# Suite de couleurs pour les séries multiples (allocation, etc.)
COLORWAY = [ACCENT, BENCHMARK, PROFIT, "#a78bfa", "#2dd4bf",
            "#f472b6", "#fb923c", "#38bdf8", "#d4d4d4", "#a3e635"]

# Échelles divergentes — milieu ambre (visible sur fond sombre ; un milieu
# gris se fondrait dans le fond et masquerait les points/barres proches de 0).
PNL_SCALE = [LOSS, BENCHMARK, PROFIT]        # pertes → neutre → gains
CORR_SCALE = [PROFIT, "#facc15", LOSS]       # faible corrélation (bon) → forte


def register():
    """Enregistre le template 'tr' et en fait le template par défaut."""
    template = go.layout.Template()
    template.layout = go.Layout(
        font=dict(family="Inter, -apple-system, Segoe UI, sans-serif",
                  size=13, color=INK),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        colorway=COLORWAY,
        margin=dict(t=30, b=30, l=10, r=10),
        xaxis=dict(showgrid=False, zeroline=False),
        yaxis=dict(gridcolor=GRID, zeroline=False),
        legend=dict(orientation="h", yanchor="bottom", y=1.0, x=0),
        hoverlabel=dict(font_size=12),
    )
    pio.templates["tr"] = template
    pio.templates.default = "plotly_dark+tr"
