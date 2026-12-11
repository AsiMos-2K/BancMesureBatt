"""Phase 1 — carte de mesure et voie BT (banc de test de batteries)."""
import os, sys
from kgen import Part, Sheet, custom_symbol, layout_and_write, write_custom_lib

PROJECT = "banc_mesure_bt"
OUT = sys.argv[1] if len(sys.argv) > 1 else "out"
os.makedirs(OUT, exist_ok=True)

# ------------------------------------------------------------------ custom symbols
custom_symbol("INA228", "U", "Package_SO:MSOP-10_3x3mm_P0.5mm", "https://www.ti.com/lit/gpn/ina228",
              left=[("10", "IN+", "input"), ("9", "IN-", "input"), ("8", "VBUS", "input"), ("2", "A0", "input"), ("1", "A1", "input")],
              right=[("4", "SDA", "bidirectional"), ("5", "SCL", "input"), ("3", "ALERT", "open_collector")],
              top=[("6", "VS", "power_in")], bottom=[("7", "GND", "power_in")], width=15.24,
              description="Moniteur de courant/tension/énergie/charge 20 bits, 85 V, I2C")
custom_symbol("ADS131M04", "U", "Package_SO:TSSOP-20_4.4x6.5mm_P0.65mm", "https://www.ti.com/lit/gpn/ads131m04",
              left=[("3", "AIN0P", "input"), ("4", "AIN0N", "input"), ("6", "AIN1P", "input"), ("5", "AIN1N", "input"),
                    ("7", "AIN2P", "input"), ("8", "AIN2N", "input"), ("10", "AIN3P", "input"), ("9", "AIN3N", "input")],
              right=[("12", "~{CS}", "input"), ("14", "SCLK", "input"), ("16", "DIN", "input"), ("15", "DOUT", "output"),
                     ("13", "~{DRDY}", "output"), ("11", "~{SYNC}/~{RESET}", "input"), ("17", "CLKIN", "input"), ("18", "CAP", "passive")],
              top=[("1", "AVDD", "power_in"), ("20", "DVDD", "power_in")], bottom=[("2", "AGND", "power_in"), ("19", "DGND", "power_in")],
              width=30.48, description="ADC delta-sigma 24 bits, 4 voies simultanées")
custom_symbol("TPS3431", "U", "Package_SON:HVSON-8-1EP_3x3mm_P0.65mm_EP1.6x2.4mm", "https://www.ti.com/lit/gpn/tps3431",
              left=[("6", "WDI", "input"), ("3", "EN", "input"), ("5", "SET1", "input"), ("2", "CWD", "passive")],
              right=[("7", "~{WDO}", "open_collector"), ("8", "ENOUT", "open_collector")],
              top=[("1", "VDD", "power_in")], bottom=[("4", "GND", "power_in"), ("9", "EP", "passive")], width=17.78,
              description="Chien de garde standard, délai programmable")

# ------------------------------------------------------------------ helpers
cnt = {}


def ref(prefix):
    cnt[prefix] = cnt.get(prefix, 0) + 1
    return f"{prefix}{cnt[prefix]}"


FP = {"0603R": "Resistor_SMD:R_0603_1608Metric", "0603C": "Capacitor_SMD:C_0603_1608Metric",
      "0805C": "Capacitor_SMD:C_0805_2012Metric", "1206C": "Capacitor_SMD:C_1206_3216Metric",
      "0805R": "Resistor_SMD:R_0805_2012Metric", "LED": "LED_SMD:LED_0603_1608Metric"}


def R(sh, value, a, b, fp="0603R"):
    return sh.add(Part(ref("R"), "Device:R", value, FP.get(fp, fp), {1: a, 2: b}))


def C(sh, value, a, b, fp="0603C"):
    return sh.add(Part(ref("C"), "Device:C", value, FP.get(fp, fp), {1: a, 2: b}))


def CP(sh, value, a, b, fp="Capacitor_SMD:CP_Elec_8x10"):
    return sh.add(Part(ref("C"), "Device:C_Polarized", value, fp, {1: a, 2: b}))


def LED(sh, value, anode, cathode):
    return sh.add(Part(ref("D"), "Device:LED", value, FP["LED"], {"2": anode, "1": cathode}))


