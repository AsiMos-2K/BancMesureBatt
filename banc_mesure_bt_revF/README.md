# Carte de mesure et voie BT — rév. E (schémas avec fils, carte routée)

Préparé par Claude le 7 décembre 2026. Généré et vérifié avec KiCad 7 (seule version disponible ici).
Le projet s'ouvre dans KiCad 10, qui convertit les fichiers automatiquement.

## Ce qui change par rapport à la rév. D
- **Schémas redessinés avec de vrais fils orthogonaux.** Chaque composant est placé à côté de ce qu'il sert :
  - chaque régulateur avec ses condensateurs ;
  - chaque condensateur de découplage du STM32 au pied de sa broche ;
  - chaque voie de charge dessinée comme un bloc.

  Les étiquettes ne servent plus qu'aux liaisons entre feuilles et à quelques signaux longs.
- **Aucun changement électrique.** La netlist est identique à celle de la rév. D, réseau par réseau (152 équipotentielles).
  Les 202 composants gardent les mêmes valeurs, empreintes et identifiants, et la nomenclature est inchangée.
  Le PCB reste donc lié au schéma.
- **Carte routée**, 4 couches :
  - pistes sur F.Cu et B.Cu ;
  - plan GND sur In1 et plan +3V3 sur In2 ;
  - îlot GND_ISO sous la partie isolée du CAN-FD, séparé de 4 mm.

## État du routage
- **Connexions :** 100 % routées. DRC KiCad 7 après remplissage des zones : 0 erreur, 0 connexion manquante.
- **Vias :** 370 au total.
  - 160 vias de plan, chacun au pied d'une broche GND ou +3V3.
  - Pour les boîtiers à pas fin (STM32, ADS131M04, INA228), ces vias sont placés de préférence sous le boîtier.
  - 210 vias de signal.
- **Largeurs de piste :**
  - selon les classes du projet : Default 0,2 mm, Mesure 0,25 mm, CAN_ISO 0,3 mm, Puissance 0,5 mm ;
  - +5V et VISO à 0,4 mm, +3.3VA à 0,3 mm.
- **Paires de mesure :** routées en priorité, courtes et côte à côte.
  - RS1 à RS4 (P/N) : 5,6 mm chacune, sans via.
  - INA_INP et INA_INN : 7,4 mm, sans via.
- **Isolation CAN :** la règle de 4 mm est tenue partout. Seules les pastilles de l'ISOW1044 (U4) en sont exemptées,
  comme le prévoit la règle.
  - KiCad 7 ne comprend pas `hasNetclass()` ni `memberOfFootprint()`. Le contrôle a donc été fait ici avec une
    traduction de la règle pour KiCad 7.
  - Le fichier `.kicad_dru` livré garde la règle d'origine pour KiCad 10.
- **Réseaux longs :** le routage est automatique. Quelques réseaux font des détours (ISENSE1 à ISENSE4, +12V, KILL).
  Ils sont corrects électriquement mais peuvent être raccourcis à la main si tu le souhaites.

## Contenu
- `banc_mesure_bt.kicad_pro`, `.kicad_sch` (6 feuilles), `.kicad_pcb` (routé, zones remplies),
  `.kicad_dru` (règle d'isolation), `banc.kicad_sym` (INA228, ADS131M04, TPS3431) et `sym-lib-table`.
- `generateur/` : scripts qui produisent le schéma, le placement et le routage, avec un LISEZMOI.

## À faire de ton côté (KiCad 10)
1. Décompresse l'archive dans un NOUVEAU dossier.
2. Dans le schéma, lance « Mettre à jour le PCB » (F8). Aucun changement ne doit être proposé.
3. Dans l'éditeur de PCB :
   - appuie sur B pour remplir les zones ;
   - lance Inspecter > DRC en cochant « Tester la connexion des pistes ».

   Résultat attendu : 0 erreur. Les avertissements « empreinte différente de la bibliothèque » sont sans effet.
4. Points à relire en priorité :
   - le découplage du STM32 et de l'ADS131M04 ;
   - les paires de mesure Kelvin ;
   - l'îlot CAN isolé ;
   - la sérigraphie : références lisibles et hors des pastilles.
5. Avant la commande :
   - fixe les références exactes des résistances de précision et du quartz (voir la note de la page de garde) ;
   - génère les fichiers Gerber et de perçage depuis KiCad 10.
