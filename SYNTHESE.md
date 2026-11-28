# Synthèse – Épreuve de sélection HOPAL

Dépôt : code des tâches 1 et 2 (`src/cleaning.py`, `src/discovery.py`), application (`app.py`), appels aux LLM (`src/llm.py`, `src/run_llms.py`), réponses brutes dans `reponses_llm/`, résultats dans `outputs/`.

## Tâche 1 – Nettoyage du journal

Le journal brut compte 13 845 lignes. Après nettoyage, il reste **12 049 événements** répartis en **1 788 cas**, **34 variantes** et **12 activités** (6,74 événements par cas en moyenne ; 11 variantes couvrent 80 % des cas, la plus fréquente en couvre 18,1 %). Répartition de la gravité au tri (CCMU) par cas : 1 : 279, 2 : 811, 3 : 486, 4 : 180, 5 : 32.

Principe retenu : les anomalies de forme (casse, accents, abréviations, synonymes) sont corrigées par une table de correspondance ; les séjours dont une ligne n'a pas d'horodatage ou comporte une activité après la sortie sont **supprimés en entier**, pour ne pas conserver de traces tronquées ou incohérentes qui fausseraient la découverte de processus. Le détail, anomalie par anomalie (nombre de lignes, traitement, raison), est donné ci-dessous.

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

## Tâche 3 – Comparaison de deux LLM

### Choix des modèles
- **GPT-OSS 20B** (OpenAI, open-weight, petit) et **Qwen3.8 27B** (Alibaba, open-weight, moyen) : deux familles et deux tailles différentes.
- Les deux sont interrogés par la même API (Groq), avec le même prompt et les mêmes paramètres : les conditions sont identiques, gratuites et reproductibles.
- Gemini était prévu mais n'a pas pu être relancé sur le journal nettoyé : le quota gratuit (20 requêtes par jour et par modèle) était épuisé (erreur HTTP 429). Ses anciennes réponses portent sur l'ancien journal (2 000 cas) et ne sont pas comparables. Claude et GPT n'ont pas été évalués (pas de clé).

### Protocole
Chaque LLM reçoit un prompt construit à partir des variantes les plus fréquentes et des relations de suivi direct, et renvoie un modèle de processus. Ce modèle est évalué avec pm4py (fitness et précision par alignements), avec corrections automatiques en cas d'erreur. 3 essais par modèle : le premier à température 0, les suivants à 0,7. Les réponses brutes sont dans `reponses_llm/`, les mesures dans `outputs/comparaison_llm.csv` et `outputs/comparaison_llm_agregee.csv`.

### Résultats (moyenne ± écart-type sur 3 essais)

| Modèle | Fitness | Précision | F-score | Erreurs |
|---|---|---|---|---|
| Référence (IMf, bruit 0,05) | 0,9997 | 0,9999 | 0,9998 | 0 |
| Base : variante la plus fréquente | 0,846 | 1,000 | 0,917 | 0 |
| Base : modèle « fleur » | 1,000 | 0,207 | 0,343 | 0 |
| GPT-OSS 20B | 0,987 ± 0,006 | 0,929 ± 0,061 | 0,957 ± 0,029 | 0 |
| Qwen3.8 27B | 0,969 ± 0,034 | 0,782 ± 0,097 | 0,863 ± 0,062 | 0,33 ± 0,58 |

### Analyse
- **GPT-OSS 20B construit le modèle le plus fidèle au journal** : meilleur F-score (0,957 contre 0,863), aucune erreur, dispersion plus faible.
- L'écart vient surtout de la précision. Qwen rejoue presque tout le journal (fitness jusqu'à 0,9999 sur l'essai 1) mais produit des modèles trop permissifs, qui acceptent des comportements jamais observés. Les deux modèles montrent cette tendance, Qwen plus nettement.
- La taille ne détermine pas le résultat : le modèle le plus gros (27B) fait moins bien que le plus petit (20B).
- Aucun LLM n'atteint la référence (F-score 0,9998), mais tous deux sont nettement meilleurs que les deux bases, chacune faible sur un axe (fitness pour la variante unique, précision pour le modèle « fleur »).
- Qwen a eu une erreur sur l'essai 3 ; une mesure a tout de même été obtenue.

### Limites
- Seulement 3 essais : les écarts-types sont élevés, surtout sur la précision (un run précédent de GPT-OSS avait donné 0,853 ± 0,191), donc le classement est indicatif et non établi statistiquement.
- Les fitness des deux modèles se recoupent ; la différence est plus nette sur la précision.
- La référence IMf est un point de comparaison, pas une vérité terrain.
- Un seul prompt testé ; d'autres stratégies de prompting pourraient changer le classement.
- Gemini, Claude et GPT n'ont pas pu être évalués (quota ou absence de clé).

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
- Avec une limite de 6 000 tokens en sortie, GPT-OSS 20B peut produire une réponse tronquée (raisonnement long) : un essai à température 0 a échoué dans l'interface. Une limite plus haute ou un effort de raisonnement réduit seraient à tester.