def NMOS(sh, value, g, d, s):
    lib = "Transistor_FET:AO3400A" if value.startswith("AO3400") else "Transistor_FET:2N7002"
    return sh.add(Part(ref("Q"), lib, value, "Package_TO_SOT_SMD:SOT-23", {1: g, 3: d, 2: s}))


def DIODE(sh, value, anode, cathode, fp="Diode_SMD:D_SMA"):
    return sh.add(Part(ref("D"), "Device:D", value, fp, {"2": anode, "1": cathode}))


def CONN(sh, n, value, nets, fp=None, lib=None):
    lib = lib or f"Connector_Generic:Conn_01x{n:02d}"
    fp = fp or f"Connector_JST:JST_XH_B{n}B-XH-A_1x{n:02d}_P2.50mm_Vertical"
    return sh.add(Part(ref("J"), lib, value, fp, {i + 1: v for i, v in enumerate(nets)}))


def TERM(sh, n, value, nets):
    return sh.add(Part(ref("J"), f"Connector:Screw_Terminal_01x{n:02d}", value,
                       f"TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-{n}-5.08_1x{n:02d}_P5.08mm_Horizontal",
                       {i + 1: v for i, v in enumerate(nets)}))


def PWRFLAG(sh, net):
    return sh.add(Part(ref("#FLG"), "power:PWR_FLAG", "PWR_FLAG", "", {1: net}))


sheets = []

# ================================================================== 1. Alimentation
sh = Sheet("Alimentation", "alimentation.kicad_sch", "Alimentation 12 V / 5 V / 3,3 V")
sheets.append(sh)
sh.note("ALIMENTATION\n"
        "Entrée 12 V DC depuis une alimentation rail DIN isolée (ex. 12 V 2,5 A). Polyfusible, diode série anti-inversion, TVS.\n"
        "5 V par module R-78E (ISOW1044, INA181, MCP4728 en 3,3 V), 3,3 V numérique par AP2112K, 3,3 V analogique (+3.3VA) filtré par ferrite.\n"
        "Le 12 V alimente aussi les amplis-op de grille, les bobines de relais (via la boucle de sécurité) et le ventilateur.\n"
        "GND de la carte = barre BT- du banc, reliée en UN SEUL point (voir feuille Mesure, J GND_BT). L'alimentation 12 V doit être isolée.")
TERM(sh, 2, "Entrée 12 V", ["VIN_RAW", "GND"])
sh.add(Part(ref("F"), "Device:Polyfuse", "1,1 A", "Fuse:Fuse_1812_4532Metric", {1: "VIN_RAW", 2: "VIN_F"}))
DIODE(sh, "SS54 (anti-inversion)", "VIN_F", "+12V", "Diode_SMD:D_SMC")
sh.add(Part(ref("D"), "Device:D_TVS", "SMBJ15CA", "Diode_SMD:D_SMB", {1: "+12V", 2: "GND"}))
CP(sh, "100µF 25V", "+12V", "GND")
C(sh, "10µF 25V", "+12V", "GND", "1206C")
C(sh, "100nF", "+12V", "GND")
sh.add(Part(ref("U"), "Converter_DCDC:R-78E5.0-1.0", "R-78E5.0-1.0", "Converter_DCDC:Converter_DCDC_RECOM_R-78E-0.5_THT",
            {1: "+12V", 2: "GND", 3: "+5V"}))
C(sh, "22µF 10V", "+5V", "GND", "1206C")
C(sh, "1µF", "+5V", "GND")
sh.add(Part(ref("U"), "Regulator_Linear:AP2112K-3.3", "AP2112K-3.3", "Package_TO_SOT_SMD:SOT-23-5",
            {1: "+5V", 2: "GND", 3: "+5V", 5: "+3V3"}))
C(sh, "10µF", "+3V3", "GND", "0805C")
C(sh, "1µF", "+3V3", "GND")
sh.add(Part(ref("FB"), "Device:FerriteBead_Small", "BLM18PG221", "Inductor_SMD:L_0603_1608Metric", {1: "+3V3", 2: "+3.3VA"}))
C(sh, "10µF", "+3.3VA", "GND", "0805C")
C(sh, "100nF", "+3.3VA", "GND")
R(sh, "1k", "+3V3", "LED_PWR_A")
LED(sh, "Vert, 3V3", "LED_PWR_A", "GND")
PWRFLAG(sh, "+12V")
PWRFLAG(sh, "GND")
PWRFLAG(sh, "+3.3VA")

