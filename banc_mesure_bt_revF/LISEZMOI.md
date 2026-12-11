# Carte de mesure et voie BT — rév. F (découplage corrigé)

Préparé par Claude le 11 décembre 2026. Généré et vérifié avec KiCad 7 (seule version disponible ici).
Le projet s'ouvre dans KiCad 10, qui convertit les fichiers automatiquement.

## Ce qui change par rapport à la rév. E
- **Découplage :** chaque broche d'alimentation est reliée par une piste directe, sur F.Cu, à son condensateur.
  L'alimentation n'arrive qu'à ce condensateur : par son via vers le plan (+3V3), ou par la piste du réseau (+3.3VA, +5V, +12V, VISO).
  Plus aucun via au pied d'une broche d'alimentation.
  - 27 broches concernées, sur U1, U2, U3, U4, U5, U6, U7, U8 à U13 et U14.
  - Quand une broche a deux condensateurs, l'ordre est le suivant : plan ou piste, puis le plus éloigné, puis le plus proche, puis la broche.
    C'est le cas de U3.32, U4.9, U6.1, U7.1, U1.1 et U2.5.
  - Vérifié par `generateur/routeur/verif_decouplage.py` : 0 broche en défaut. La rév. E en avait 24 sur 27.
- **Côté masse, inchangé :** chaque broche GND et chaque condensateur a son propre via vers le plan GND (In1).
- **Correctifs déjà annoncés le 11.12 :**
  - J4 broche 8 : rayons du frein thermique à 45°.
  - JP1 et H1 exclus de la nomenclature dans le schéma.
- **Schéma et netlist :** inchangés. Seuls l'indice et la date du cartouche changent.

## État du routage
- **Connexions :** 100 % routées. DRC KiCad 7 après remplissage des zones : 0 erreur, 0 connexion manquante.
- **Vias :** 344 au total, dont 146 vias de plan et 198 vias de signal. La rév. E en avait 370.
- **Paires de mesure inchangées :**
  - RS1 à RS4 : 5,6 mm chacune, sans via.
  - INA_INP et INA_INN : 7,4 mm, sans via.
- **Isolation CAN :** la règle de 4 mm est tenue, et seules les pastilles de U4 en sont exemptées.
  - Le contrôle a été fait ici avec une traduction de la règle pour KiCad 7.
  - Le `.kicad_dru` livré garde la règle pour KiCad 10.
- **Largeurs :**
  - Default 0,2 mm, Mesure 0,25 mm, CAN_ISO 0,3 mm, Puissance 0,5 mm.
  - +5V et VISO 0,4 mm, +3.3VA 0,3 mm.
  - Les pistes de découplage font 0,3 mm, ou 0,25 mm si la broche est plus étroite.
- **Espacements :** ce sont encore les minimums des classes. Le routeur colle les pistes et les vias là où il y aurait de la place.

## À faire de ton côté (KiCad 10)
1. Décompresse l'archive dans un NOUVEAU dossier, sans la mélanger avec ta copie de la rév. E.
2. Avant F8, dans le schéma : propriétés des symboles JP1 et H1, coche « Exclure des fichiers de position »
   si ta version a cette case.
3. Lance « Mettre à jour le PCB » (F8) et accepte tout. Ce sont des métadonnées, sans effet sur les pistes.
4. Dans le PCB : appuie sur B, puis lance le DRC. Résultat attendu : 0 erreur.
   Les avertissements « empreinte différente de la bibliothèque » sont sans effet.

## Contenu
- **Projet KiCad :**
  - `banc_mesure_bt.kicad_pro` ;
  - `.kicad_sch` (6 feuilles) ;
  - `.kicad_pcb` (routé, zones remplies) ;
  - `.kicad_dru`, `banc.kicad_sym` et `sym-lib-table`.
- **`generateur/` :** scripts du schéma, du placement, du routage et de la vérification du découplage.
