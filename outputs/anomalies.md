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
| 7 | Horodatage manquant | 206 | Suppression du séjour entier : 198 séjours, 1408 lignes retirées au total (dont les 206 lignes sans date) | Sans date, l'événement ne peut pas être placé dans la trace et on refuse d'inventer une heure. Garder le séjour amputé de cet événement créerait une trace tronquée (étape manquante) qui fausserait la découverte du modèle ; on retire donc tout le séjour. |
| 8 | Ressource manquante | 244 | Correction si l'activité n'a qu'une ressource possible (94 lignes : BOX, LABO, SEC_SORTIE, BED_MANAGER…) ; sinon conservation avec la valeur 'INCONNU' (150 lignes) | Une activité à ressource unique permet de déduire la valeur sans risque ; pour les pools (MED_x, IAO_x, AGT_ACC_x…) on n'invente pas de personne, mais l'événement reste utile au modèle de contrôle de flux. |
| 9 | CCMU manquant | 114 | Correction par propagation depuis les autres lignes du séjour (114 lignes) ; 0 ligne(s) laissée(s) vide(s) | Le CCMU est une propriété du séjour (constante sur toutes ses lignes dans les données) : la valeur est connue ailleurs dans le même cas. |
| 10 | Activité enregistrée APRÈS la sortie du patient | 14 | Suppression du séjour entier : 14 séjours, 108 lignes retirées au total (dont les 14 lignes fautives) | Chronologie impossible (soins après le départ, {'Imagerie': 14}). Garder l'événement ferait de lui la fin de trace et masquerait la vraie sortie ; on ne sait pas quelle ligne est erronée (activité ou sortie), donc on retire le séjour. |

Bilan : 13845 lignes brutes − 13 (événements de test) − 267 (doublons) − 1408 (séjours sans horodatage complet) − 108 (séjours avec activité après la sortie) = 12049 lignes propres. Au total 212 séjours sur 2000 sont retirés (1788 conservés).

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