# ================================================================== 2. MCU
sh = Sheet("MCU et CAN-FD", "mcu.kicad_sch", "MCU STM32G474 et liaison CAN-FD isolée")
sheets.append(sh)
sh.note("MCU ET LIAISON SUPERVISEUR\n"
        "STM32G474RET6 (même famille que la carte puissance, une seule chaîne d'outils). Quartz 8 MHz : horloge CAN-FD précise,\n"
        "et sortie MCO (PA8) = horloge 8 MHz de l'ADS131M04 (nominal 8,192 MHz : les débits sont simplement mis à l'échelle).\n"
        "CAN-FD vers le Raspberry Pi par ISOW1044 (isolation 5 kV avec convertisseur intégré) : la masse du banc est la barre BT-,\n"
        "le PC ne doit jamais y être relié directement. Terminaison 120 Ω par pont à souder JP1.\n"
        "Affectation des broches vérifiée sur la base de données ST (STM32_open_pin_data) : fonctions alternatives et canaux ADC disponibles.\n"
        "Charges des quartz (10 pF) à ajuster selon la CL du quartz choisi.")
mcu = {
    1: "+3V3", 16: "+3V3", 32: "+3V3", 48: "+3V3", 64: "+3V3",
    15: "GND", 31: "GND", 47: "GND", 63: "GND", 27: "GND",
    28: "+3.3VA", 29: "+3.3VA",
    2: "GPIO_PC13", 3: "NC", 4: "NC", 5: "HSE_IN", 6: "HSE_OUT", 7: "NRST",
    8: "NTC1", 9: "NTC2", 10: "NTC3", 11: "NTC4",
    12: "ISENSE1", 13: "ISENSE2", 14: "UART_TX", 17: "UART_RX",
    18: "ADC_CS", 19: "SPI_SCK", 20: "SPI_MISO", 21: "SPI_MOSI",
    22: "NTC5", 23: "NTC6", 24: "ADC_DRDY", 25: "ADC_SYNC_RST", 26: "INA_ALERT",
    30: "FAN_PWM", 33: "ISENSE3", 34: "ISENSE4", 35: "CAN_FLT", 36: "NTC7", 37: "NTC8",
    38: "FAN_TACH", 39: "SAFE_OK", 40: "GPIO_PC8", 41: "GPIO_PC9",
    42: "ADC_CLK", 43: "LED_STAT", 44: "LED_ERR", 45: "CAN_RXD", 46: "CAN_TXD",
    49: "SWDIO", 50: "SWCLK", 51: "I2C_SCL",
    52: "GPIO_PC10", 53: "GPIO_PC11", 54: "GPIO_PC12", 55: "GPIO_PD2",
    56: "SWO", 57: "WDI", 58: "LOAD_REQ", 59: "CHG_REQ", 60: "I2C_SDA", 61: "BOOT0", 62: "MAIN_EN",
}
sh.add(Part(ref("U"), "MCU_ST_STM32G4:STM32G474RETx", "STM32G474RET6", "Package_QFP:LQFP-64_10x10mm_P0.5mm", mcu))
for _ in range(5):
    C(sh, "100nF", "+3V3", "GND")
C(sh, "4.7µF", "+3V3", "GND", "0805C")
C(sh, "100nF", "+3.3VA", "GND")
C(sh, "1µF", "+3.3VA", "GND")
sh.add(Part(ref("Y"), "Device:Crystal_GND24", "8 MHz", "Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm",
            {1: "HSE_IN", 3: "HSE_OUT", 2: "GND", 4: "GND"}))
C(sh, "10pF", "HSE_IN", "GND")
C(sh, "10pF", "HSE_OUT", "GND")
C(sh, "100nF", "NRST", "GND")
R(sh, "10k", "BOOT0", "GND")
sh.row()
sh.add(Part(ref("J"), "Connector:Conn_ARM_JTAG_SWD_10", "SWD", "Connector_PinHeader_1.27mm:PinHeader_2x05_P1.27mm_Vertical_SMD",
            {1: "+3V3", 2: "SWDIO", 3: "GND", 4: "SWCLK", 5: "GND", 6: "SWO", 7: "NC", 8: "NC", 9: "GND", 10: "NRST"}))
