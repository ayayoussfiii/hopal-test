"""Tâche 3 – Interrogation des LLM et construction du modèle.

Fournisseurs pris en charge (HTTP direct, sans SDK) :
  - "openai"    : API compatible OpenAI (OpenAI, Groq, Mistral, OpenRouter, Ollama local…)
  - "anthropic" : API Messages d'Anthropic
  - "gemini"    : API Google Generative Language
Les clés se lisent dans l'environnement (voir .env.example). Les noms de modèles
sont modifiables dans l'interface ou via les variables d'environnement.
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from datetime import datetime

import pandas as pd
import pm4py
import requests

from .process import ROOT, ModelCheck, build_tree, evaluate_model, extract_json, tree_size

RESP_DIR = ROOT / "reponses_llm"


@dataclass
class LLMConfig:
    label: str
    provider: str  # openai | anthropic | gemini
    model: str
    base_url: str = ""
    key_env: str = ""
    family: str = ""
    note: str = ""

    def api_key(self) -> str:
        return os.environ.get(self.key_env, "") if self.key_env else ""


def default_llms() -> dict[str, LLMConfig]:
    """Deux familles / tailles différentes + un modèle propriétaire de pointe en option."""
    cfgs = [
        LLMConfig(
            "Gemini Flash (Google, propriétaire, taille moyenne)", "gemini",
            os.environ.get("GEMINI_MODEL", "gemini-3.8-flash"), key_env="GEMINI_API_KEY",
            family="Google Gemini", note="Famille évaluée dans l'article de Kourani et al.",
        ),
        LLMConfig(
            "GPT-OSS 20B (OpenAI, open-weight, petit)", "openai",
            os.environ.get("QWEN_MODEL", "openai/gpt-oss-20b"),
            base_url=os.environ.get("LLAMA_BASE_URL", "https://api.groq.com/openai/v1"),
            key_env="GROQ_API_KEY", family="OpenAI gpt-oss",
            note="Via Groq (gratuit). En local : LLAMA_BASE_URL=http://localhost:11434/v1, QWEN_MODEL=llama3.1:8b, pas de clé.",
        ),
        LLMConfig(
            "Claude Sonnet (Anthropic, propriétaire, grand)", "anthropic",
            os.environ.get("CLAUDE_MODEL", "claude-sonnet-4-5"), key_env="ANTHROPIC_API_KEY",
            family="Anthropic Claude", note="Optionnel (3e modèle).",
        ),
        LLMConfig(
            "GPT (OpenAI, propriétaire)", "openai",
            os.environ.get("OPENAI_MODEL", "gpt-4o-mini"),
            base_url="https://api.openai.com/v1", key_env="OPENAI_API_KEY",
            family="OpenAI GPT", note="Optionnel.",
        ),
    ]
    cfgs.append(LLMConfig(
        "Qwen (Alibaba, open-weight, moyen)", "openai",
        os.environ.get("QWEN_MODEL", "qwen/qwen3.8-27b"),
        base_url="https://api.groq.com/openai/v1",
        key_env="GROQ_API_KEY", family="Alibaba Qwen",
        note="Via Groq. Famille et taille differentes de GPT-OSS 20B.",
    ))
    return {c.label: c for c in cfgs}


# --------------------------------------------------------------------------- appels HTTP
class LLMError(RuntimeError):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


def _chat_once(cfg: LLMConfig, messages: list[dict], temperature: float = 0.0, max_tokens: int = 6000, timeout: int = 600) -> dict:
    """Envoie une conversation [{'role','content'}] (+ éventuel message 'system'), retourne texte et usage."""
    key = cfg.api_key()
    if cfg.key_env and not key and not (cfg.provider == "openai" and "localhost" in cfg.base_url):
        raise LLMError(f"Clé API absente : définir {cfg.key_env}.")
    system = "\n".join(m["content"] for m in messages if m["role"] == "system")
    turns = [m for m in messages if m["role"] != "system"]
    t0 = time.time()
    try:
        if cfg.provider == "openai":
            r = requests.post(
                cfg.base_url.rstrip("/") + "/chat/completions",
                headers={"Authorization": f"Bearer {key}"} if key else {},
                json={"model": cfg.model, "messages": messages, "temperature": temperature, "max_tokens": max_tokens},
                timeout=timeout,
            )
            r.raise_for_status()
            j = r.json()
            text = j["choices"][0]["message"]["content"] or ""
            u = j.get("usage", {})
            usage = (u.get("prompt_tokens"), u.get("completion_tokens"))
        elif cfg.provider == "anthropic":
            r = requests.post(
                "https://api.anthropic.com/v1/messages",
                headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
                json={"model": cfg.model, "system": system, "messages": turns, "temperature": temperature, "max_tokens": max_tokens},
                timeout=timeout,
            )
            r.raise_for_status()
            j = r.json()
            text = "".join(b.get("text", "") for b in j["content"])
            usage = (j.get("usage", {}).get("input_tokens"), j.get("usage", {}).get("output_tokens"))
        elif cfg.provider == "gemini":
            r = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{cfg.model}:generateContent",
                headers={"x-goog-api-key": key},
                json={
                    "systemInstruction": {"parts": [{"text": system}]},
                    "contents": [
                        {"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]}
                        for m in turns
                    ],
                    "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens},
                },
                timeout=timeout,
            )
            r.raise_for_status()
            j = r.json()
            text = "".join(p.get("text", "") for p in j["candidates"][0]["content"]["parts"])
            u = j.get("usageMetadata", {})
            usage = (u.get("promptTokenCount"), u.get("candidatesTokenCount"))
        else:
            raise LLMError(f"fournisseur inconnu : {cfg.provider}")
    except requests.HTTPError as e:
        raise LLMError(f"HTTP {e.response.status_code} : {e.response.text[:300]}", status=e.response.status_code) from e
    except requests.RequestException as e:
        raise LLMError(f"Erreur réseau : {e}") from e
    except (KeyError, IndexError) as e:
        raise LLMError(f"Réponse inattendue du fournisseur : {e}") from e
    return {"text": text, "tokens_in": usage[0], "tokens_out": usage[1], "secondes": round(time.time() - t0, 2)}


RETRY_STATUS = {429, 500, 502, 503, 504}
RETRY_WAITS = (5, 15, 30, 60)


def chat(cfg: LLMConfig, messages: list[dict], temperature: float = 0.0, max_tokens: int = 6000, timeout: int = 600) -> dict:
    """Comme _chat_once, avec reessais automatiques sur les erreurs temporaires (429, 5xx)."""
    for attente in (*RETRY_WAITS, None):
        try:
            return _chat_once(cfg, messages, temperature, max_tokens, timeout)
        except LLMError as e:
            if e.status not in RETRY_STATUS or attente is None:
                raise
            time.sleep(attente)


# --------------------------------------------------------------------------- prompt
def _variants(df: pd.DataFrame) -> list[tuple[tuple[str, ...], int]]:
    """[(séquence d'activités, nombre de cas)] triées par fréquence décroissante."""
    v = df.sort_values(["case:concept:name", "time:timestamp"]).groupby("case:concept:name")["concept:name"].apply(tuple).value_counts()
    return [(tr, int(c)) for tr, c in v.items()]


SYSTEM = (
    "Tu es un expert en process mining et en modélisation de processus hospitaliers. "
    "Tu réponds uniquement par un objet JSON valide, sans commentaire."
)

SCHEMA_HELP = """Format de sortie : un arbre de processus en JSON.
- Feuille activité : {"activity": "<nom EXACT tel qu'écrit dans la liste>"}
- Feuille silencieuse (étape optionnelle ou saut) : {"silent": true}
- Nœud : {"operator": "sequence" | "xor" | "parallel" | "loop", "children": [ ... ]}
  * sequence : enfants exécutés dans l'ordre
  * xor : un seul enfant est exécuté (pour rendre une étape optionnelle : xor avec {"silent": true})
  * parallel : tous les enfants sont exécutés, dans n'importe quel ordre
  * loop : exactement 2 enfants [corps, retour] ; le corps s'exécute, puis éventuellement (retour, corps) se répète

Exemple (hors sujet, pour illustrer le format) :
{"operator":"sequence","children":[{"activity":"A"},{"operator":"xor","children":[{"activity":"B"},{"silent":true}]},{"operator":"parallel","children":[{"activity":"C"},{"activity":"D"}]},{"activity":"E"}]}"""


def build_prompt(df: pd.DataFrame, top_variants: int = 15, with_dfg: bool = True) -> str:
    """Contexte transmis au LLM : activités + fréquences, variantes principales, relations de suivi directes."""
    acts = df["concept:name"].value_counts()
    n_cases = df["case:concept:name"].nunique()
    variants = _variants(df)
    first = df.groupby("case:concept:name")["concept:name"].first().value_counts()
    last = df.groupby("case:concept:name")["concept:name"].last().value_counts()

    L = [f"Voici un journal d'événements de {n_cases} passages aux urgences ({len(df)} événements).", ""]
    L.append("Activités (nombre d'événements) :")
    L += [f"- {a} : {c}" for a, c in acts.items()]
    L.append("")
    L.append(f"Les {top_variants} variantes les plus fréquentes (nombre de cas : séquence), "
             f"couvrant {100 * sum(c for _, c in variants[:top_variants]) / n_cases:.0f} % des cas ; il existe {len(variants)} variantes au total :")
    for tr, c in variants[:top_variants]:
        L.append(f"- {c} : " + " → ".join(tr))
    L.append("")
    L.append("Activités de début de trace : " + ", ".join(f"{a} ({c})" for a, c in first.items()))
    L.append("Activités de fin de trace : " + ", ".join(f"{a} ({c})" for a, c in last.items()))
    if with_dfg:
        dfg, _, _ = pm4py.discover_dfg(df)
        L.append("")
        L.append("Relations « directement suivi par » (fréquence ≥ 20) :")
        for (a, b), c in sorted(dfg.items(), key=lambda kv: -kv[1]):
            if c >= 20:
                L.append(f"- {a} → {b} : {c}")
    L += [
        "",
        "Tâche : construis le modèle de processus qui décrit le mieux ce journal. Il doit rejouer "
        "la grande majorité des traces (fitness élevée) sans autoriser des comportements absents du "
        "journal (précision élevée).",
        "Règles : n'utilise QUE les noms d'activités listés ci-dessus, orthographiés à l'identique ; "
        "n'invente aucune activité ; chaque activité doit apparaître dans le modèle ; "
        "ne reproduis pas simplement la liste des variantes : généralise avec séquence, choix, parallèle et boucle.",
        "",
        SCHEMA_HELP,
    ]
    return "\n".join(L)


# --------------------------------------------------------------------------- génération
@dataclass
class Generation:
    label: str
    model: str
    prompt: str
    attempts: list[dict] = field(default_factory=list)  # {text, erreurs, secondes, tokens…}
    check: ModelCheck | None = None
    spec: object = None
    error: str = ""
    metrics: dict = field(default_factory=dict)
    path: str = ""

    def row(self) -> dict:
        c = self.check
        r = {
            "Modèle": self.label,
            "Valide": bool(c and c.ok),
            "Tentatives": len(self.attempts),
            "Erreurs de format (avant réparation)": sum(len(a.get("erreurs", [])) for a in self.attempts[:-1]) + (len(c.syntax_errors) if c else 0),
            "Activités inventées": len(c.unknown_activities) if c else None,
            "Activités manquantes": len(c.missing_activities) if c else None,
            "Erreurs totales": (len(c.syntax_errors) + len(c.unknown_activities) + len(c.missing_activities)) if c else None,
            "Latence (s)": round(sum(a.get("secondes", 0) for a in self.attempts), 1),
            "Tokens sortie": sum(a.get("tokens_out") or 0 for a in self.attempts),
        }
        m = self.metrics
        r.update({
            "Fitness": m.get("fitness"), "Précision": m.get("precision"), "F-score": m.get("f_score"),
            "Traces conformes (%)": m.get("traces_conformes_%"), "Taille (nœuds)": m.get("taille_arbre"),
        })
        return r


def generate(cfg: LLMConfig, df: pd.DataFrame, prompt: str, max_retries: int = 2, temperature: float = 0.0, save: bool = True) -> Generation:
    """Interroge le LLM, valide le JSON ; en cas d'erreur renvoie le message d'erreur au LLM (max_retries fois),
    comme la boucle de correction décrite dans l'article."""
    activities = set(df["concept:name"].unique())
    g = Generation(cfg.label, cfg.model, prompt)
    msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]
    for attempt in range(max_retries + 1):
        try:
            resp = chat(cfg, msgs, temperature=temperature)
        except LLMError as e:
            g.error = str(e)
            return g
        errs: list[str] = []
        check = None
        try:
            spec = extract_json(resp["text"])
            check = build_tree(spec, activities)
            errs = list(check.syntax_errors)
            g.spec = spec
        except (ValueError, json.JSONDecodeError) as e:
            errs = [f"JSON invalide : {e}"]
        g.attempts.append({**resp, "erreurs": errs})
        g.check = check or ModelCheck(syntax_errors=errs)
        if not errs:
            break
        msgs += [
            {"role": "assistant", "content": resp["text"]},
            {"role": "user", "content": "Ton modèle est invalide :\n- " + "\n- ".join(errs) + "\nCorrige-le et renvoie uniquement le JSON complet."},
        ]
    if g.check and g.check.ok:
        net, im, fm = pm4py.convert_to_petri_net(g.check.tree)
        g.metrics = evaluate_model(df, net, im, fm)
        g.metrics["taille_arbre"] = tree_size(g.check.tree)
    if save:
        save_generation(g)
    return g


def save_generation(g: Generation) -> None:
    RESP_DIR.mkdir(exist_ok=True)
    safe = "".join(ch if ch.isalnum() else "_" for ch in g.model)
    p = RESP_DIR / f"{datetime.now():%Y%m%d_%H%M%S}_{safe}.json"
    p.write_text(
        json.dumps(
            {
                "modele": g.label, "id_modele": g.model, "prompt": g.prompt,
                "tentatives": g.attempts, "arbre_json": g.spec,
                "valide": bool(g.check and g.check.ok),
                "erreurs": {
                    "syntaxe": g.check.syntax_errors if g.check else [],
                    "activites_inventees": g.check.unknown_activities if g.check else [],
                    "activites_manquantes": g.check.missing_activities if g.check else [],
                    "reparations": g.check.repairs if g.check else [],
                },
                "metriques": g.metrics, "erreur_appel": g.error,
            },
            indent=2, ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    g.path = str(p.relative_to(ROOT))


# --------------------------------------------------------------------------- lignes de base sans LLM
def baselines(df: pd.DataFrame) -> dict[str, dict]:
    """Deux modèles triviaux pour situer les LLM : séquence unique et « fleur »."""
    acts = sorted(df["concept:name"].unique())
    top = list(_variants(df)[0][0])
    seq = {"operator": "sequence", "children": [{"activity": a} for a in top]}
    flower = {"operator": "loop", "children": [{"silent": True}, {"operator": "xor", "children": [{"activity": a} for a in acts]}]}
    return {"Base : variante la plus fréquente": seq, "Base : modèle « fleur »": flower}


def evaluate_spec(df: pd.DataFrame, spec: dict) -> tuple[ModelCheck, dict]:
    chk = build_tree(spec, set(df["concept:name"].unique()))
    net, im, fm = pm4py.convert_to_petri_net(chk.tree)
    m = evaluate_model(df, net, im, fm)
    m["taille_arbre"] = tree_size(chk.tree)
    return chk, m

