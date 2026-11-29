# Synthèse – Épreuve de sélection HOPAL

Dépôt : code des tâches 1 et 2 (`src/cleaning.py`, `src/discovery.py`), application (`app.py`), appels aux LLM (`src/llm.py`, `src/run_llms.py`), réponses brutes dans `reponses_llm/`, résultats dans `outputs/`.

## Résumé

- **Journal** : 13 845 lignes brutes → **12 049 événements, 1 788 cas, 34 variantes, 12 activités** après nettoyage (212 séjours sur 2 000 retirés en entier, voir ci-dessous). Durée de séjour : médiane 3,3 h.
- **Référence** : Inductive Miner infréquent (bruit 0,05), fitness **0,9997**, précision **0,9999**, 13 places et 18 transitions.
- **3 LLM comparés** (3 familles, 3 tailles) : Gemini Flash (F-score 0,9998, identique à la référence), GPT-OSS 20B (0,980), Qwen3.8 27B (0,822). Les trois battent nettement les deux modèles de base.
- **Application Streamlit** : charge le journal, affiche la référence et ses mesures, interroge un ou plusieurs LLM en direct, et compare tout dans un tableau et un graphique. Elle fonctionne avec une seule clé (Groq).
- **Reproductibilité** : README pas à pas, 3 tests automatiques, `.env.example`, et réponses brutes de chaque LLM dans `reponses_llm/`.

## Tâche 1 – Nettoyage du journal

Le journal brut compte 13 845 lignes. Après nettoyage, il reste **12 049 événements** répartis en **1 788 cas**, **34 variantes** et **12 activités** (6,74 événements par cas en moyenne ; 11 variantes couvrent 80 % des cas, la plus fréquente en couvre 18,1 %). Répartition de la gravité au tri (CCMU) par cas : 1 : 279, 2 : 811, 3 : 486, 4 : 180, 5 : 32.

Principe retenu : les anomalies de forme (casse, accents, abréviations, synonymes) sont corrigées par une table de correspondance ; les séjours dont une ligne n'a pas d'horodatage (198 séjours, 206 lignes sans date) ou comporte une activité après la sortie (14 séjours) sont **supprimés en entier** : 212 séjours sur 2 000 (10,6 %), soit 1 516 lignes, pour ne pas conserver de traces tronquées ou incohérentes qui fausseraient la découverte de processus. Bilan des lignes : 13 845 − 13 (événements de test) − 267 (doublons) − 1 408 − 108 = 12 049. Ce choix est prudent mais retire une part non négligeable des données ; il est mentionné comme limite. Le détail, anomalie par anomalie (nombre de lignes, traitement, raison), est donné ci-dessous.

# Tâche 1 – Anomalies détectées et traitement

Lignes brutes : **13845** → lignes propres : **12049**.

Les effectifs sont mesurés au moment du traitement, dans l'ordre du tableau (une ligne déjà supprimée n'est pas recomptée dans une anomalie ultérieure).

| # | Anomalie | Lignes | Traitement | Raison |
|---|---|---:|---|---|
| 1 | Espaces parasites dans sejour_id | 40 | Correction (strip) | Un même séjour serait sinon scindé en deux cas. |
| 2 | Espaces parasites dans activite | 41 | Correction (strip) | 'Tri IAO ' et 'Tri IAO' seraient deux activités distinctes. |
| 3 | Variantes de libellés d'activité (casse, accents, abréviations, synonymes) | 430 | Correction (table de correspondance) | Même activité métier écrite de plusieurs façons ; fusionner évite de gonfler artificiellement le nombre d'activités et de variantes. Table : Consult. médicale→Consultation médicale, Consultation medicale→Consultation médicale, Bio→Biologie, Prélèvement biologie→Biologie, Triage→Tri IAO, tri iao→Tri IAO, TRI_IAO→Tri IAO, IMAGERIE→Imagerie, imagerie→Imagerie, Radiologie→Imagerie. |
| 4 | Événements techniques 'TEST_SYSTEME' (ressource ADMIN_SIH) | 13 | Suppression | Événement du système d'information, pas une activité de soins ; absent du processus réel. |
| 5 | Horodatage au format JJ/MM/AAAA hh:mm (au lieu de ISO avec secondes) | 414 | Correction (conversion ; secondes = 00) | Format sans ambiguïté (jours > 12 présents, ex. 30/01/2026) donc lu en JJ/MM ; la précision à la minute suffit pour ordonner des événements espacés de plusieurs minutes. |
| 6 | Doublons (même séjour, activité et instant) | 267 | Suppression (copie la plus complète conservée) | Double enregistrement du même événement ; compter deux fois fausserait fréquences et durées. |
| 7 | Horodatage manquant | 206 | Suppression de la ligne (le cas est conservé) | Sans date, l'événement ne peut pas être placé dans la trace et on refuse d'inventer une heure. Les autres événements du séjour restent exploitables. |
| 8 | Ressource manquante | 244 | Correction si l'activité n'a qu'une ressource possible (94 lignes : BOX, LABO, SEC_SORTIE, BED_MANAGER…) ; sinon conservation avec la valeur 'INCONNU' (150 lignes) | Une activité à ressource unique permet de déduire la valeur sans risque ; pour les pools (MED_x, IAO_x, AGT_ACC_x…) on n'invente pas de personne, mais l'événement reste utile au modèle de contrôle de flux. |
| 9 | CCMU manquant | 114 | Correction par propagation depuis les autres lignes du séjour (114 lignes) ; 0 ligne(s) laissée(s) vide(s) | Le CCMU est une propriété du séjour (constante sur toutes ses lignes dans les données) : la valeur est connue ailleurs dans le même cas. |
| 10 | Activité enregistrée APRÈS la sortie du patient | 14 | Suppression | Chronologie impossible (soins après le départ, {'Imagerie': 14}). Garder l'événement ferait de lui la fin de trace et masquerait la vraie sortie ; perte négligeable. |