CONN(sh, 4, "UART debug", ["+3V3", "UART_TX", "UART_RX", "GND"], fp="Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical")
R(sh, "4.7k", "I2C_SCL", "+3V3")
R(sh, "4.7k", "I2C_SDA", "+3V3")
R(sh, "1k", "LED_STAT", "LED_STAT_A")
LED(sh, "Vert, état", "LED_STAT_A", "GND")
R(sh, "1k", "LED_ERR", "LED_ERR_A")
LED(sh, "Rouge, défaut", "LED_ERR_A", "GND")
sh.add(Part(ref("J"), "Connector_Generic:Conn_02x05_Odd_Even", "GPIO réserve", "Connector_PinHeader_2.54mm:PinHeader_2x05_P2.54mm_Vertical",
            {1: "GPIO_PC8", 2: "GPIO_PC9", 3: "GPIO_PC10", 4: "GPIO_PC11", 5: "GPIO_PC12", 6: "GPIO_PD2", 7: "GPIO_PC13", 8: "+3V3", 9: "GND", 10: "GND"}))
# CAN-FD isolé
sh.row()
sh.add(Part(ref("U"), "Interface_CAN_LIN:ISOW1044", "ISOW1044", "Package_SO:SOIC-20W_7.5x12.8mm_P1.27mm",
            {1: "+3V3", 2: "GND", 3: "CAN_TXD", 4: "GND", 5: "CAN_RXD", 6: "GND", 7: "NC", 8: "CAN_FLT", 9: "+5V", 10: "GND",
             11: "GND_ISO", 12: "VISO", 13: "VISO", 14: "NC", 15: "GND_ISO", 16: "GND_ISO", 17: "GND_ISO",
             18: "CAN_L", 19: "CAN_H", 20: "VISO"}))
R(sh, "10k", "CAN_FLT", "+3V3")
C(sh, "10nF", "+5V", "GND")
C(sh, "22µF", "+5V", "GND", "1206C")
C(sh, "100nF", "+3V3", "GND")
C(sh, "10nF", "VISO", "GND_ISO")
C(sh, "22µF", "VISO", "GND_ISO", "1206C")
C(sh, "100nF", "VISO", "GND_ISO")
R(sh, "120", "CAN_H", "CAN_TERM", "0805R")
sh.add(Part(ref("JP"), "Jumper:SolderJumper_2_Open", "Terminaison CAN", "Jumper:SolderJumper-2_P1.3mm_Open_RoundedPad1.0x1.5mm",
            {1: "CAN_TERM", 2: "CAN_L"}))
sh.add(Part(ref("D"), "Power_Protection:NUP2105L", "NUP2105L", "Package_TO_SOT_SMD:SOT-23", {1: "CAN_L", 2: "CAN_H", 3: "GND_ISO"}))
CONN(sh, 3, "CAN-FD vers superviseur", ["CAN_H", "CAN_L", "GND_ISO"])
CONN(sh, 3, "CAN-FD chaînage", ["CAN_H", "CAN_L", "GND_ISO"])

# ================================================================== 3. Mesure
sh = Sheet("Mesure", "mesure.kicad_sch", "Mesure : INA228, ADS131M04, CTN")
sheets.append(sh)
sh.note("MÉTROLOGIE (fait foi pour la capacité et la DCIR)\n"
        "Shunt externe 4 bornes 0,5 mΩ côté bas, entre la barre BT- (= GND carte) et le moins de la cellule. SH_P = borne côté barre BT-,\n"
        "SH_N = borne côté cellule : le courant de décharge est compté positif. Fils de mesure torsadés, jusqu'au shunt.\n"
        "INA228 : comptage coulomb et énergie (accumulateurs internes), filtre d'entrée 10 Ω / 100 nF (max 100 Ω selon TI).\n"
        "ADS131M04 : voie 0 = tension Kelvin de la cellule par pont couches minces 0,05 % (3,01k / 1k, 4,2 V -> 1,05 V, gamme ±1,2 V),\n"
        "voie 1 = même shunt au gain 32 (±37,5 mV), échantillonnée en même temps que la tension pour la DCIR. Voies 2 et 3 en réserve.\n"
        "Version HT (phase 2) : même carte, pont de la voie 0 remplacé par 100k / 1k et INA228 VBUS non câblé (limite 85 V).\n"
        "CTN 10 kΩ : 8 entrées ratiométriques sur +3.3VA, filtrées 1 kΩ / 100 nF.")
