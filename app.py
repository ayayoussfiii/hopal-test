"""Application Streamlit – comparaison de LLM pour la découverte de modèles de processus.

Lancer :  streamlit run app.py
"""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pandas as pd
import pm4py
import streamlit as st

from src import llm
from src.env import load_env
from src.process import CLEAN, discover_reference, evaluate_model, load_log, log_summary, tree_size

load_env()
st.set_page_config(page_title="HOPAL – LLM et modèles de processus", layout="wide")


# --------------------------------------------------------------------------- utilitaires
def render_net(net, im, fm) -> bytes:
    with tempfile.TemporaryDirectory() as d:
        p = str(Path(d) / "m.png")
        pm4py.save_vis_petri_net(net, im, fm, p)
        return Path(p).read_bytes()


def render_tree(tree) -> bytes:
    with tempfile.TemporaryDirectory() as d:
        p = str(Path(d) / "t.png")
        pm4py.save_vis_process_tree(tree, p)
        return Path(p).read_bytes()


@st.cache_data(show_spinner="Chargement du journal…")
def get_log(path: str, mtime: float):
    df = load_log(path)
    return df, log_summary(df)


@st.cache_data(show_spinner="Découverte du modèle de référence et calcul des métriques…")
def get_reference(path: str, mtime: float, noise: float):
    df = load_log(path)
    tree, net, im, fm = discover_reference(df, noise)
    m = evaluate_model(df, net, im, fm)
    m["taille_arbre"] = tree_size(tree)
    return str(tree), render_net(net, im, fm), m


def ss(key, default):
    if key not in st.session_state:
        st.session_state[key] = default
    return st.session_state[key]


def explain_error(msg) -> str:
    m = str(msg)
    if "429" in m:
        return ("Quota du fournisseur atteint (erreur 429). Gemini : palier gratuit limité à 20 requêtes par jour. "
                "Choisissez GPT-OSS 20B ou Qwen (via Groq), ou réessayez plus tard.\n\nDétail : " + m[:300])
    if "404" in m or "model_not_found" in m:
        return "Modèle introuvable chez le fournisseur : vérifiez l'identifiant du modèle dans la barre latérale.\n\nDétail : " + m[:300]
    if "Clé API absente" in m or "401" in m:
        return "Clé API absente ou invalide : la définir dans .env ou la coller dans la barre latérale.\n\nDétail : " + m[:300]
    if "timed out" in m.lower():
        return "Délai dépassé : le fournisseur n'a pas répondu à temps. Réessayez.\n\nDétail : " + m[:300]
    return m


# --------------------------------------------------------------------------- barre latérale
st.sidebar.header("Journal")
up = st.sidebar.file_uploader("Journal nettoyé (CSV « ; »)", type="csv")
if up is not None:
    tmp = Path(tempfile.gettempdir()) / "hopal_journal_charge.csv"
    tmp.write_bytes(up.getvalue())
    log_path = tmp
else:
    log_path = CLEAN
if not Path(log_path).exists():
    st.error("Journal nettoyé introuvable : lancer d'abord `python -m src.cleaning` (voir README).")
    st.stop()

noise = st.sidebar.slider("Référence : seuil de bruit de l'Inductive Miner (0 = IM, > 0 = IMf)", 0.0, 0.5, 0.05, 0.01)

st.sidebar.header("LLM")
llms = llm.default_llms()
names = list(llms)
pref = next((i for i, n in enumerate(names) if "GPT-OSS" in n), None)
if pref is None:
    pref = next((i for i, n in enumerate(names) if llms[n].api_key()), 0)
choice = st.sidebar.selectbox("Modèle", names, index=pref)
cfg = llms[choice]
cfg.model = st.sidebar.text_input("Identifiant du modèle (modifiable)", cfg.model)
if cfg.base_url:
    cfg.base_url = st.sidebar.text_input("URL de l'API", cfg.base_url)
