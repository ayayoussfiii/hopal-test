"""Interroge tous les LLM configurés (sans interface) et écrit la synthèse chiffrée.

Usage :  python -m src.run_llms [--repeats 3] [--models gemini llama claude gpt]
Les réponses brutes vont dans reponses_llm/, le tableau dans outputs/comparaison_llm.csv.
Les modèles dont la clé API est absente sont ignorés (signalé).
"""
import argparse

import pandas as pd

from . import llm
from .env import load_env
from .process import ROOT, discover_reference, evaluate_model, load_log


def main() -> None:
    load_env()
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeats", type=int, default=3, help="requêtes par modèle (variabilité)")
    ap.add_argument("--models", nargs="*", default=None, help="sous-chaînes des libellés (ex. gemini llama)")
    ap.add_argument("--temperature", type=float, default=0.0)
    a = ap.parse_args()

    df = load_log()
    prompt = llm.build_prompt(df)
    _, net, im, fm = discover_reference(df, 0.05)
    ref = evaluate_model(df, net, im, fm)
    rows = [{"Modèle": "Référence IMf 0.05", "Essai": 0, "Valide": True, "Erreurs totales": 0,
             "Fitness": ref["fitness"], "Précision": ref["precision"], "F-score": ref["f_score"]}]
    for n, spec in llm.baselines(df).items():
        _, m = llm.evaluate_spec(df, spec)
        rows.append({"Modèle": n, "Essai": 0, "Valide": True, "Erreurs totales": 0,
                     "Fitness": m["fitness"], "Précision": m["precision"], "F-score": m["f_score"]})
    for label, cfg in llm.default_llms().items():
        if a.models and not any(s.lower() in label.lower() for s in a.models):
            continue
        if cfg.key_env and not cfg.api_key() and "localhost" not in cfg.base_url:
            print(f"[ignoré] {label} : variable {cfg.key_env} absente")
            continue
        for i in range(1, a.repeats + 1):
            g = llm.generate(cfg, df, prompt, temperature=a.temperature if a.temperature else (0.0 if i == 1 else 0.7))
            if g.error:
                print(f"[erreur] {label} essai {i} : {g.error}")
                continue
            r = g.row(); r["Essai"] = i; r["Modèle"] = f"{label} [{cfg.model}]"
            rows.append(r)
            print(f"{label} essai {i} : F={r.get('Fitness')} P={r.get('Précision')} erreurs={r['Erreurs totales']}")
    t = pd.DataFrame(rows)
    (ROOT / "outputs").mkdir(exist_ok=True)
    t.to_csv(ROOT / "outputs" / "comparaison_llm.csv", index=False, sep=";")
    agg = t.groupby("Modèle", sort=False)[["Fitness", "Précision", "F-score", "Erreurs totales"]].agg(["mean", "std"]).round(4)
    agg.to_csv(ROOT / "outputs" / "comparaison_llm_agregee.csv", sep=";")
    print(agg.to_string())


if __name__ == "__main__":
    main()