CONN(sh, 2, "Tension Kelvin cellule", ["VS_P", "VS_N"])
CONN(sh, 2, "Shunt Kelvin 0,5 mΩ", ["SH_P", "SH_N"])
sh.add(Part(ref("H"), "Mechanical:MountingHole_Pad", "GND_BT (point unique, cosse M3)", "MountingHole:MountingHole_3.2mm_M3_Pad_Via", {1: "GND"}))
R(sh, "10", "SH_P", "INA_INP")
R(sh, "10", "SH_N", "INA_INN")
C(sh, "100nF", "INA_INP", "INA_INN")
R(sh, "10", "VS_P", "INA_VBUS")
C(sh, "100nF", "INA_VBUS", "GND")
sh.add(Part(ref("U"), "banc:INA228", "INA228", "Package_SO:MSOP-10_3x3mm_P0.5mm",
            {10: "INA_INP", 9: "INA_INN", 8: "INA_VBUS", 2: "GND", 1: "GND", 4: "I2C_SDA", 5: "I2C_SCL", 3: "INA_ALERT", 6: "+3V3", 7: "GND"},
            datasheet="https://www.ti.com/lit/gpn/ina228"))
C(sh, "100nF", "+3V3", "GND")
R(sh, "10k", "INA_ALERT", "+3V3")
# ADS131M04
sh.row()
sh.add(Part(ref("U"), "banc:ADS131M04", "ADS131M04", "Package_SO:TSSOP-20_4.4x6.5mm_P0.65mm",
            {3: "VDIV_P", 4: "VDIV_N", 6: "SHA_P", 5: "SHA_N", 7: "AUX2_P", 8: "AUX2_N", 10: "AUX3_P", 9: "AUX3_N",
             12: "ADC_CS", 14: "SPI_SCK", 16: "SPI_MOSI", 15: "SPI_MISO", 13: "ADC_DRDY", 11: "ADC_SYNC_RST", 17: "ADC_CLK", 18: "ADC_CAP",
             1: "+3.3VA", 20: "+3V3", 2: "GND", 19: "GND"}, datasheet="https://www.ti.com/lit/gpn/ads131m04"))
C(sh, "220nF", "ADC_CAP", "GND")
C(sh, "1µF", "+3.3VA", "GND")
C(sh, "100nF", "+3.3VA", "GND")
C(sh, "100nF", "+3V3", "GND")
R(sh, "3.01k 0.05%", "VS_P", "VDIV_P")
R(sh, "1.00k 0.05%", "VDIV_P", "VS_N")
R(sh, "750", "VS_N", "VDIV_N")
C(sh, "10nF C0G", "VDIV_P", "VDIV_N")
R(sh, "100", "SH_P", "SHA_P")
R(sh, "100", "SH_N", "SHA_N")
C(sh, "47nF C0G", "SHA_P", "SHA_N")
sh.row()
CONN(sh, 4, "Entrées ADC réserve", ["AUX2_IN_P", "AUX2_IN_N", "AUX3_IN_P", "AUX3_IN_N"])
R(sh, "1k", "AUX2_IN_P", "AUX2_P")
R(sh, "1k", "AUX2_IN_N", "AUX2_N")
C(sh, "10nF C0G", "AUX2_P", "AUX2_N")
R(sh, "1k", "AUX3_IN_P", "AUX3_P")
R(sh, "1k", "AUX3_IN_N", "AUX3_N")
C(sh, "10nF C0G", "AUX3_P", "AUX3_N")
# CTN
sh.row()
ntc_pins = {}
for k in range(1, 9):
    ntc_pins[2 * k - 1] = f"NTC{k}_IN"
    ntc_pins[2 * k] = "GND"
sh.add(Part(ref("J"), "Connector_Generic:Conn_02x08_Odd_Even", "CTN 10k x8", "Connector_PinHeader_2.54mm:PinHeader_2x08_P2.54mm_Vertical", ntc_pins))
for k in range(1, 9):
    if k == 5:
        sh.row()
    R(sh, "10k 0.1%", "+3.3VA", f"NTC{k}_IN")
    R(sh, "1k", f"NTC{k}_IN", f"NTC{k}")
    C(sh, "100nF", f"NTC{k}", "GND")

