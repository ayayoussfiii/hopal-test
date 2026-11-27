# Tâche 1 – Anomalies détectées et traitement

Lignes brutes : **13845** → lignes propres : **13343**.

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
| 8 | Ressource manquante | 268 | Correction si l'activité n'a qu'une ressource possible (102 lignes : BOX, LABO, SEC_SORTIE, BED_MANAGER…) ; sinon conservation avec la valeur 'INCONNU' (166 lignes) | Une activité à ressource unique permet de déduire la valeur sans risque ; pour les pools (MED_x, IAO_x, AGT_ACC_x…) on n'invente pas de personne, mais l'événement reste utile au modèle de contrôle de flux. |
| 9 | CCMU manquant | 126 | Correction par propagation depuis les autres lignes du séjour (126 lignes) ; 0 ligne(s) laissée(s) vide(s) | Le CCMU est une propriété du séjour (constante sur toutes ses lignes dans les données) : la valeur est connue ailleurs dans le même cas. |
| 10 | Activité enregistrée APRÈS la sortie du patient | 16 | Suppression | Chronologie impossible (soins après le départ, {'Imagerie': 16}). Garder l'événement ferait de lui la fin de trace et masquerait la vraie sortie ; perte négligeable. |

## Statistiques descriptives du journal propre

- Événements : 13343 ; **cas : 2000** ; **variantes : 116** ; **activités : 12**
- Période : 2026-01-05 → 2026-02-06
- 14 variantes couvrent 80 % des cas ; la plus fréquente en couvre 16.5 %
- Durée de séjour (h) : moyenne 3.55, médiane 3.34, écart-type 1.8, min 0.25, Q25 2.3, Q75 4.57, Q95 6.79, max 16.11
- Événements par cas : 6.67
- CCMU par cas : 1 : 308, 2 : 906, 3 : 543, 4 : 204, 5 : 39

| Activité | Événements |
|---|---:|
| Enregistrement accueil | 1972 |
| Tri IAO | 1968 |
| Attente box | 1968 |
| Consultation médicale | 1846 |
| Réévaluation médicale | 1467 |
| Sortie domicile | 1188 |
| Biologie | 1088 |
| Imagerie | 728 |
| Hospitalisation | 599 |
| Avis spécialiste | 335 |
| Départ sans avis | 122 |
| Transfert autre établissement | 62 |