## Statistiques descriptives du journal propre

- Événements : 12049 ; **cas : 1788** ; **variantes : 34** ; **activités : 12**
- Période : 2026-01-05 → 2026-02-06
- 11 variantes couvrent 80 % des cas ; la plus fréquente en couvre 18.1 %
- Durée de séjour (h) : moyenne 3.51, médiane 3.3, écart-type 1.81, min 0.26, Q25 2.26, Q75 4.55, Q95 6.77, max 16.11
- Événements par cas : 6.74
- CCMU par cas : 1 : 279, 2 : 811, 3 : 486, 4 : 180, 5 : 32

| Activité | Événements |
|---|---:|
| Enregistrement accueil | 1788 |
| Tri IAO | 1788 |
| Attente box | 1788 |
| Consultation médicale | 1670 |
| Réévaluation médicale | 1305 |
| Sortie domicile | 1079 |
| Biologie | 976 |
| Imagerie | 651 |
| Hospitalisation | 533 |
| Avis spécialiste | 295 |
| Départ sans avis | 118 |
| Transfert autre établissement | 58 |


## Tâche 2 – Modèle de référence

Algorithme : Inductive Miner infréquent (IMf), seuil de bruit 0,05. Le modèle est affiché dans `outputs/modele_reference_petri.png` et `outputs/modele_reference_arbre.png`. Il suit la structure attendue : enregistrement, tri IAO, attente box, puis départ sans avis ou consultation médicale, examens en parallèle (biologie, imagerie), avis spécialiste, réévaluation, et sortie (domicile, hospitalisation ou transfert).

| Mesure | Valeur |
|---|---|
| Fitness | 0,9997 |
| Précision | 0,9999 |
| F-score | 0,9998 |
| Traces conformes | 99,7 % |
| Taille | 13 places, 18 transitions, 38 arcs |

Le Inductive Miner non filtré (IM) donne une fitness de 1,0 mais une précision de 0,952 ; IMf avec bruit 0,05 est retenu car il offre un meilleur compromis (comparaison dans `outputs/reference_comparaison_bruit.csv`).

## Tâche 3 – Comparaison de trois LLM

### Choix des modèles
- **Gemini Flash** (`gemini-3.8-flash`, Google, propriétaire, taille moyenne), **GPT-OSS 20B** (OpenAI, open-weight, petit) et **Qwen3.8 27B** (Alibaba, open-weight, moyen) : trois familles et trois tailles différentes, avec un modèle propriétaire et deux open-weight.
- GPT-OSS et Qwen passent par l'API Groq, Gemini par l'API Google AI Studio. Même prompt, mêmes paramètres, mêmes mesures pour les trois : comparaison dans des conditions identiques et reproductibles.
- Gemini est la famille évaluée dans l'article de Kourani et al. ; son palier gratuit est limité à 20 requêtes par jour et par modèle (erreur 429 au-delà), d'où le choix de GPT-OSS comme modèle par défaut dans l'interface. Claude et GPT n'ont pas été évalués (pas de clé).

### Protocole
Journal nettoyé : 12 049 événements, 1 788 cas, 34 variantes. Chaque LLM reçoit un prompt construit à partir des variantes les plus fréquentes et des relations de suivi direct, et renvoie un modèle de processus (arbre JSON converti en réseau de Petri). Le modèle est évalué avec pm4py (fitness et précision par alignements), avec jusqu'à 2 corrections automatiques en cas d'erreur de format. 3 essais par modèle : le premier à température 0, les suivants à 0,7. Réponses brutes des 9 essais retenus dans `reponses_llm/` (les essais de mise au point précédents sont rangés dans `reponses_llm/archive_*`), mesures dans `outputs/comparaison_llm.csv` et `outputs/comparaison_llm_agregee.csv`.