# ================================================================== 4. Charge linéaire
sh = Sheet("Charge linéaire", "charge_lineaire.kicad_sch", "Charge linéaire 4 voies (4 x 12,5 A)")
sheets.append(sh)
sh.note("CHARGE LINÉAIRE 4 VOIES, 50 A AU TOTAL\n"
        "MOSFET IXTN200N10L2 et résistances de source 5 mΩ 4 bornes montés sur le dissipateur (hors carte). Par voie, connecteur :\n"
        "1 = grille, 2 = Kelvin haut de Rs (côté source), 3 = Kelvin bas de Rs (barre BT-). Ajouter 10 kΩ grille-source au pied du MOSFET.\n"
        "Consigne : DAC MCP4728 (réf. interne 2,048 V) / pont 6,2k-10k -> 1,26 V max -> 12,6 A max par voie, limite MATÉRIELLE.\n"
        "Mesure : INA181A1 (gain 20) -> 0,1 V/A. Régulation : intégrateur OPA2196 (10 kΩ / 10 nF), 470 Ω en série grille.\n"
        "Compensation à ajuster sur prototype (capacité de grille, longueur de câble).\n"
        "KILL (actif haut, tiré à 5 V) bloque les 4 grilles. Il n'est relâché que si LOAD_EN ET SAFE_OK sont hauts (Q en série).\n"
        "Pendant KILL, un 2N7002 court-circuite aussi chaque condensateur d'intégrateur : la sortie reste à la consigne (< 1,3 V, sous le seuil\n"
        "du MOSFET) et le courant démarre en rampe à la libération, sans pointe. Ventilateur : PWM inversée par le 2N7002 (à gérer dans le firmware).\n"
        "LOAD_EN est déjà verrouillé contre la charge (feuille Sécurité) : charge et décharge ne peuvent pas être actives ensemble.")
sh.add(Part(ref("U"), "Analog_DAC:MCP4728", "MCP4728", "Package_SO:MSOP-10_3x3mm_P0.5mm",
            {1: "+3V3", 10: "GND", 2: "I2C_SCL", 3: "I2C_SDA", 4: "GND", 5: "NC", 6: "DAC_1", 7: "DAC_2", 8: "DAC_3", 9: "DAC_4"}))
C(sh, "100nF", "+3V3", "GND")
C(sh, "10µF", "+3V3", "GND", "0805C")
# KILL logic
R(sh, "10k", "+5V", "KILL")
NMOS(sh, "2N7002", "LOAD_EN", "KILL", "KILL_MID")
NMOS(sh, "2N7002", "SAFE_OK", "KILL_MID", "GND")
def channel(n):
    sh.row()
    R(sh, "6.2k", f"DAC_{n}", f"SET{n}")
    R(sh, "10k", f"SET{n}", "GND")
    C(sh, "100nF", f"SET{n}", "GND")
    sh.add(Part(ref("U"), "Amplifier_Current:INA181", "INA181A1", "Package_TO_SOT_SMD:SOT-23-6",
                {3: f"RS{n}_P", 4: f"RS{n}_N", 2: "GND", 5: "GND", 6: "+5V", 1: f"ISENSE{n}"}))
    C(sh, "100nF", "+5V", "GND")
    R(sh, "10k", f"ISENSE{n}", f"FB{n}")
    C(sh, "10nF", f"OP{n}", f"FB{n}")
    R(sh, "470", f"OP{n}", f"GATE{n}")
    R(sh, "10k", f"GATE{n}", "GND")
    NMOS(sh, "2N7002", "KILL", f"GATE{n}", "GND")
    NMOS(sh, "2N7002", "KILL", f"OP{n}", f"FB{n}")  # anti-emballement : décharge l'intégrateur pendant KILL
    CONN(sh, 3, f"Voie {n} (G, Rs+, Rs-)", [f"GATE{n}", f"RS{n}_P", f"RS{n}_N"],
         fp="Connector_Phoenix_MC:PhoenixContact_MC_1,5_3-G-3.81_1x03_P3.81mm_Horizontal")


for a, b in ((1, 2), (3, 4)):
    channel(a)
    channel(b)
    sh.row()
    sh.add(Part(ref("U"), "Amplifier_Operational:OPA2196xD", "OPA2196", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
                {3: f"SET{a}", 2: f"FB{a}", 1: f"OP{a}", 5: f"SET{b}", 6: f"FB{b}", 7: f"OP{b}", 8: "+12V", 4: "GND"}))
    C(sh, "100nF", "+12V", "GND")
