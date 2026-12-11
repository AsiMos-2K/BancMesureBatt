# Carte de mesure et voie BT : notice (rév. F)

Banc de test de batteries, phase 1. Devantay Corp., 11 décembre 2026.

Cette carte teste **un élément Li-ion à la fois** (une cellule ou un groupe de cellules en parallèle, 2,5 à 4,2 V). Elle le décharge à courant constant jusqu'à 50 A, pilote un chargeur externe, mesure tension, courant, capacité et températures, et coupe tout par une boucle de sécurité câblée si quelque chose ne va pas. Un superviseur (PC ou Raspberry Pi) lui envoie les profils d'essai et enregistre les résultats. Pour tester plusieurs éléments, on utilise une carte par élément, toutes reliées au superviseur.

La notice a deux niveaux :

- les parties 1 et 2 expliquent la carte sans prérequis ;
- les parties 3 à 7 donnent le détail technique et le câblage pour les électroniciens.

---

## 1. En bref

![Schéma bloc de la carte](schema_bloc.png)

Les blocs, en mots simples :

| Bloc | Ce qu'il fait |
|---|---|
| **Alimentation** | Reçoit le 12 V d'un bloc secteur isolé et fabrique le 5 V et le 3,3 V dont les puces ont besoin. |
| **Cerveau (STM32G474)** | Le microcontrôleur. Il exécute le programme d'essai, règle les courants, lit toutes les mesures et surveille les températures. |
| **Mesure** | Deux puces de mesure de précision. L'une compte l'énergie qui entre et qui sort de l'élément (comme un compteur électrique). L'autre mesure la tension et le courant au même instant, ce qui permet de calculer la résistance interne. |
| **Shunt 0,5 mΩ** | Une résistance très faible, hors carte, que tout le courant de l'élément traverse. La petite tension à ses bornes donne le courant. |
| **Consignes (DAC)** | Transforme le courant demandé par le programme en une tension de référence, une par voie. |
| **Charge électronique** | Quatre régulateurs qui commandent quatre gros transistors (MOSFET) hors carte. Chaque transistor laisse passer exactement le courant demandé et transforme l'énergie de l'élément en chaleur dans un dissipateur ventilé. |
| **Sécurité câblée** | Une boucle de contacts (arrêt d'urgence, thermostats) et deux relais. Elle fonctionne sans le logiciel : au moindre défaut, elle coupe les relais de puissance et bloque les transistors. Il faut ensuite réarmer à la main. |
| **Communication** | Relie la carte au superviseur, soit par un bus CAN-FD isolé, soit par un port série pour la mise au point. |

---

## 2. Déroulement d'un essai

1. **Mise sous tension.** Le bloc 12 V est branché sur J1. La LED verte D3 (3,3 V) s'allume.
2. **Armement de la sécurité.** Arrêt d'urgence relâché et thermostats fermés, on appuie sur le bouton de réarmement. Le relais K_SAFE s'enclenche et reste collé tout seul. La LED verte D9 (sécurité OK) s'allume. Sans cette étape, rien de puissant ne peut s'activer.
3. **Décharge.** Le superviseur envoie le profil (par exemple 10 A jusqu'à 2,8 V). Le microcontrôleur ferme le relais principal, autorise la charge électronique et fixe la consigne. Le courant monte en rampe douce jusqu'à la valeur demandée.
4. **Mesure en continu.** Tension, courant, ampères-heures, wattheures et les 8 températures sont lus et envoyés au superviseur. Des impulsions de courant permettent de mesurer la résistance interne.
5. **Charge.** Le microcontrôleur coupe la décharge, puis ferme le relais du chargeur externe. Un verrou câblé empêche la charge et la décharge d'être actives en même temps.
6. **Arrêt sur défaut.** Arrêt d'urgence, thermostat ouvert ou programme bloqué : la boucle de sécurité retombe, les deux relais de puissance s'ouvrent et les transistors se bloquent. La LED D9 s'éteint. On corrige la cause, puis on réarme.

---

## 3. Les circuits intégrés

| Repère | Circuit | Rôle | Liaison |
|---|---|---|---|
| U1 | RECOM R-78E5.0-1.0 | Convertisseur à découpage 12 V → 5 V, 1 A | |
| U2 | AP2112K-3.3 | Régulateur linéaire 5 V → 3,3 V, 600 mA. Une ferrite (BLM18PG221) en tire le +3.3VA analogique | |
| U3 | STM32G474 (LQFP-64) | Microcontrôleur Cortex-M4 170 MHz, quartz 8 MHz | |
| U4 | ISOW1044 | Émetteur-récepteur CAN-FD isolé 5 kV avec son propre convertisseur isolé | FDCAN1 (PA11, PA12) |
| U5 | INA228 | Moniteur 20 bits sur le shunt : courant, tension de l'élément, énergie et charge cumulées | I²C1, adresse 0x40 |
| U6 | ADS131M04 | CAN delta-sigma 24 bits, 4 voies échantillonnées simultanément | SPI1 + DRDY + horloge 8 MHz |
| U7 | MCP4728 | CNA 12 bits, 4 voies, référence interne 2,048 V : consignes de courant | I²C1, adresse 0x60 |
| U8, U9, U11, U12 | INA181A1 | Amplis de courant, gain 20, un par voie de charge | Sortie vers ADC du MCU |
| U10, U13 | OPA2196 | Double ampli-op 36 V, intégrateurs de régulation (deux voies chacun), alimentés en 12 V pour commander les grilles | |
| U14 | TPS3431 | Chien de garde matériel, délai ≈ 1,6 s | WDI (PB4) |

Autres composants actifs utiles à connaître :

| Repère | Rôle |
|---|---|
| K1 (G2RL-1) | Relais K_WD. Collé tant que le chien de garde est satisfait. |
| K2 (G2RL-2) | Relais K_SAFE. Auto-maintenu, réarmement manuel. Fournit SAFE_12V. |
| Q1, Q2 | Logique KILL (voir 4.4). |
| Q3/Q5/Q7/Q9 et Q4/Q6/Q8/Q10 | Court-circuit des grilles et décharge des intégrateurs pendant KILL. |
| Q11 | Sortie PWM du ventilateur (drain ouvert). |
| Q12, Q13, Q16 (AO3400A) | Commande des bobines : K_WD, relais principal, relais chargeur. |
| Q14, Q15 | Verrou charge / décharge. |
| D1 SS54, D2 SMBJ15CA, F1 | Protection de l'entrée 12 V : anti-inversion, surtension, surintensité. |
| D6 NUP2105L | Protection ESD du bus CAN. |
| F2 (200 mA), F3 (1,1 A) | Fusibles réarmables de la boucle de sécurité et de SAFE_12V. |

---

## 4. Fonctionnement détaillé

### 4.1 Alimentation et masses

- **Chaîne d'alimentation.** J1 → F1 1,1 A → D1 (anti-inversion) → +12V, avec la TVS D2. Puis U1 → +5V → U2 → +3V3 → ferrite → +3.3VA.
- **Qui consomme quoi.**

  | Rail | Utilisateurs |
  |---|---|
  | +12V | OPA2196, bobines K1 et K2, boucle de sécurité, ventilateur, bobines externes via SAFE_12V |
  | +5V | ISOW1044, INA181, tirage de KILL |
  | +3V3 | MCU, INA228, MCP4728, partie numérique de l'ADS131M04, TPS3431 |
  | +3.3VA | Partie analogique de l'ADS131M04, VDDA/VREF+ du MCU, ponts des CTN |

- **La masse de la carte (GND) est la barre BT− du banc.** Elle n'y est reliée qu'en **un seul point** : la cosse M3 H1.
  - Le 12 V doit donc venir d'un bloc **isolé**, dont le − n'est pas relié à la terre.
  - Tout appareil branché sur la carte (PC, sonde, chargeur) dont la masse est à la terre crée un second point de masse. Les courants de forte intensité passeraient alors aussi par la carte et fausseraient les mesures.
  - C'est pour cette raison que le lien vers le superviseur est un CAN isolé.
- **Découplage (rév. F).** Chaque alimentation de circuit intégré suit le chemin plan → via à la capacité → capacité → piste courte → broche. Aucune via ne revient au plan sous la broche.

### 4.2 Mesure (métrologie)

- **Position du shunt.** Le shunt 0,5 mΩ, 4 bornes, est côté bas, entre la barre BT− (borne SH_P) et le − de l'élément (borne SH_N).
- **Sens du courant.** La **décharge est comptée positive**, la **charge négative**.

**INA228 (U5) : capacité et énergie.**
- IN+ = SH_P et IN− = SH_N, chacun via 10 Ω, avec 100 nF en différentiel.
- VBUS = + de l'élément (VS_P) via 10 Ω / 100 nF.
- Il intègre lui-même la charge (C) et l'énergie (J) : la capacité ne dépend pas de la cadence de lecture du MCU.
- Réglage conseillé : ADCRANGE = 1 (±40,96 mV, soit ±82 A sur 0,5 mΩ). 50 A ne donnent que 25 mV.

**ADS131M04 (U6), voie 0 : tension de l'élément.**
- Mesurée en Kelvin par un pont 3,01 kΩ / 1,00 kΩ à 0,05 % (rapport 1/4,01). 4,2 V donnent 1,047 V.
- La gamme ±1,2 V au gain 1 permet **4,8 V au maximum**.
- 750 Ω sur l'entrée négative équilibrent les impédances. Un condensateur 10 nF C0G filtre en différentiel.

**ADS131M04, voie 1 : courant.**
- Le même shunt est mesuré via 100 Ω + 100 Ω / 47 nF C0G (environ 17 kHz).
- Au gain 32, ±37,5 mV, soit **±75 A**.
- Les voies 0 et 1 sont échantillonnées au même instant : la résistance interne (DCIR) se calcule par ΔV/ΔI sur un échelon de courant, sans décalage temporel.

**ADS131M04, voies 2 et 3 : réserve sur J9.**
- Différentielles, 1 kΩ / 10 nF C0G.

**Horloge de l'ADS131M04.**
- Elle vient de la sortie MCO du MCU (PA8, 8 MHz). Le nominal est 8,192 MHz : les débits sont donc multipliés par 0,977.

**CTN (8 entrées).**
- Chaque entrée a un pont 10 kΩ 0,1 % sur +3.3VA, puis un filtre 1 kΩ / 100 nF vers un ADC du MCU.
- La mesure est ratiométrique (même 3,3 V que VREF+) : la précision du 3,3 V n'intervient pas.

### 4.3 Charge électronique (4 voies)

Chaque voie régule le courant dans un MOSFET IXTN200N10L2 (boîtier SOT-227 isolé, conçu pour le régime linéaire) avec une résistance de source Rs de 5 mΩ, 4 bornes, les deux sur le dissipateur.

| Étape | Valeurs |
|---|---|
| Consigne | MCP4728 (0 à 2,048 V) → pont 6,2 kΩ / 10 kΩ → 0 à **1,264 V** (filtré 100 nF) |
| Mesure | INA181A1 sur Rs : 5 mΩ × 20 = **0,1 V/A** |
| Courant | I = V_DAC × 6,17 A/V, environ 3,1 mA par pas, **12,6 A max par voie**. Cette limite est matérielle : le logiciel ne peut pas la dépasser. |
| Régulation | Intégrateur OPA2196 (10 kΩ / 10 nF) entre consigne et mesure. Sortie → 470 Ω → grille. 10 kΩ de rappel grille-masse sur la carte. |
| Total | 4 × 12,6 A ≈ 50 A. Pour un élément à 4,2 V, cela fait environ 210 W de chaleur dans le dissipateur. |

La sortie ISENSE de chaque INA181 va aussi directement à un ADC du MCU : le logiciel lit le courant réel de chaque voie.

La compensation (10 kΩ / 10 nF, 470 Ω) est un point de départ. Elle est à valider sur le prototype selon la longueur du câble de grille.

### 4.4 Blocage KILL

KILL est tiré au 5 V par 10 kΩ, donc **actif par défaut**. Pendant KILL :

- Q3, Q5, Q7 et Q9 mettent les quatre grilles à la masse ;
- Q4, Q6, Q8 et Q10 court-circuitent les condensateurs d'intégrateur. La sortie de l'ampli reste alors à la consigne (< 1,3 V, sous le seuil du MOSFET) et, à la libération, le courant démarre en rampe, sans pointe.

KILL n'est relâché que si **LOAD_EN et SAFE_OK sont hauts en même temps** : Q1 et Q2 sont en série. Une perte de la sécurité bloque donc les grilles, quel que soit le logiciel.

### 4.5 Boucle de sécurité

```
+12V ─ F2 200 mA ─ J16-1 LOOP_OUT ─ [contacts NF externes en série] ─ J16-2 LOOP_IN
     ─ contact K1 (K_WD, fermé si le chien de garde est satisfait) ─ LOOP_WD (J17-1)
     ─ bouton NO de réarmement (J17) ─ LATCH (J17-2) ─ bobine K2 (K_SAFE) ─ GND
                                       └ contact K2 11-14 en parallèle sur le bouton (auto-maintien)

+12V ─ F3 1,1 A ─ contact K2 21-24 ─ SAFE_12V ─┬─ J18 (bobines du relais principal et du relais chargeur)
                                                ├─ 27 kΩ / 10 kΩ → SAFE_OK (3,2 V) → MCU (PC7) et logique KILL
                                                └─ LED D9
```

- **Ce qui fait tout retomber.** Un contact externe qui s'ouvre, ou le chien de garde qui expire (le MCU ne fait plus basculer WDI pendant environ 1,6 s). Dans les deux cas, K2 retombe et reste ouvert même si la cause disparaît : **le réarmement est manuel**.
- **Ce qui suit.** SAFE_12V disparaît : les bobines externes ne sont plus alimentées, SAFE_OK passe bas et KILL bloque les grilles.
- **Prototype uniquement.** En exploitation, K_SAFE est à remplacer par un module relais de sécurité certifié qui surveille aussi le bouton.

### 4.6 Verrou charge / décharge et commandes de relais

| Commande | Broche MCU | Effet |
|---|---|---|
| LOAD_REQ | PB5 | Via 1 kΩ → LOAD_EN (100 kΩ de rappel au 0 V) |
| CHG_REQ | PB6 | Commande le relais chargeur et force LOAD_EN bas (Q14) |
| LOAD_EN | | Haut, il force aussi la commande du relais chargeur basse (Q15) |
| MAIN_EN | PB9 | Bobine du relais principal (Q13) |

Résultat : charge et décharge ne peuvent jamais être actives ensemble, même si le logiciel se trompe.

Pendant un reset ou une programmation du MCU, toutes les commandes ont un rappel au 0 V : relais ouverts, grilles bloquées. Le ventilateur, lui, passe à pleine vitesse (voir J15).

### 4.7 Communication

**CAN-FD isolé (U4).**
- Le côté carte est en 3,3 V / 5 V. Le côté bus (CAN_H, CAN_L, GND_ISO) est isolé à 5 kV et alimenté par le convertisseur intégré de l'ISOW1044.
- La masse du superviseur ne touche jamais la barre BT−.

**Port série J3.**
- USART2 en 3,3 V, pour la mise au point et pour le prototype sans U4.

**Programmation J2.**
- SWD standard Cortex 10 broches.

---

## 5. Connecteurs : où brancher quoi, et pourquoi

![Plan des connecteurs](plan_connecteurs.png)

Les positions sont données en mm depuis le coin haut gauche de la carte vue de dessus (x vers la droite, y vers le bas). Le point noir sur le plan marque la broche 1.

### 5.1 Alimentation et masse

**J1 : entrée 12 V.** Bornier à vis 5,08 mm, bord gauche (y ≈ 43).

| Broche | Signal | À brancher |
|---|---|---|
| 1 | VIN_RAW | + du bloc 12 V |
| 2 | GND | − du bloc 12 V |

- Bloc **isolé**, 12 V, 2 à 2,5 A, par exemple un modèle pour rail DIN. Son − ne doit pas être relié à la terre (voir 4.1).
- F1 (1,1 A maintenu) limite la consommation totale : logique, relais, ventilateur et bobines externes.
- D1 protège contre une inversion de polarité. Le +12V interne est environ 0,5 V plus bas que l'entrée.

**H1 : point de masse unique.** Trou métallisé M3, bord droit (x 126, y 24).

- Le relier à la **barre BT−** par un fil court, de 1,5 à 2,5 mm², avec une cosse.
- C'est la **seule** liaison de puissance entre la masse de la carte et la barre. Ne pas relier la carte à la barre ailleurs.

### 5.2 Mesure

**J7 : tension Kelvin de l'élément.** JST XH 2 broches, bord droit (y ≈ 14).

| Broche | Signal | À brancher |
|---|---|---|
| 1 | VS_P | + de l'élément, directement sur la borne ou la languette |
| 2 | VS_N | − de l'élément, directement sur la borne ou la languette |

- Il faut une paire torsadée séparée des câbles de puissance, soudée ou serrée **sur l'élément lui-même**, pas sur une cosse de puissance. Sinon la chute de tension dans les câbles fausse la tension mesurée et la résistance interne.
- **4,8 V maximum.** Ne jamais y brancher plus d'un élément en série. Pour des tensions plus hautes, il faut changer le pont (version HT : 100 kΩ / 1 kΩ).
- Une inversion ne détruit rien, mais donne une tension négative.

**J8 : shunt Kelvin.** JST XH 2 broches, bord droit (y ≈ 33).

| Broche | Signal | À brancher |
|---|---|---|
| 1 | SH_P | Vis de mesure du shunt **côté barre BT−** |
| 2 | SH_N | Vis de mesure du shunt **côté − de l'élément** |

- Paire torsadée jusqu'aux vis de mesure (les petites vis), pas sur les bornes de puissance.
- Une inversion inverse le signe du courant et le comptage de charge.

**J10 : 8 sondes de température.** Barrette 2 × 8, pas de 2,54 mm, bord haut (x ≈ 71).

| Broches | Signal |
|---|---|
| 1, 3, 5 … 15 | NTC1_IN … NTC8_IN |
| 2, 4, 6 … 16 | GND |

- CTN 10 kΩ à 25 °C, entre une broche impaire et la broche paire voisine. Il n'y a pas de polarité.
- Emplacements suggérés : élément testé (au moins une), dissipateur près des MOSFET, résistances Rs, shunt, air ambiant.
- Les sondes sont reliées à la masse de la carte. Sur une partie sous tension, utiliser une CTN isolée (époxy ou tube thermorétractable).
- Pour la sécurité, une CTN ne remplace pas le thermostat 70 °C de la boucle : la CTN passe par le logiciel, le thermostat non.

**J9 : entrées ADC en réserve.** JST XH 4 broches, bord haut (x ≈ 101).

| Broche | Signal |
|---|---|
| 1 / 2 | AUX2_IN_P / AUX2_IN_N (ADS131M04 voie 2) |
| 3 / 4 | AUX3_IN_P / AUX3_IN_N (ADS131M04 voie 3) |

- Entrées différentielles, ±1,2 V au gain 1, référencées à la masse de la carte. Filtre 1 kΩ / 10 nF.
- Usage possible : un second shunt, ou une tension intermédiaire via un pont externe.

### 5.3 Charge électronique

**J11 à J14 : voies 1 à 4.** Phoenix MC 3,81 mm, 3 broches, débrochable, bord bas (x ≈ 64, 79, 94, 109).

| Broche | Signal | À brancher |
|---|---|---|
| 1 | GATEn | Grille du MOSFET de la voie |
| 2 | RSn_P | Borne de mesure de Rs **côté source du MOSFET** |
| 3 | RSn_N | Borne de mesure de Rs **côté barre BT−** |

- Câble court (moins de 50 cm), les trois fils torsadés ensemble, de 0,25 à 0,5 mm².
- Mettre une **résistance de 10 kΩ entre grille et source au pied du MOSFET**. Elle maintient le MOSFET bloqué si le connecteur est débranché.
- RSn_P et RSn_N vont sur les bornes de mesure de Rs, pas sur les bornes de puissance. C'est ce qui rend la mesure de courant exacte.
- Une voie non câblée doit garder sa consigne à 0 dans le logiciel. Pour 25 A, câbler J11 et J12 ; pour 50 A, les quatre.

**J15 : ventilateur.** Barrette 4 broches au format ventilateur PC, bord droit (y ≈ 68).

| Broche | Signal |
|---|---|
| 1 | GND |
| 2 | +12V |
| 3 | TACH (tirage 10 kΩ au 3,3 V, 1 kΩ série vers le MCU) |
| 4 | PWM (drain ouvert par Q11) |

- Ventilateur PC 4 fils, 12 V, de moins de 0,5 A.
- La PWM est **inversée** : MCU à 1 = broche PWM à 0 = ventilateur lent. Fréquence de 25 kHz.
- Si le MCU est en reset, Q11 est bloqué et le ventilateur tourne à pleine vitesse. C'est voulu.
- Sur la plupart des ventilateurs, la tachymétrie donne 2 impulsions par tour.

**J18 : bobines des relais de puissance.** Bornier à vis 4 broches, 5,08 mm, bord gauche (y ≈ 67).

| Broche | Signal | À brancher |
|---|---|---|
| 1 | SAFE_12V | Bobine du **relais principal**, côté + |
| 2 | MAIN_COIL | Bobine du **relais principal**, côté − |
| 3 | SAFE_12V | Bobine du **relais chargeur**, côté + |
| 4 | CHG_COIL | Bobine du **relais chargeur**, côté − |

- Relais à bobine 12 V DC. Le relais principal fait 80 A, entre le + de l'élément et les drains des MOSFET. Le relais chargeur est entre le + du chargeur et le + de l'élément.
- Les bobines sont alimentées **uniquement** par SAFE_12V : si la sécurité tombe, elles s'ouvrent même si le MCU commande encore.
- Commande en bas de bobine par les AO3400A. Les diodes de roue libre S1M sont déjà sur la carte.
- Courant total des bobines limité par F3 (1,1 A) et par F1.

### 5.4 Sécurité

**J16 : boucle de sécurité.** Bornier à vis 2 broches, 5,08 mm, bord bas (x ≈ 16).

| Broche | Signal | À brancher |
|---|---|---|
| 1 | LOOP_OUT | Début de la chaîne de contacts |
| 2 | LOOP_IN | Fin de la chaîne de contacts |

- Brancher **en série** tous les contacts normalement fermés (NF) : arrêt d'urgence, porte ou capot, détecteur de fumée à sortie relais, thermostat 70 °C NF collé sur le dissipateur.
- Les contacts doivent supporter 12 V DC et quelques dizaines de mA. Des contacts dorés sont préférables pour ces faibles courants.
- Pour un essai sur table **uniquement**, un pont entre 1 et 2 remplace la chaîne. Ne jamais le laisser en exploitation.
- F2 (200 mA) protège la boucle si un fil touche la masse.

**J17 : bouton de réarmement.** Bornier à vis 2 broches, 5,08 mm, bord bas (x ≈ 28).

| Broche | Signal | À brancher |
|---|---|---|
| 1 | LOOP_WD | Une borne du bouton poussoir |
| 2 | LATCH | L'autre borne du bouton poussoir |

- Bouton poussoir **normalement ouvert** (NO), à impulsion. Un interrupteur maintenu fermé contournerait l'auto-maintien de K2.
- Le réarmement n'agit que si la boucle J16 est fermée et le chien de garde satisfait.

### 5.5 Communication et programmation

**J5 et J6 : bus CAN-FD isolé.** JST XH 3 broches. J5 sur le bord haut (x ≈ 13,5), J6 sur le bord gauche (y ≈ 15,5).

| Broche | Signal |
|---|---|
| 1 | CAN_H |
| 2 | CAN_L |
| 3 | GND_ISO (masse isolée du bus, **pas** la masse de la carte) |

- J5 et J6 sont câblés en parallèle : J5 reçoit le câble venant du superviseur (ou de la carte précédente) et J6 repart vers la carte suivante. Le bus est une ligne continue, sans dérivation en étoile.
- Câble en paire torsadée pour CAN_H et CAN_L, plus un fil pour GND_ISO, relié à la masse de l'interface CAN du superviseur.
- **JP1** est un pont à souder (bord haut gauche, dans l'îlot isolé) qui met la terminaison de 120 Ω. Le fermer **uniquement sur la dernière carte de la ligne**. L'interface CAN du superviseur, à l'autre bout, doit avoir sa propre terminaison de 120 Ω (souvent un cavalier sur la carte d'interface).
- L'îlot isolé (coin haut gauche, 31 × 30 mm) ne doit toucher aucun objet métallique relié à la masse.

**J3 : port série de mise au point.** Barrette 1 × 4, pas de 2,54 mm, bord haut (x ≈ 53).

| Broche | Signal | À brancher sur l'adaptateur USB-série 3,3 V |
|---|---|---|
| 1 | +3V3 | Ne pas brancher, sauf sur l'entrée « VCC cible » d'un adaptateur isolé qui en a besoin |
| 2 | UART_TX (PA2) | RX de l'adaptateur |
| 3 | UART_RX (PA3) | TX de l'adaptateur |
| 4 | GND | GND de l'adaptateur |

- Niveaux 3,3 V uniquement.
- **Attention à la masse.** La broche 4 est la barre BT−. Un adaptateur USB non isolé relie la barre à la terre du PC. Utiliser un adaptateur USB-série isolé, ou un isolateur USB entre le PC et l'adaptateur.

**J2 : programmation SWD.** Barrette 2 × 5, pas de 1,27 mm (Cortex Debug), bord haut (x ≈ 41).

| Broche | Signal | Broche | Signal |
|---|---|---|---|
| 1 | +3V3 (référence) | 2 | SWDIO (PA13) |
| 3 | GND | 4 | SWCLK (PA14) |
| 5 | GND | 6 | SWO (PB3) |
| 7 | (détrompeur) | 8 | NC |
| 9 | GND | 10 | NRST |

- Pour une sonde ST-LINK V3 ou J-Link avec câble 10 broches 1,27 mm.
- La carte doit être alimentée par J1 : la sonde ne l'alimente pas.
- Même remarque de masse que J3 : programmer sans élément branché, ou à travers un isolateur USB.

**J4 : extension (GPIO en réserve).** Barrette 2 × 5, pas de 2,54 mm, à l'intérieur de la carte (x 50, y 28).

| Broche | Signal | Fonctions possibles |
|---|---|---|
| 1 | PC8 | I2C3_SCL, GPIO |
| 2 | PC9 | I2C3_SDA, GPIO |
| 3 | PC10 | USART3_TX ou UART4_TX |
| 4 | PC11 | USART3_RX ou UART4_RX |
| 5 | PC12 | UART5_TX |
| 6 | PD2 | UART5_RX |
| 7 | PC13 | GPIO lent (3 mA max) |
| 8 | +3V3 | Moins de 100 mA |
| 9, 10 | GND | |

- Niveaux 3,3 V, sans protection : à utiliser pour des liaisons internes au coffret.
- Usage prévu : liaison UART vers une carte esclave de charge (PC10 / PC11), ou capteurs I²C supplémentaires.

---

## 6. Câblage de puissance hors carte

```
 + chargeur ─[relais chargeur, J18 3-4]─┐
                                        │
 + élément ─────────────────────────────┴─[relais principal 80 A, J18 1-2]┬───────┬───────┬───────┐
                                                                          D       D       D       D
                                   4 × IXTN200N10L2 sur dissipateur     G─┤     G─┤     G─┤     G─┤
                                                                          S       S       S       S
                                                                         Rs1     Rs2     Rs3     Rs4   5 mΩ, 4 bornes
                                                                          │       │       │       │
 − chargeur ────────────────╥═════════════════════════════════════════════╧═══════╧═══════╧═══════╧═╤═  barre BT−
                            ║                                                                       │
                    shunt 0,5 mΩ                                                                    H1 (masse de la carte, point unique)
                            ║
 − élément ─────────────────╜

 G et bornes Kelvin de chaque Rs → J11 à J14 ; bornes de mesure du shunt → J8
```

- **Sections de câble.**
  - Boucle de puissance pour 50 A : au moins 6 mm², la plus courte possible (moins de 50 cm aller et retour). Pour un élément à 2,5 V en fin de décharge, chaque dizaine de mΩ de câble coûte 0,5 V à 50 A, et le MOSFET a besoin de marge pour réguler.
  - Branche de chaque MOSFET : 2,5 mm².
- **Charge.** Le − du chargeur va sur la barre BT−, pas directement sur l'élément. Ainsi le courant de charge passe aussi par le shunt et il est compté (en négatif).
- **Dissipateur.** Les MOSFET SOT-227 ont une semelle isolée et se montent directement sur un dissipateur commun. Le dissipateur porte le ventilateur (J15), le thermostat 70 °C de la boucle (J16) et au moins une CTN (J10).

---

## 7. LED et dépannage rapide

| LED | Couleur | Allumée signifie |
|---|---|---|
| D3 | Verte | 3,3 V présent |
| D4 | Verte | État, géré par le logiciel (PA9) |
| D5 | Rouge | Défaut, géré par le logiciel (PA10) |
| D9 | Verte | Sécurité armée : K_SAFE collé, SAFE_12V présent |

| Symptôme | À vérifier |
|---|---|
| D3 éteinte | Polarité sur J1, F1 déclenché (le couper quelques minutes), bloc 12 V |
| D9 ne s'allume pas au réarmement | Continuité de la boucle J16, bouton J17, F2 déclenché, MCU qui ne fait pas basculer WDI (si U14 est monté) |
| D9 s'éteint seule | Un contact de la boucle s'ouvre (thermostat, porte), ou le chien de garde expire (logiciel bloqué) |
| Courant nul malgré la consigne | D9 et SAFE_OK, LOAD_EN, CHG_REQ resté actif, relais principal, câblage J11 à J14 |
| Courant négatif en décharge | J8 inversé |
| Tension de l'élément instable | J7 branché sur les cosses de puissance au lieu de l'élément |

---

## 8. Prototype : écarts avec le schéma

- **U4 (ISOW1044) non monté** (indisponible). J5, J6 et JP1 restent inutilisés. Le superviseur passe par J3, avec un adaptateur isolé.
- **U14 (TPS3431) non monté** (indisponible). WD_OK reste tiré à 3,3 V, donc K_WD reste collé : **il n'y a pas de chien de garde**. Le reste de la boucle fonctionne. Le logiciel fait quand même basculer WDI (PB4), pour que U14 puisse être monté plus tard sans modification.
- **MCU STM32G474RBT6** au lieu de la RET6 : mêmes broches, 128 Ko de Flash au lieu de 512 Ko.

**Suggestion pour la prochaine révision.** Les sorties ISENSE des INA181 (alimentés en 5 V) vont directement aux entrées ADC du MCU. Si un MOSFET claque en court-circuit (plus de 33 A dans une voie), la sortie dépasse 3,3 V. Une résistance série de 1 kΩ côté MCU limiterait le courant injecté.

---

## Annexe : affectation des broches du MCU

| Fonction | Broches |
|---|---|
| CTN 1 à 8 (ADC) | PC0, PC1, PC2, PC3, PC4, PC5, PB14, PB15 |
| ISENSE voies 1 à 4 (ADC) | PA0, PA1, PB11, PB12 |
| SPI1 vers ADS131M04 | PA4 CS, PA5 SCK, PA6 MISO, PA7 MOSI ; PB0 DRDY ; PB1 SYNC/RESET ; PA8 horloge (MCO) |
| I²C1 (INA228 0x40, MCP4728 0x60) | PA15 SCL, PB7 SDA (tirages de 4,7 kΩ) ; PB2 alerte INA228 |
| FDCAN1 vers ISOW1044 | PA11 RXD, PA12 TXD ; PB13 défaut (CAN_FLT) |
| USART2 (J3) | PA2 TX, PA3 RX |
| Sécurité et commandes | PB4 WDI, PC7 SAFE_OK (entrée), PB5 LOAD_REQ, PB6 CHG_REQ, PB9 MAIN_EN |
| Ventilateur | PB10 PWM (inversée), PC6 tachymétrie |
| LED | PA9 état (D4), PA10 défaut (D5) |
| SWD | PA13 SWDIO, PA14 SWCLK, PB3 SWO |
| Extension J4 | PC8, PC9, PC10, PC11, PC12, PD2, PC13 |
| Divers | PB8 BOOT0 (10 kΩ à la masse), quartz 8 MHz sur PF0 / PF1 |
