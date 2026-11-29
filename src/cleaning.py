"""Tâche 1 – Nettoyage du journal des urgences.

Usage :
    python -m src.cleaning            # lit data/raw, écrit data/clean + outputs/

Chaque anomalie est mesurée sur le fichier BRUT (nombre de lignes concernées),
puis traitée dans un ordre précis. Le tableau final est écrit dans
outputs/anomalies.csv et outputs/anomalies.md.
"""
from __future__ import annotations

import sys

import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw" / "urgences_journal.csv"
CLEAN = ROOT / "data" / "clean" / "urgences_clean.csv"
OUT = ROOT / "outputs"

# Libellés d'activité : variante observée -> libellé canonique
CANON = {
    "Consult. médicale": "Consultation médicale",
    "Consultation medicale": "Consultation médicale",
    "Bio": "Biologie",
    "Prélèvement biologie": "Biologie",
    "Triage": "Tri IAO",
    "tri iao": "Tri IAO",
    "TRI_IAO": "Tri IAO",
    "IMAGERIE": "Imagerie",
    "imagerie": "Imagerie",
    "Radiologie": "Imagerie",
}
TEST_ACTIVITY = "TEST_SYSTEME"
END_ACTIVITIES = {
    "Sortie domicile",
    "Hospitalisation",
    "Transfert autre établissement",
    "Départ sans avis",
}
UNKNOWN_RESOURCE = "INCONNU"


def load_raw(path: Path = RAW) -> pd.DataFrame:
    return pd.read_csv(path, sep=";", dtype=str, keep_default_na=False)