sh.row()
# Ventilateur
CONN(sh, 4, "Ventilateur 4 fils 12 V", ["GND", "+12V", "FAN_TACH_RAW", "FAN_PWM_OUT"],
     fp="Connector:FanPinHeader_1x04_P2.54mm_Vertical")
NMOS(sh, "2N7002", "FAN_PWM", "FAN_PWM_OUT", "GND")
R(sh, "100k", "FAN_PWM", "GND")
R(sh, "10k", "FAN_TACH_RAW", "+3V3")
R(sh, "1k", "FAN_TACH_RAW", "FAN_TACH")

# ================================================================== 5. Sécurité
sh = Sheet("Sécurité", "securite.kicad_sch", "Boucle de sécurité, chien de garde, relais")
sheets.append(sh)
sh.note("BOUCLE DE SÉCURITÉ CÂBLÉE (indépendante du logiciel)\n"
        "+12V -> F (200 mA) -> LOOP_OUT -> [arrêt d'urgence NF, porte NF, détecteur de fumée NF, thermostat 70 °C NF, hors carte] -> LOOP_IN\n"
        "-> contact K_WD (fermé si le chien de garde est satisfait) -> K_SAFE (auto-maintien, réarmement par bouton poussoir NO).\n"
        "K_SAFE fournit SAFE_12V : seule source des bobines du relais principal BT et du relais chargeur. SAFE_OK (3,2 V) informe le MCU\n"
        "et autorise les grilles de la charge linéaire. Tout contact ouvert ou chien de garde expiré (1,6 s) -> tout s'arrête, réarmement manuel.\n"
        "Verrouillage charge/décharge : CHG_REQ force LOAD_EN bas, et LOAD_EN force la commande du relais chargeur basse.\n"
        "Prototype uniquement : pour l'exploitation, remplacer K_SAFE par un module relais de sécurité certifié avec surveillance du bouton.")
TERM(sh, 2, "Boucle de sécurité (NF en série)", ["LOOP_OUT", "LOOP_IN"])
TERM(sh, 2, "Bouton de réarmement (NO)", ["LOOP_WD", "LATCH"])
sh.add(Part(ref("F"), "Device:Polyfuse", "200 mA", "Fuse:Fuse_1206_3216Metric", {1: "+12V", 2: "LOOP_OUT"}))
sh.add(Part(ref("F"), "Device:Polyfuse", "1,1 A", "Fuse:Fuse_1812_4532Metric", {1: "+12V", 2: "SAFE_SUPPLY"}))
# K_WD
sh.add(Part(ref("K"), "Relay:G2RL-1", "G2RL-1 12VDC (K_WD)", "Relay_THT:Relay_SPDT_Omron_G2RL-1",
            {"A1": "+12V", "A2": "WD_COIL", "11": "LOOP_IN", "14": "LOOP_WD", "12": "NC"}))
DIODE(sh, "1N4148W", "WD_COIL", "+12V", "Diode_SMD:D_SOD-123")
NMOS(sh, "AO3400A", "WD_OK", "WD_COIL", "GND")
sh.add(Part(ref("U"), "banc:TPS3431", "TPS3431", "Package_SON:HVSON-8-1EP_3x3mm_P0.65mm_EP1.6x2.4mm",
            {1: "+3V3", 2: "NC", 3: "+3V3", 4: "GND", 5: "+3V3", 6: "WDI", 7: "WD_OK", 8: "NC", 9: "GND"},
            datasheet="https://www.ti.com/lit/gpn/tps3431"))
C(sh, "100nF", "+3V3", "GND")
R(sh, "10k", "WD_OK", "+3V3")
# K_SAFE
sh.add(Part(ref("K"), "Relay:G2RL-2", "G2RL-2 12VDC (K_SAFE)", "Relay_THT:Relay_DPDT_Omron_G2RL-2",
            {"A1": "LATCH", "A2": "GND", "11": "LOOP_WD", "14": "LATCH", "12": "NC",
             "21": "SAFE_SUPPLY", "24": "SAFE_12V", "22": "NC"}))
