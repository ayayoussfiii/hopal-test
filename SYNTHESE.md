# Synthèse

## 1. Nettoyage du journal (tâche 1)

13 845 lignes brutes → **13 343 lignes** propres, **2 000 cas, 116 variantes, 12 activités**, du 5 janvier au 6 février 2026.
Durée de séjour : médiane 3,3 h, moyenne 3,6 h, Q95 6,8 h, maximum 16,1 h. Le détail des 10 anomalies (effectifs, traitement, raison) est dans `outputs/anomalies.md`.

Points clés : le fichier n'est pas trié (il faut ordonner par horodatage) ; les 2 040 identifiants bruts correspondent à 2 000 séjours (espaces parasites) ; 24 libellés d'activité se réduisent à 12 ; deux formats de date coexistent ; 206 horodatages manquants (lignes supprimées, jamais d'heure inventée) ; 16 examens d'imagerie enregistrés après la sortie (supprimés).

## 2. Modèle de référence (tâche 2)

Inductive Miner infrequent (bruit 0,05) :

| Modèle | Fitness | Précision | F-score | Traces conformes |
|---|---:|---:|---:|---:|
| IM (bruit 0) | 0,9999 | 0,4445 | 0,615 | 100 % |
| **IMf (bruit 0,05) – référence** | **0,9917** | **1,0000** | **0,996** | 91,3 % |

L'IM sans filtre rejoue tout mais autorise trop de comportements (précision 0,44). L'IMf élimine les chemins rares (cas incomplets, activités hors ordre) et donne un modèle lisible, au prix de 8,7 % de traces non rejouées. La précision de 1,0 signale un modèle strict : elle ne dit pas que le modèle est « parfait », seulement qu'il n'autorise rien d'absent du journal. Les seuils 0,02 à 0,2 donnent les mêmes métriques.

## 3. Comparaison des LLM (tâche 3)

> **À compléter après exécution.** Ces résultats dépendent d'appels réels aux API (clés personnelles) et n'ont pas pu être produits ici : lancer `python -m src.run_llms`, puis coller `outputs/comparaison_llm_agregee.csv` ci-dessous et rédiger la conclusion. Les réponses brutes sont dans `reponses_llm/`.

Choix des modèles : voir README (Gemini Flash : propriétaire, famille de l'article ; Llama 3.1 8B : open-weight, petit ; Claude/GPT en option). Les deux premiers diffèrent par la famille, la taille et la licence, ce qui permet de voir si la taille compte plus que la famille.

Éléments de lecture, à argumenter avec les mesures :
- **Fitness vs précision** : se comparer à la fleur (fitness ≈ 1, précision 0,32) et à la variante unique (fitness 0,84, précision 1,0) ; seul le F-score les départage.
- **Erreurs** : formats invalides, activités inventées ou oubliées, nombre de corrections nécessaires.
- **Variabilité** : 3 essais par modèle (écart-type du tableau agrégé).
- **Écart à la référence** : IMf voit les 2 000 cas ; un LLM ne voit qu'un résumé (variantes, relations), d'où une borne naturelle.

| Modèle | Fitness | Précision | F-score | Erreurs | Remarque |
|---|---:|---:|---:|---:|---|
| Référence IMf | 0,9917 | 1,0000 | 0,996 | 0 | |
| Base : variante unique | 0,8409 | 1,0000 | 0,914 | 0 | |
| Base : « fleur » | 0,9998 | 0,3173 | 0,482 | 0 | |
| Gemini Flash | … | … | … | … | à remplir |
| Llama 3.1 8B | … | … | … | … | à remplir |

## 4. Limites

- Données synthétiques, un seul service, un mois ; pas de généralisation à des journaux réels (bruit, volumes).
- Le LLM reçoit un résumé du journal, pas le journal : sa qualité dépend de ce résumé (nombre de variantes, seuil des relations).
- Arbres block-structured uniquement : pas de relations d'ordre partiel arbitraires (POWL complet).
- Les LLM sont stochastiques et les modèles changent de version : 3 essais ne suffisent pas à un test statistique.
- Fitness et précision se calculent sur le même journal que celui décrit au LLM : aucune évaluation hors échantillon.