def parse_timestamps(s: pd.Series) -> pd.Series:
    """Deux formats coexistent : ISO (AAAA-MM-JJ hh:mm:ss) et français (JJ/MM/AAAA hh:mm)."""
    out = pd.Series(pd.NaT, index=s.index, dtype="datetime64[ns]")
    iso = s.str.match(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$")
    fr = s.str.match(r"^\d{2}/\d{2}/\d{4} \d{2}:\d{2}$")
    out[iso] = pd.to_datetime(s[iso], format="%Y-%m-%d %H:%M:%S")
    out[fr] = pd.to_datetime(s[fr], format="%d/%m/%Y %H:%M")
    return out


def clean(raw: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Retourne (journal propre, tableau des anomalies)."""
    rows: list[dict] = []

    def log(anomalie, n, traitement, raison, nature):
        rows.append(
            {
                "anomalie": anomalie,
                "lignes_concernees": int(n),
                "traitement": traitement,
                "nature": nature,
                "raison": raison,
            }
        )

    df = raw.copy()
    df["_row"] = range(len(df))
    n0 = len(df)

    # ---- 1. Espaces parasites ------------------------------------------------
    n = (df.sejour_id != df.sejour_id.str.strip()).sum()
    log("Espaces parasites dans sejour_id", n, "Correction (strip)", "Un même séjour serait sinon scindé en deux cas.", "correction")
    df["sejour_id"] = df.sejour_id.str.strip()

    n = (df.activite != df.activite.str.strip()).sum()
    log("Espaces parasites dans activite", n, "Correction (strip)", "'Tri IAO ' et 'Tri IAO' seraient deux activités distinctes.", "correction")
    df["activite"] = df.activite.str.strip()

    # ---- 2. Libellés d'activité hétérogènes -----------------------------------
    n = df.activite.isin(CANON).sum()
    detail = ", ".join(f"{k}→{v}" for k, v in CANON.items())
    log(
        "Variantes de libellés d'activité (casse, accents, abréviations, synonymes)",
        n,
        "Correction (table de correspondance)",
        f"Même activité métier écrite de plusieurs façons ; fusionner évite de gonfler artificiellement le nombre d'activités et de variantes. Table : {detail}.",
        "correction",
    )
    df["activite"] = df.activite.replace(CANON)

    # ---- 3. Événements de test technique ---------------------------------------
    mask = df.activite == TEST_ACTIVITY
    log(
        "Événements techniques 'TEST_SYSTEME' (ressource ADMIN_SIH)",
        mask.sum(),
        "Suppression",
        "Événement du système d'information, pas une activité de soins ; absent du processus réel.",
        "suppression",
    )
    df = df[~mask]

    # ---- 4. Horodatages -------------------------------------------------------
    df["horodatage_dt"] = parse_timestamps(df.horodatage)
    fr = df.horodatage.str.match(r"^\d{2}/\d{2}/\d{4} \d{2}:\d{2}$")
    log(
        "Horodatage au format JJ/MM/AAAA hh:mm (au lieu de ISO avec secondes)",
        fr.sum(),
        "Correction (conversion ; secondes = 00)",
        "Format sans ambiguïté (jours > 12 présents, ex. 30/01/2026) donc lu en JJ/MM ; la précision à la minute suffit pour ordonner des événements espacés de plusieurs minutes.",
        "correction",
    )
    miss_ts = df.horodatage_dt.isna()
    # Contrôle : seuls les formats connus ou le vide sont acceptés.
    assert (df.horodatage[miss_ts] == "").all(), "format d'horodatage inattendu"

    # ---- 5. Doublons exacts (après normalisation) ------------------------------
    # La clé ignore ressource/ccmu : une copie peut avoir ces champs vides.
    # On garde de préférence la copie la plus complète.
    key = ["sejour_id", "activite", "horodatage_dt"]
    sub = df[~miss_ts].copy()
    sub["_vide"] = (sub.ressource == "").astype(int) + (sub.ccmu == "").astype(int)
    sub = sub.sort_values(["_vide", "_row"])
    dup = sub.duplicated(key, keep="first")
    log(
        "Doublons (même séjour, activité et instant)",
        dup.sum(),
        "Suppression (copie la plus complète conservée)",
        "Double enregistrement du même événement ; compter deux fois fausserait fréquences et durées.",
        "suppression",
    )
    df = df.drop(index=sub.index[dup])

    # ---- 6. Horodatage manquant -----------------------------------------------
    miss_ts = df.horodatage_dt.isna()
    cas_sans_date = df.loc[miss_ts, "sejour_id"].unique()
    n_avant = len(df)
    df = df[~df.sejour_id.isin(cas_sans_date)]
    log(
        "Horodatage manquant",
        miss_ts.sum(),
        f"Suppression du séjour entier : {len(cas_sans_date)} séjours, {n_avant - len(df)} lignes retirées au total (dont les {miss_ts.sum()} lignes sans date)",
        "Sans date, l'événement ne peut pas être placé dans la trace et on refuse d'inventer une heure. Garder le séjour amputé de cet événement créerait une trace tronquée (étape manquante) qui fausserait la découverte du modèle ; on retire donc tout le séjour.",
        "suppression",
    )

    # ---- 7. Ressource manquante -----------------------------------------------
    blank_res = df.ressource == ""
    # Activités servies par une seule ressource -> imputation certaine
    res_by_act = (
        df[~blank_res].groupby("activite").ressource.agg(lambda s: sorted(set(s)))
    )
    unique_res = {a: r[0] for a, r in res_by_act.items() if len(r) == 1}
    imputable = blank_res & df.activite.isin(unique_res)
    df.loc[imputable, "ressource"] = df.loc[imputable, "activite"].map(unique_res)
    still = df.ressource == ""
    df.loc[still, "ressource"] = UNKNOWN_RESOURCE
    log(
        "Ressource manquante",
        blank_res.sum(),
        f"Correction si l'activité n'a qu'une ressource possible ({imputable.sum()} lignes : BOX, LABO, SEC_SORTIE, BED_MANAGER…) ; sinon conservation avec la valeur '{UNKNOWN_RESOURCE}' ({still.sum()} lignes)",
        "Une activité à ressource unique permet de déduire la valeur sans risque ; pour les pools (MED_x, IAO_x, AGT_ACC_x…) on n'invente pas de personne, mais l'événement reste utile au modèle de contrôle de flux.",
        "correction/conservation",
    )

    # ---- 8. CCMU manquant -----------------------------------------------------
    blank_ccmu = df.ccmu == ""
    per_case = df[~blank_ccmu].groupby("sejour_id").ccmu.agg(lambda s: s.mode().iat[0])
    # Contrôle : le CCMU est constant au sein d'un séjour
    assert (df[~blank_ccmu].groupby("sejour_id").ccmu.nunique() == 1).all()
    fill = df.loc[blank_ccmu, "sejour_id"].map(per_case)
    df.loc[blank_ccmu, "ccmu"] = fill.fillna("").values
    left = (df.ccmu == "").sum()
    log(
        "CCMU manquant",
        blank_ccmu.sum(),
        f"Correction par propagation depuis les autres lignes du séjour ({blank_ccmu.sum() - left} lignes) ; {left} ligne(s) laissée(s) vide(s)",
        "Le CCMU est une propriété du séjour (constante sur toutes ses lignes dans les données) : la valeur est connue ailleurs dans le même cas.",
        "correction",
    )
    df["ccmu"] = df.ccmu.replace("", pd.NA)

    # ---- 9. Activité après la sortie ------------------------------------------
    df = df.sort_values(["sejour_id", "horodatage_dt", "_row"]).reset_index(drop=True)
    is_end = df.activite.isin(END_ACTIVITIES)
    # index (dans le séjour) du premier événement de sortie
    first_end_time = df[is_end].groupby("sejour_id").horodatage_dt.min()
    t_end = df.sejour_id.map(first_end_time)
    after = (~is_end) & t_end.notna() & (df.horodatage_dt > t_end)
    what = df[after].activite.value_counts().to_dict()
    cas_apres = df.loc[after, "sejour_id"].unique()
    n_avant = len(df)
    df = df[~df.sejour_id.isin(cas_apres)]
    log(
        "Activité enregistrée APRÈS la sortie du patient",
        after.sum(),
        f"Suppression du séjour entier : {len(cas_apres)} séjours, {n_avant - len(df)} lignes retirées au total (dont les {after.sum()} lignes fautives)",
        f"Chronologie impossible (soins après le départ, {what}). Garder l'événement ferait de lui la fin de trace et masquerait la vraie sortie ; on ne sait pas quelle ligne est erronée (activité ou sortie), donc on retire le séjour.",
        "suppression",
    )

    # ---- Journal final ----------------------------------------------------------
    df = df.sort_values(["sejour_id", "horodatage_dt", "_row"]).reset_index(drop=True)
    ev = pd.DataFrame(
        {
            "case:concept:name": df.sejour_id,
            "concept:name": df.activite,
            "time:timestamp": df.horodatage_dt,
            "org:resource": df.ressource,
            "ccmu": df.ccmu.astype("Int64"),
        }
    )
    anomalies = pd.DataFrame(rows)
    anomalies.attrs["lignes_brutes"] = n0
    anomalies.attrs["lignes_propres"] = len(ev)
    return ev, anomalies


def describe(ev: pd.DataFrame) -> dict:
    g = ev.groupby("case:concept:name")
    variants = g["concept:name"].apply(tuple).value_counts()
    dur = (g["time:timestamp"].max() - g["time:timestamp"].min()).dt.total_seconds() / 3600
    return {
        "evenements": int(len(ev)),
        "cas": int(g.ngroups),
        "activites": int(ev["concept:name"].nunique()),
        "variantes": int(len(variants)),
        "variantes_couvrant_80pct": int((variants.cumsum() / variants.sum() < 0.8).sum() + 1),
        "variante_la_plus_frequente_%": round(100 * variants.iloc[0] / variants.sum(), 1),
        "periode": f"{ev['time:timestamp'].min():%Y-%m-%d} → {ev['time:timestamp'].max():%Y-%m-%d}",
        "duree_sejour_h": {
            "moyenne": round(dur.mean(), 2),
            "mediane": round(dur.median(), 2),
            "ecart_type": round(dur.std(), 2),
            "min": round(dur.min(), 2),
            "q25": round(dur.quantile(0.25), 2),
            "q75": round(dur.quantile(0.75), 2),
            "q95": round(dur.quantile(0.95), 2),
            "max": round(dur.max(), 2),
        },
        "evenements_par_cas_moyen": round(len(ev) / g.ngroups, 2),
        "frequence_activites": ev["concept:name"].value_counts().to_dict(),
        "ccmu_par_cas": {int(k): int(v) for k, v in ev.groupby("case:concept:name").ccmu.first().value_counts().sort_index().items()},
    }


def to_markdown(anom: pd.DataFrame, stats: dict) -> str:
    L = ["# Tâche 1 – Anomalies détectées et traitement\n"]
    L.append(f"Lignes brutes : **{anom.attrs['lignes_brutes']}** → lignes propres : **{anom.attrs['lignes_propres']}**.\n")
    L.append("Les effectifs sont mesurés au moment du traitement, dans l'ordre du tableau (une ligne déjà supprimée n'est pas recomptée dans une anomalie ultérieure).\n")
    L.append("| # | Anomalie | Lignes | Traitement | Raison |\n|---|---|---:|---|---|")
    for i, r in anom.iterrows():
        L.append(f"| {i+1} | {r.anomalie} | {r.lignes_concernees} | {r.traitement} | {r.raison} |")
    L.append(f"\nBilan : {anom.attrs['lignes_brutes']} lignes brutes − 13 (événements de test) − 267 (doublons) − 1408 (séjours sans horodatage complet) − 108 (séjours avec activité après la sortie) = {anom.attrs['lignes_propres']} lignes propres. Au total {2000 - stats['cas']} séjours sur 2000 sont retirés ({stats['cas']} conservés).")
    L.append("\n## Statistiques descriptives du journal propre\n")
    d = stats["duree_sejour_h"]
    L.append(f"- Événements : {stats['evenements']} ; **cas : {stats['cas']}** ; **variantes : {stats['variantes']}** ; **activités : {stats['activites']}**")
    L.append(f"- Période : {stats['periode']}")
    L.append(f"- {stats['variantes_couvrant_80pct']} variantes couvrent 80 % des cas ; la plus fréquente en couvre {stats['variante_la_plus_frequente_%']} %")
    L.append(f"- Durée de séjour (h) : moyenne {d['moyenne']}, médiane {d['mediane']}, écart-type {d['ecart_type']}, min {d['min']}, Q25 {d['q25']}, Q75 {d['q75']}, Q95 {d['q95']}, max {d['max']}")
    L.append(f"- Événements par cas : {stats['evenements_par_cas_moyen']}")
    L.append("- CCMU par cas : " + ", ".join(f"{k} : {v}" for k, v in stats["ccmu_par_cas"].items()))
    L.append("\n| Activité | Événements |\n|---|---:|")
    for a, c in stats["frequence_activites"].items():
        L.append(f"| {a} | {c} |")
    return "\n".join(L) + "\n"


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    CLEAN.parent.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    raw = load_raw()
    ev, anom = clean(raw)
    ev.to_csv(CLEAN, sep=";", index=False)
    stats = describe(ev)
    # statistiques du journal brut pour mémoire
    stats_raw = {
        "lignes": len(raw),
        "sejour_id_distincts": raw.sejour_id.nunique(),
        "activites_distinctes": raw.activite.nunique(),
    }
    anom.to_csv(OUT / "anomalies.csv", index=False, sep=";")
    (OUT / "anomalies.md").write_text(to_markdown(anom, stats), encoding="utf-8")
    (OUT / "stats_journal.json").write_text(
        json.dumps({"brut": stats_raw, "propre": stats}, indent=2, ensure_ascii=False, default=str),
        encoding="utf-8",
    )
    print((OUT / "anomalies.md").read_text(encoding="utf-8"))
    print(f"→ {CLEAN.relative_to(ROOT)}")


if __name__ == "__main__":
    main()




