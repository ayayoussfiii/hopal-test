"""Tâche 2 – Modèle de référence (Inductive Miner) : découverte, figures, métriques.

Usage : python -m src.discovery
Écrit outputs/modele_reference_*.png, outputs/reference.json, outputs/reference_comparaison_bruit.csv
"""
from __future__ import annotations

import json

import pandas as pd
import pm4py

from .process import ROOT, discover_reference, evaluate_model, load_log, tree_size

OUT = ROOT / "outputs"
REFERENCE_NOISE = 0.05  # IMf : filtre les chemins très rares (< 5 %)


def main() -> None:
    OUT.mkdir(exist_ok=True)
    df = load_log()

    # Comparaison de quelques seuils de bruit pour justifier le choix de la référence
    rows = []
    for noise in (0.0, 0.02, 0.05, 0.1, 0.2):
        tree, net, im, fm = discover_reference(df, noise)
        m = evaluate_model(df, net, im, fm)
        rows.append({"bruit": noise, "variante": "IM" if noise == 0 else "IMf", **m, "taille_arbre": tree_size(tree)})
    cmp = pd.DataFrame(rows)
    cmp.to_csv(OUT / "reference_comparaison_bruit.csv", index=False)
    print(cmp[["variante", "bruit", "fitness", "precision", "f_score", "traces_conformes_%", "places", "transitions"]].to_string(index=False))

    # Modèle de référence retenu
    tree, net, im, fm = discover_reference(df, REFERENCE_NOISE)
    metrics = evaluate_model(df, net, im, fm)
    pm4py.save_vis_petri_net(net, im, fm, str(OUT / "modele_reference_petri.png"))
    pm4py.save_vis_process_tree(tree, str(OUT / "modele_reference_arbre.png"))
    (OUT / "reference.json").write_text(
        json.dumps(
            {"algorithme": "Inductive Miner infrequent (IMf)", "bruit": REFERENCE_NOISE,
             "arbre": str(tree), "metriques": metrics},
            indent=2, ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    print("\nRéférence retenue :", str(tree))
    print(metrics)


if __name__ == "__main__":
    main()