### Résultats (moyenne ± écart-type sur 3 essais)

| Modèle | Fitness | Précision | F-score | Erreurs restantes* |
|---|---|---|---|---|
| Référence (IMf, bruit 0,05) | 0,9997 | 0,9999 | 0,9998 | 0 |
| Base : variante la plus fréquente | 0,846 | 1,000 | 0,917 | 0 |
| Base : modèle « fleur » | 0,9998 | 0,207 | 0,343 | 0 |
| Gemini Flash | 0,9997 ± 0,000 | 0,9999 ± 0,000 | 0,9998 ± 0,000 | 0 |
| GPT-OSS 20B | 0,983 ± 0,011 | 0,978 ± 0,038 | 0,980 ± 0,024 | 0 |
| Qwen3.8 27B | 0,965 ± 0,060 | 0,717 ± 0,017 | 0,822 ± 0,031 | 0 |

*Erreurs restantes après réparation automatique (activités inventées ou oubliées, JSON invalide persistant). Avant réparation, GPT-OSS 20B a produit 1 à 2 erreurs de format par essai, corrigées au tour suivant (colonne « Erreurs de format (avant réparation) » de `outputs/comparaison_llm.csv`).

### Analyse
- **Gemini Flash obtient le meilleur résultat** : ses 3 essais donnent exactement les mesures de la référence (fitness 0,9997, précision 0,9999, F-score 0,9998, 99,7 % de traces conformes) : son modèle a le même comportement que la référence, avec une variabilité nulle.
- **GPT-OSS 20B est proche** (F-score 0,980) malgré sa petite taille, mais plus variable, surtout sur la précision (± 0,038).
- **Qwen3.8 27B est le plus faible** : fitness correcte (0,965) mais précision de 0,717. Ses modèles sont trop permissifs et acceptent des comportements jamais observés dans le journal.
- La taille ne détermine pas le résultat : Qwen (27B) fait moins bien que GPT-OSS (20B). Sur ces trois modèles, le propriétaire devance les deux open-weight, ce qui ne permet pas de généraliser.
- Les trois LLM sont nettement meilleurs que les deux bases, chacune faible sur un axe (fitness pour la variante unique, précision pour le modèle « fleur »).

### Limites
- Le nettoyage retire 212 séjours (10,6 %) au lieu de ne retirer que les lignes fautives : les modèles sont découverts et évalués sur un journal plus propre que l'extraction brute.
- Seulement 3 essais par modèle et un seul prompt : le classement est indicatif. Deux runs complets successifs ont donné des moyennes différentes (GPT-OSS : F-score 0,957 puis 0,980 ; Qwen : 0,863 puis 0,822), ce qui illustre la variabilité à température 0,7.
- Un écart-type nul (Gemini) sur 3 essais ne prouve pas la stabilité à long terme.
- La référence IMf est un point de comparaison, pas une vérité terrain.
- Avec une limite de 6 000 tokens en sortie, GPT-OSS 20B peut produire une réponse tronquée (raisonnement long) : à température 0, un essai a échoué dans l'interface, qui utilise donc 0,7 par défaut. Une limite plus haute ou un effort de raisonnement réduit seraient à tester.
- Le quota gratuit de Gemini (20 requêtes par jour) peut bloquer une relance (erreur 429) ; les réponses déjà obtenues sont conservées dans `reponses_llm/`.

## Pistes d'amélioration

- Réduire l'effort de raisonnement de GPT-OSS ou relever la limite de tokens, pour éviter les réponses tronquées et les corrections automatiques.
- Plus d'essais par modèle (10 ou plus) avec intervalles de confiance, et plusieurs variantes de prompt.
- Ajouter d'autres modèles (GPT-OSS 120B, Claude, GPT) ou un modèle local via Ollama, sans clé ni quota (le code accepte déjà une URL locale).
- Tester sur un journal plus bruité et comparer à un processus de référence connu.

## Application et exécution

Commandes, dans l'ordre :

    pip install -r requirements.txt
    copy .env.example .env
    python -m src.cleaning
    python -m src.discovery
    python -m src.run_llms --models GPT-OSS Qwen
    python -m pytest -q
    streamlit run app.py

Renseigner `GROQ_API_KEY` dans `.env` (ou coller une clé dans la barre latérale de l'interface, elle n'est pas enregistrée). Les résultats déjà obtenus sont fournis dans `outputs/` et `reponses_llm/`.