st.sidebar.caption(f"Famille : {cfg.family}. {cfg.note}")
if "Google" in cfg.family:
    st.sidebar.warning("Gemini : palier gratuit limité à 20 requêtes par jour et par modèle (erreur 429 ensuite). "
                       "Les résultats fournis utilisent GPT-OSS 20B et Qwen via Groq.")
if cfg.key_env:
    has_key = bool(cfg.api_key())
    st.sidebar.write(("✅" if has_key else "⚠️") + f" variable `{cfg.key_env}` " + ("définie" if has_key else "absente"))
key_in = st.sidebar.text_input("…ou coller une clé API (non enregistrée)", type="password")
if key_in and cfg.key_env:
    import os
    os.environ[cfg.key_env] = key_in
top_v = st.sidebar.slider("Variantes données dans le prompt", 5, 40, 15)
with_dfg = st.sidebar.checkbox("Inclure les relations « suivi direct »", True)
retries = st.sidebar.slider("Corrections automatiques (renvoi de l'erreur au LLM)", 0, 4, 2)
temp = st.sidebar.slider("Température", 0.0, 1.0, 0.7, 0.1)

# --------------------------------------------------------------------------- 1. journal + référence
mtime = Path(log_path).stat().st_mtime
df, summ = get_log(str(log_path), mtime)
st.title("Quel LLM construit le modèle de processus le plus fidèle au journal ?")
st.caption("1. journal nettoyé et modèle de référence · 2. interroger un ou plusieurs LLM en direct · "
           "3. tableau comparatif chiffré, avec les résultats enregistrés du run complet (3 essais par modèle).")

st.header("1. Journal et modèle de référence")
c = st.columns(6)
for col, (k, v) in zip(c, [("Cas", summ["cas"]), ("Événements", summ["evenements"]), ("Activités", summ["activites"]),
                           ("Variantes", summ["variantes"]), ("Durée moy. (h)", summ["duree_moyenne_h"]),
                           ("Durée méd. (h)", summ["duree_mediane_h"])]):
    col.metric(k, v)

ref_text, ref_png, ref_m = get_reference(str(log_path), mtime, noise)
a, b, c2, d = st.columns(4)
a.metric("Fitness (alignements)", ref_m["fitness"])
b.metric("Précision (alignements)", ref_m["precision"])
c2.metric("F-score", ref_m["f_score"])
d.metric("Traces conformes", f"{ref_m['traces_conformes_%']} %")
st.image(ref_png, caption=f"Réseau de Petri – {'Inductive Miner' if noise == 0 else f'Inductive Miner infrequent, bruit {noise}'}")
with st.expander("Arbre de processus de référence (texte)"):
    st.code(ref_text)

# --------------------------------------------------------------------------- 2. interroger un LLM
st.header("2. Interroger un LLM")
prompt = llm.build_prompt(df, top_variants=top_v, with_dfg=with_dfg)
with st.expander(f"Prompt envoyé ({len(prompt)} caractères)"):
    st.text(prompt)

results: dict = ss("results", {})


def run_one(c):
    with st.spinner(f"Appel de {c.model}…"):
        g = llm.generate(c, df, prompt, max_retries=retries, temperature=temp)
    k = f"{c.label} [{c.model}]"
    if g.error:
        st.error(f"{c.label} : " + explain_error(g.error))
        return False
    results[k] = g
    st.session_state["last"] = k
    return True


if st.button(f"Interroger {cfg.model}", type="primary"):
    run_one(cfg)

groq_default = [n for n in names if llms[n].key_env == "GROQ_API_KEY" and llms[n].api_key()]
multi = st.multiselect("…ou interroger plusieurs modèles à la suite", names, default=groq_default)
if st.button("Interroger les modèles sélectionnés") and multi:
    for n in multi:
        run_one(llms[n])

