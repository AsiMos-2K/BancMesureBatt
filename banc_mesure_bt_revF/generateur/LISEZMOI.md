# Générateurs (KiCad 7 Python, testés sous Linux)

Ordre d'utilisation :
1. `SCH_DATE=AAAA-MM-JJ python3 draw.py <dossier> F` : écrit les 6 feuilles du schéma (fils orthogonaux) dans `<dossier>`.
   - `design.py` : la conception (composants, valeurs, empreintes, liaisons) ; `intended.json` sert de référence.
   - `layouts.py` : position de chaque composant sur chaque feuille ; `sch2.py` : moteur de dessin et de tracé des fils.
   - `check.py netlist.xml intended.json` : compare la netlist exportée par KiCad à la conception.
2. `python3 pcb.py ...` : placement de la carte (rév. D, inchangé). La liste DECOUPLING y associe chaque condensateur à sa broche.
3. Routage :
   - `cd routeur && gcc -O2 -shared -fPIC -o librcore.so rcore.c -lm`
   - `python3 route.py placé.kicad_pcb routé.kicad_pcb` (environ 30 s)
   - `python3 drc.py routé.kicad_pcb` : remplit les zones, lance le DRC, résume.
   - `python3 rrender.py routé.kicad_pcb apercu.png [x0 y0 x1 y1]` : aperçu.
   - `python3 verif_decouplage.py routé.kicad_pcb` : vérifie que chaque broche d'alimentation n'est reliée qu'à son condensateur.

Le routeur travaille sur une grille de 0,05 mm, sur F.Cu et B.Cu, avec les distances exactes aux pastilles et aux pistes
et un A* à 45°. Il procède en trois temps :
1. Découplage : chaque broche d'alimentation est reliée à son condensateur par une piste sur F.Cu. Le réseau ne peut
   rejoindre cette chaîne qu'au dernier condensateur.
2. Vias de plan : au pied des broches GND et des condensateurs +3V3, du côté opposé à la broche.
3. Négociation de congestion : chaque réseau peut d'abord chevaucher les autres moyennant un coût. Ce coût monte à chaque
   passe sur les cellules disputées, jusqu'à ce qu'il n'y ait plus aucun chevauchement.
Il applique les classes du projet, la règle d'isolation CAN de 4 mm et garde les réseaux isolés dans l'îlot.
