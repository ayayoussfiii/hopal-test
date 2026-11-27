"""Briques communes : chargement du journal, arbres de processus JSON, métriques.

Un « modèle de processus » produit par un LLM est un arbre de processus
(sous-ensemble block-structured de POWL : séquence, choix, parallèle, boucle)
exprimé en JSON, converti en arbre pm4py puis en réseau de Petri.
"""
from __future__ import annotations

import json
import os
import re
import warnings
from dataclasses import dataclass, field
from pathlib import Path

os.environ.setdefault("PM4PY_SHOW_PROGRESS_BAR", "False")  # pas de barres de progression pm4py
warnings.filterwarnings("ignore")

import pandas as pd
import pm4py
from pm4py.objects.process_tree.obj import Operator, ProcessTree

ROOT = Path(__file__).resolve().parent.parent
CLEAN = ROOT / "data" / "clean" / "urgences_clean.csv"


# --------------------------------------------------------------------------- journal
def load_log(path: str | Path | None = None) -> pd.DataFrame:
    """Journal nettoyé -> DataFrame au format pm4py."""
    df = pd.read_csv(path or CLEAN, sep=";", parse_dates=["time:timestamp"])
    return pm4py.format_dataframe(
        df,
        case_id="case:concept:name",
        activity_key="concept:name",
        timestamp_key="time:timestamp",
    )


def log_summary(df: pd.DataFrame) -> dict:
    g = df.groupby("case:concept:name")
    dur = (g["time:timestamp"].max() - g["time:timestamp"].min()).dt.total_seconds() / 3600
    variants = pm4py.get_variants(df)
    return {
        "cas": g.ngroups,
        "evenements": len(df),
        "activites": df["concept:name"].nunique(),
        "variantes": len(variants),
        "duree_moyenne_h": round(dur.mean(), 2),
        "duree_mediane_h": round(dur.median(), 2),
    }


# --------------------------------------------------------------------------- modèles
@dataclass
class ModelCheck:
    """Résultat de la validation d'un arbre JSON proposé par un LLM."""

    tree: ProcessTree | None = None
    syntax_errors: list[str] = field(default_factory=list)  # JSON/structure invalide -> modèle inexploitable
    unknown_activities: list[str] = field(default_factory=list)  # activités inventées (remplacées par τ)
    missing_activities: list[str] = field(default_factory=list)  # activités du journal absentes du modèle
    repairs: list[str] = field(default_factory=list)  # corrections automatiques mineures

    @property
    def ok(self) -> bool:
        return self.tree is not None and not self.syntax_errors

    @property
    def n_errors(self) -> int:
        return len(self.syntax_errors) + len(self.unknown_activities) + len(self.missing_activities)


_OPS = {
    "sequence": Operator.SEQUENCE,
    "seq": Operator.SEQUENCE,
    "xor": Operator.XOR,
    "choice": Operator.XOR,
    "parallel": Operator.PARALLEL,
    "and": Operator.PARALLEL,
    "loop": Operator.LOOP,
}


def extract_json(text: str) -> object:
    """Extrait le premier objet JSON d'une réponse (blocs ``` tolérés)."""
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    cand = m.group(1) if m else text
    start = cand.find("{")
    if start < 0:
        raise ValueError("aucun objet JSON trouvé dans la réponse")
    depth, in_str, esc = 0, False, False
    for i in range(start, len(cand)):
        c = cand[i]
        if in_str:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                in_str = False
        elif c == '"':
            in_str = True
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return json.loads(cand[start : i + 1])
    raise ValueError("objet JSON non terminé (réponse tronquée ?)")