last = st.session_state.get("last")
if last in results:
    g = results[last]
    st.subheader(f"Réponse de {g.model}")
    if g.check and g.check.ok:
        m = g.metrics
        x = st.columns(5)
        x[0].metric("Fitness", m["fitness"], f"{m['fitness'] - ref_m['fitness']:+.4f} vs réf.")
        x[1].metric("Précision", m["precision"], f"{m['precision'] - ref_m['precision']:+.4f} vs réf.")
        x[2].metric("F-score", m["f_score"], f"{m['f_score'] - ref_m['f_score']:+.4f} vs réf.")
        x[3].metric("Erreurs", g.row()["Erreurs totales"])
        x[4].metric("Tentatives", len(g.attempts))
        net, im, fm = pm4py.convert_to_petri_net(g.check.tree)
        st.image(render_net(net, im, fm), caption="Réseau de Petri du modèle proposé")
        if g.check.unknown_activities:
            st.warning("Activités inventées (remplacées par τ) : " + ", ".join(g.check.unknown_activities))
        if g.check.missing_activities:
            st.warning("Activités du journal absentes du modèle : " + ", ".join(g.check.missing_activities))
        if g.check.repairs:
            st.info("Réparations automatiques : " + " ; ".join(g.check.repairs))
    else:
        st.error("Le LLM n'a pas produit de modèle valide après toutes les tentatives.")
    for i, att in enumerate(g.attempts, 1):
        with st.expander(f"Tentative {i} – {att['secondes']} s, {att.get('tokens_out')} tokens en sortie"
                         + (f" – {len(att['erreurs'])} erreur(s)" if att["erreurs"] else " – valide")):
            if att["erreurs"]:
                st.write(att["erreurs"])
            st.code(att["text"], language="json")
    if g.path:
        st.caption(f"Réponse enregistrée : `{g.path}`")

# --------------------------------------------------------------------------- 3. comparaison
st.header("3. Comparaison avec le modèle de référence")
rows = [{"Modèle": f"Référence IM{'f' if noise else ''} (bruit {noise})", "Valide": True, "Tentatives": None,
         "Erreurs totales": 0, "Fitness": ref_m["fitness"], "Précision": ref_m["precision"],
         "F-score": ref_m["f_score"], "Traces conformes (%)": ref_m["traces_conformes_%"],
         "Taille (nœuds)": ref_m["taille_arbre"]}]
for n, spec in llm.baselines(df).items():
    _, bm = llm.evaluate_spec(df, spec)
    rows.append({"Modèle": n, "Valide": True, "Erreurs totales": 0, "Fitness": bm["fitness"], "Précision": bm["precision"],
                 "F-score": bm["f_score"], "Traces conformes (%)": bm["traces_conformes_%"], "Taille (nœuds)": bm["taille_arbre"]})
for key, g in results.items():
    r = g.row()
    r["Modèle"] = key
    rows.append(r)
table = pd.DataFrame(rows)
st.dataframe(table, hide_index=True)
if len(table) > 1:
    chart_df = table.set_index("Modèle")[["Fitness", "Précision", "F-score"]]
    try:
        st.bar_chart(chart_df, stack=False)
    except TypeError:
        st.bar_chart(chart_df)
st.download_button("Télécharger le tableau (CSV)", table.to_csv(index=False, sep=";").encode("utf-8"), "comparaison.csv")
saved = Path(__file__).parent / "outputs" / "comparaison_llm_agregee.csv"
if saved.exists():
    st.subheader("Résultats enregistrés du run complet (python -m src.run_llms, moyenne et écart-type sur 3 essais)")
    try:
        st.dataframe(pd.read_csv(saved, sep=";", header=[0, 1], index_col=0, encoding="utf-8"))
    except Exception:
        st.text(saved.read_text(encoding="utf-8"))
st.caption("Fitness et précision : alignements pm4py sur le journal nettoyé. Erreurs = erreurs de format + activités inventées + activités manquantes. "
           "Les lignes « Base » sont deux modèles triviaux, sans LLM, pour situer les résultats.")


