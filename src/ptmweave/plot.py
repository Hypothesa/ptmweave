"""Static figures of a network for scripts (matplotlib, the ``plot`` extra)."""
from __future__ import annotations

import warnings

EDGE_COLOURS = {"enzyme->site": "#0f6f67", "tf->gene": "#a3531f", "ptm<->ptm": "#7a5fb0", "protein-protein": "#8a94a6"}
NODE_COLOURS = {"protein": "#1f2a44", "site": "#e8935c"}


def plot(net, ax=None, *, label: str = "gene", layout: str = "spring", seed: int = 0, max_nodes: int = 400,
         path=None, title: str | None = None):
    """Draw ``net``: proteins dark, sites copper, input entities ringed; edges coloured by type, dashed when
    undirected (``ptm<->ptm``, ``protein-protein``), red when inhibitory or removing a mark (sign -1).

    ``label``: "gene" (sites as GENE S15), "id" or None. ``layout``: "spring", "kamada_kawai" or "circular".
    Returns the matplotlib Figure; written to ``path`` if given."""
    try:
        import matplotlib.pyplot as plt
        from matplotlib.lines import Line2D
    except ImportError as e:      # pragma: no cover - depends on the environment
        raise ImportError("plotting needs matplotlib: pip install 'ptmweave[plot]'") from e
    import networkx as nx

    if len(net.nodes) > max_nodes:
        warnings.warn(f"{len(net.nodes)} nodes: a static figure this large is unreadable; filter the network or raise "
                      f"max_nodes", stacklevel=2)
    g = nx.DiGraph()
    nodes = net.nodes.set_index("id")
    g.add_nodes_from(nodes.index)
    for e in net.edges.itertuples(index=False):
        g.add_edge(e.source_id, e.target_id, edge_type=e.edge_type, sign=int(e.sign))
    # keep each site near its protein: a weak tie used only for the layout
    layout_graph = g.to_undirected()
    for i, row in nodes.iterrows():
        if row["kind"] == "site" and row["uniprot"] in g:
            layout_graph.add_edge(i, row["uniprot"])
    if layout == "spring":
        pos = nx.spring_layout(layout_graph, seed=seed)
    elif layout == "kamada_kawai":
        pos = nx.kamada_kawai_layout(layout_graph)
    elif layout == "circular":
        pos = nx.circular_layout(layout_graph)
    else:
        raise ValueError(f"layout={layout!r}: spring, kamada_kawai or circular")

    if ax is None:
        fig, ax = plt.subplots(figsize=(8, 7))
    else:
        fig = ax.figure
    for kind, colour in NODE_COLOURS.items():
        ids = [i for i in g if nodes.loc[i, "kind"] == kind]
        ring = ["#e71d36" if nodes.loc[i, "in_input"] else "white" for i in ids]
        nx.draw_networkx_nodes(g, pos, nodelist=ids, node_color=colour, edgecolors=ring, linewidths=1.6,
                               node_size=260 if kind == "protein" else 90, ax=ax)
    for etype, colour in EDGE_COLOURS.items():
        es = [(u, v) for u, v, d in g.edges(data=True) if d["edge_type"] == etype]
        if not es:
            continue
        colours = ["#e71d36" if g.edges[u, v]["sign"] < 0 else colour for u, v in es]
        directed = etype in ("enzyme->site", "tf->gene")
        nx.draw_networkx_edges(g, pos, edgelist=es, edge_color=colours, arrows=directed, arrowsize=10, width=1.2,
                               style="solid" if directed else "dashed", ax=ax, node_size=200)
    if label:
        def text(i):
            row = nodes.loc[i]
            if label == "id" or not isinstance(row["gene"], str):
                return i
            return f"{row['gene']} {row['residue']}{row['position']}" if row["kind"] == "site" else row["gene"]
        nx.draw_networkx_labels(g, pos, labels={i: text(i) for i in g}, font_size=7, ax=ax)
    handles = [Line2D([], [], color=c, label=t) for t, c in EDGE_COLOURS.items() if (net.edges["edge_type"] == t).any()]
    handles += [Line2D([], [], marker="o", ls="", color=c, label=k) for k, c in NODE_COLOURS.items()]
    handles.append(Line2D([], [], marker="o", ls="", markerfacecolor="white", markeredgecolor="#e71d36", label="in input"))
    ax.legend(handles=handles, loc="best", fontsize=7, frameon=False)
    ax.set_title(title or f"{len(net.nodes)} nodes, {len(net.edges)} edges", fontsize=9)
    ax.set_axis_off()
    lic = net.manifest.get("licences", {})
    if lic.get("non_commercial"):
        ax.text(0.0, -0.02, "contains non-commercial data", transform=ax.transAxes, fontsize=6, color="#a3531f")
    if path is not None:
        fig.savefig(path, dpi=150, bbox_inches="tight")
    return fig