def build_tree(spec: object, activities: set[str]) -> ModelCheck:
    """Valide et convertit le JSON en ProcessTree pm4py.

    Format : {"operator": "sequence|xor|parallel|loop", "children": [...]}
             {"activity": "<nom exact>"}      feuille
             {"silent": true}                  feuille silencieuse (τ)
    """
    chk = ModelCheck()
    used: set[str] = set()

    def rec(node, parent, path):
        if not isinstance(node, dict):
            chk.syntax_errors.append(f"{path}: nœud non-objet ({type(node).__name__})")
            return None
        if "activity" in node:
            name = node["activity"]
            if not isinstance(name, str):
                chk.syntax_errors.append(f"{path}: 'activity' doit être une chaîne")
                return None
            if name not in activities:
                chk.unknown_activities.append(name)
                return ProcessTree(label=None, parent=parent)  # τ
            used.add(name)
            return ProcessTree(label=name, parent=parent)
        if node.get("silent"):
            return ProcessTree(label=None, parent=parent)
        op = str(node.get("operator", "")).lower()
        if op not in _OPS:
            chk.syntax_errors.append(f"{path}: opérateur inconnu {node.get('operator')!r}")
            return None
        kids = node.get("children")
        if not isinstance(kids, list) or not kids:
            chk.syntax_errors.append(f"{path}: 'children' manquant ou vide pour {op}")
            return None
        t = ProcessTree(operator=_OPS[op], parent=parent)
        for i, k in enumerate(kids):
            c = rec(k, t, f"{path}/{op}[{i}]")
            if c is None:
                return None
            t.children.append(c)
        if op == "loop":
            n = len(t.children)
            if n == 1:
                t.children.append(ProcessTree(label=None, parent=t))
                chk.repairs.append(f"{path}: loop à 1 enfant -> redo = τ")
            elif n > 2:
                # loop(do, redo1, redo2, ...) -> loop(do, xor(redo1, redo2, ...))
                redo = ProcessTree(operator=Operator.XOR, parent=t)
                for c in t.children[1:]:
                    c.parent = redo
                    redo.children.append(c)
                t.children = [t.children[0], redo]
                chk.repairs.append(f"{path}: loop à {n} enfants -> redo = xor des enfants 2..{n}")
        return t

    root = rec(spec, None, "$")
    if root is not None and not chk.syntax_errors:
        chk.tree = root
        chk.missing_activities = sorted(activities - used)
    return chk


def tree_to_text(spec_or_tree) -> str:
    return str(spec_or_tree)


# --------------------------------------------------------------------------- métriques
def evaluate_model(df: pd.DataFrame, net, im, fm) -> dict:
    """Fitness et précision par alignements, + variantes par rejeu de jetons."""
    out: dict = {}
    f = pm4py.fitness_alignments(df, net, im, fm)
    out["fitness"] = round(float(f["log_fitness"]), 4)
    out["traces_conformes_%"] = round(float(f["percentage_of_fitting_traces"]), 1)
    out["precision"] = round(float(pm4py.precision_alignments(df, net, im, fm)), 4)
    p, r = out["precision"], out["fitness"]
    out["f_score"] = round(2 * p * r / (p + r), 4) if (p + r) > 0 else 0.0
    # mesures complémentaires, plus rapides, par rejeu de jetons
    tf = pm4py.fitness_token_based_replay(df, net, im, fm)
    out["fitness_tbr"] = round(float(tf["log_fitness"]), 4)
    out["precision_tbr"] = round(float(pm4py.precision_token_based_replay(df, net, im, fm)), 4)
    out["places"] = len(net.places)
    out["transitions"] = len(net.transitions)
    out["arcs"] = len(net.arcs)
    return out


def discover_reference(df: pd.DataFrame, noise: float = 0.05):
    """Inductive Miner (IM si noise = 0, IMf sinon). Retourne (arbre, net, im, fm)."""
    tree = pm4py.discover_process_tree_inductive(df, noise_threshold=noise)
    net, im, fm = pm4py.convert_to_petri_net(tree)
    return tree, net, im, fm


def tree_size(tree: ProcessTree) -> int:
    return 1 + sum(tree_size(c) for c in tree.children)
