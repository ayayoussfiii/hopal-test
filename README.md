# HOPAL – Test technique : journal des urgences et modèles de processus par LLM

Dépôt du test de sélection du stage HOPAL (IMT Mines Albi). Données synthétiques, aucune donnée patient.

## Contenu

| Élément | Fichier |
|---|---|
| Tâche 1 – nettoyage | `src/cleaning.py` → `data/clean/urgences_clean.csv`, `outputs/anomalies.md` |
| Tâche 2 – modèle de référence | `src/discovery.py` → `outputs/modele_reference_*.png`, `outputs/reference.json` |
| Tâche 3 – application | `app.py` (Streamlit), `src/llm.py`, `src/process.py` |
| Lot de requêtes sans interface | `src/run_llms.py` → `outputs/comparaison_llm*.csv` |
| Réponses brutes des LLM | `reponses_llm/*.json` (prompt, réponses, erreurs, métriques) |
| Synthèse | `SYNTHESE.md` |
| Tests | `tests/` |

## Installation (Windows PowerShell)

```powershell
python -m venv venv
venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

pm4py a besoin de **Graphviz** pour dessiner les réseaux : installer https://graphviz.org/download/ (cocher « ajouter au PATH »), puis rouvrir le terminal (`dot -V` doit répondre).

## Exécution de bout en bout

```powershell
python -m src.cleaning        # tâche 1 : écrit data/clean/urgences_clean.csv et outputs/anomalies.md
python -m src.discovery       # tâche 2 : modèle de référence, figures, fitness, précision
copy .env.example .env        # puis renseigner GROQ_API_KEY dans .env (suffit pour GPT-OSS 20B et Qwen)
python -m src.run_llms --models GPT-OSS Qwen   # (facultatif) interroge les 2 LLM sans interface, 3 essais chacun
streamlit run app.py          # tâche 3 : application sur http://localhost:8501
python -m pytest -q tests     # contrôles automatiques
```

Le journal nettoyé est versionné : l'application fonctionne même sans relancer les étapes 1 et 2.

## LLM utilisés (à configurer dans `.env`)

| Modèle | Famille | Taille | Accès |
|---|---|---|---|
| GPT-OSS 20B (`GROQ_API_KEY`) | OpenAI, open-weight | petite | Groq gratuit |
| Qwen3.8 27B (`GROQ_API_KEY`) | Alibaba, open-weight | moyenne | Groq gratuit |
| Gemini Flash (`GEMINI_API_KEY`, facultatif) | Google, propriétaire | moyenne | API Google, palier gratuit limité à 20 requêtes par jour (erreur 429 ensuite) |
| Claude / GPT (facultatifs) | Anthropic / OpenAI | grande | clés payantes |

Les noms de modèles évoluent : s'ils sont retirés par le fournisseur, les changer dans la barre latérale ou via `GEMINI_MODEL`, `LLAMA_MODEL`, `CLAUDE_MODEL`, `OPENAI_MODEL`.

## Méthode (tâche 3)

1. Le prompt décrit le journal (activités et fréquences, variantes les plus fréquentes, relations de suivi direct, début/fin de trace), impose les noms exacts d'activités (consigne négative : ne rien inventer) et fournit le format de sortie avec un exemple.
2. Le LLM renvoie un **arbre de processus JSON** (séquence, choix, parallèle, boucle, étape silencieuse) : sous-ensemble block-structured de POWL, toujours sound une fois converti en réseau de Petri.
3. Gestion d'erreurs inspirée de Kourani et al. : JSON invalide, opérateur inconnu ou boucle mal formée → l'erreur est renvoyée au LLM (2 corrections maximum). Activités inventées → remplacées par τ et comptées ; activités du journal oubliées → comptées.
4. Mesures : fitness et précision par **alignements** (pm4py), F-score, % de traces conformes, taille du modèle, nombre d'erreurs, latence, tokens. Le tableau inclut la référence et deux modèles triviaux sans LLM (variante unique, « fleur ») pour situer les scores.