DIODE(sh, "1N4148W", "GND", "LATCH", "Diode_SMD:D_SOD-123")
R(sh, "27k", "SAFE_12V", "SAFE_OK")
R(sh, "10k", "SAFE_OK", "GND")
C(sh, "100nF", "SAFE_OK", "GND")
R(sh, "4.7k", "SAFE_12V", "LED_SAFE_A")
LED(sh, "Vert, sécurité OK", "LED_SAFE_A", "GND")
# Relais externes
TERM(sh, 4, "Bobines relais BT (principal, chargeur)", ["SAFE_12V", "MAIN_COIL", "SAFE_12V", "CHG_COIL"])
R(sh, "100", "MAIN_EN", "MAIN_G")
R(sh, "100k", "MAIN_G", "GND")
NMOS(sh, "AO3400A", "MAIN_G", "MAIN_COIL", "GND")
DIODE(sh, "S1M", "MAIN_COIL", "SAFE_12V")
# Verrouillage charge / décharge
R(sh, "1k", "LOAD_REQ", "LOAD_EN")
R(sh, "100k", "LOAD_EN", "GND")
NMOS(sh, "2N7002", "CHG_REQ", "LOAD_EN", "GND")
R(sh, "1k", "CHG_REQ", "CHG_G")
R(sh, "100k", "CHG_G", "GND")
NMOS(sh, "2N7002", "LOAD_EN", "CHG_G", "GND")
NMOS(sh, "AO3400A", "CHG_G", "CHG_COIL", "GND")
DIODE(sh, "S1M", "CHG_COIL", "SAFE_12V")

ROOT_NOTES = ("CARTE DE MESURE ET VOIE BT — BANC DE TEST DE BATTERIES, PHASE 1 (rév. D, non routée)\n"
    "Mesure Kelvin d'une cellule ou d'un groupe 1S (2,5 à 4,2 V), décharge linéaire 4 x 12,5 A, pilotage d'un chargeur externe (Riden RD6024),\n"
    "8 CTN, boucle de sécurité câblée, liaison CAN-FD isolée vers le superviseur (Raspberry Pi 5).\n\n"
    "Connecteurs : 12 V, CAN x2, SWD, UART, GPIO réserve, Kelvin tension, Kelvin shunt, GND_BT, ADC réserve, CTN x8,\n"
    "4 voies de charge (grille, Rs+, Rs-), ventilateur, boucle de sécurité, réarmement, bobines des relais BT.\n\n"
    "ERC KiCad 10 : 0 erreur. Horloges CubeMX validées (170 MHz). AVANT ROUTAGE : références exactes des résistances de précision\n"
    "(pont 0,05 %, CTN 0,1 %) et du quartz (charges 10 pF). Empreintes vérifiées ; TPS3431 sur HVSON-8 3x3, pastille 1,6 x 2,4 mm (TI DRB0008K).\n"
    "Le fichier banc.kicad_sym contient les symboles INA228, ADS131M04 et TPS3431 dessinés d'après les fiches TI.")
gn = layout_and_write(PROJECT, sheets, OUT, "Banc de test batteries — carte de mesure et voie BT (phase 1)",
                      "Devantay Corp.", "2026-12-07", "D", root_notes=ROOT_NOTES)
write_custom_lib(f"{OUT}/banc.kicad_sym")
open(f"{OUT}/sym-lib-table", "w").write('(sym_lib_table\n  (lib (name "banc")(type "KiCad")(uri "${KIPRJMOD}/banc.kicad_sym")(options "")(descr "Symboles du banc de test"))\n)\n')
open(f"{OUT}/{PROJECT}.kicad_pro", "w").write('{\n  "meta": {"filename": "%s.kicad_pro", "version": 1},\n  "schematic": {"legacy_lib_dir": "", "legacy_lib_list": []},\n  "sheets": [%s]\n}\n' % (
    PROJECT, ", ".join('["%s", "%s"]' % (__import__("kgen").uid(PROJECT, "sheet", s.name), s.name) for s in sheets)))
for s in sheets:
    print(s.name, len(s.parts), "parts, paper", s.paper_used)
print("global nets:", len(gn))
import json
intended = {}
for s in sheets:
    for p in s.parts:
        if p.ref.startswith("#"):
            continue
        for pin, net in p.pinmap.items():
            if net != "NC":
                intended.setdefault(net, set()).add((p.ref, pin))
json.dump({k: sorted(v) for k, v in intended.items()}, open(f"{OUT}/../intended.json", "w"), indent=0)
