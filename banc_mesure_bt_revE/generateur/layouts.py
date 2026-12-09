"""Hand placement of every sheet (units of 2.54 mm, origin top left of A3)."""


def alimentation(d):
    y = 30
    d.text(12, 21, "Entrée 12 V, protection")
    d.put("J1", 12, y, mirror="y")
    d.put("#FLG2", 15, y + 5)
    d.put("F1", 20, y, rot=90)
    d.put("D1", 27, y, rot=180)
    d.put("#FLG1", 31, y - 3)
    d.put("D2", 34, y + 2.5, rot=270)
    d.put("C1", 41, y + 2.5)
    d.put("C2", 47, y + 2.5)
    d.put("C3", 53, y + 2.5)
    d.text(58, 21, "5 V (R-78E)")
    d.put("U1", 62, y)
    d.put("C4", 70, y + 2.5)
    d.put("C5", 76, y + 2.5)
    d.text(83, 21, "3,3 V numérique")
    d.put("U2", 87, y + 1)
    d.put("C6", 96, y + 2.5)
    d.put("C7", 102, y + 2.5)
    d.put("R1", 108, y + 2.5)
    d.put("D3", 108, y + 8.5, rot=90)
    d.text(114, 21, "3,3 V analogique")
    d.put("FB1", 116, y, rot=90)
    d.put("C8", 123, y + 2.5)
    d.put("C9", 129, y + 2.5)
    d.put("#FLG3", 133, y - 3)
    d.block("J1", "F1", "D1", "D2", "C1", "C2", "C3", "#FLG1", "U1", "C4", "C5", "U2", "C6", "C7", "R1", "D3",
            "FB1", "C8", "C9", "#FLG3", power=("+12V", "+5V", "+3V3", "+3.3VA"))


def mcu(d):
    # --- STM32 core: decoupling on top, crystal on the left, BOOT0 on the right
    d.text(16, 24, "STM32G474 : alimentation, quartz, BOOT0")
    d.put("U3", 55, 62)
    for k, x in enumerate((16, 21, 26, 31, 36, 41)):
        d.put(f"C{10 + k}", x, 35.5)
    d.stub(4, "U3.1", "U3.16", "U3.32", "U3.48", "U3.64", "U3.29")
    d.put("C16", 64, 33.5)
    d.put("C17", 68, 33.5)
    d.group("U3.28")                      # VREF+ : own +3.3VA symbol
    d.put("Y1", 28, 54, f={"side": "below", "dy": 2.5})
    d.put("C18", 22, 58)
    d.put("C19", 34, 58)
    d.put("R2", 76, 72.5)
    d.block("U3", "C10", "C11", "C12", "C13", "C14", "C15", "C16", "C17", "Y1", "C18", "C19", "R2",
            power=("+3V3", "+3.3VA"))
    # --- debug and user interface (top right)
    d.text(92, 22, "Debug SWD, UART, I2C, LED")
    d.put("J2", 98, 32)
    d.group("J2.3", "J2.9")
    d.put("C20", 111, 30.5)
    d.block("J2", "C20")
    d.put("J3", 125, 31)
    d.put("R3", 133, 31, rot=180)
    d.put("R4", 137, 31, rot=180)
    d.group("R3.2", "R4.2")
    d.put("R5", 147, 30.5)
    d.put("D4", 147, 36.5, rot=90)
    d.put("R6", 156, 30.5)
    d.put("D5", 156, 36.5, rot=90)
    d.block("R5", "D4")
    d.block("R6", "D5")
    d.text(92, 44, "GPIO réserve")
    d.put("J4", 100, 51)
    # --- isolated CAN-FD
    d.text(92, 58, "CAN-FD isolé (ISOW1044)")
    d.put("U4", 108, 78)
    d.put("C23", 99, 67.5)
    d.put("C21", 95, 65.5)
    d.put("C22", 91, 65.5)
    d.put("C24", 120, 66.5)
    d.put("C25", 124, 66.5)
    d.put("C26", 128, 66.5)
    d.put("R7", 96, 83, rot=180)
    d.group("U4.2", "U4.4")
    d.group("R7.2")
    d.group("U4.6", "U4.10")
    d.group("C24.2", "C25.2", "C26.2")
    d.group("U4.11", "U4.15")
    d.put("D6", 124, 82, rot=90)
    d.put("R8", 132, 80.5)
    d.put("JP1", 132, 86, rot=270)
    d.block("U4", "C21", "C22", "C23", "C24", "C25", "C26", "R7", "D6", "R8", "JP1", power=("+3V3", "+5V"))
    d.put("J5", 148, 78, mirror="y")
    d.put("J6", 148, 86, mirror="y")


def mesure(d):
    # --- INA228 : coulomb counter
    d.text(11, 24, "Courant et énergie (INA228)")
    d.put("J8", 13, 33, mirror="y")
    d.put("R9", 25, 33, rot=90)
    d.put("R10", 25, 37, rot=90)
    d.put("C27", 32, 35)
    d.stub(1, "C27.1", "C27.2")
    d.put("U5", 53, 40)
    d.put("R11", 37, 45, rot=90)
    d.put("C28", 43, 47.5)
    d.put("C29", 61, 31)
    d.put("R12", 67, 39, rot=180)
    d.group("R12.2")
    d.group("U5.2", "U5.1", "U5.7")
    d.put("H1", 13, 46)
    d.block("J8", "R9", "R10", "C27", "U5", "R11", "C28", "C29", "R12", power=("+3V3",))
    # --- input networks of the ADC
    d.text(11, 54, "Entrées de l'ADS131M04")
    d.put("J7", 13, 60, mirror="y")
    d.put("R13", 25, 62.5)
    d.put("R14", 25, 68.5)
    d.put("R15", 33, 72, rot=90)
    d.put("C34", 40, 69)
    d.block("J7", "R13", "R14", "R15", "C34")
    d.put("R16", 25, 80, rot=90)
    d.put("R17", 25, 86, rot=90)
    d.put("C35", 33, 83)
    d.stub(3, "C35.1", "C35.2")
    d.block("R16", "R17", "C35")
    d.put("J9", 13, 93, mirror="y")
    d.put("R18", 29, 92, rot=90)
    d.put("R19", 29, 97, rot=90)
    d.put("C36", 37, 94.5)
    d.stub(2, "C36.1", "C36.2")
    d.block("R18", "R19", "C36")
    d.put("R20", 29, 103, rot=90)
    d.put("R21", 29, 108, rot=90)
    d.put("C37", 37, 105.5)
    d.stub(2, "C37.1", "C37.2")
    d.block("R20", "R21", "C37")
    # --- ADS131M04
    d.text(52, 54, "ADC 24 bits ADS131M04")
    d.put("U6", 72, 74)
    d.put("C31", 58, 64.5)
    d.put("C32", 63, 64.5)
    d.put("C33", 84, 64.5)
    d.put("C30", 86, 81.5)
    d.group("U6.2", "U6.19")
    d.block("U6", "C30", "C31", "C32", "C33", power=("+3V3", "+3.3VA"))
    # --- 8 NTC inputs
    d.text(96, 22, "CTN x8 (ratiométriques sur +3.3VA)")
    d.put("J10", 100, 42, mirror="y")
    d.group(*[f"J10.{2 * k}" for k in range(1, 9)])
    for k in range(1, 9):
        cx = 110 if k <= 4 else 135
        cy = 27 + ((k - 1) % 4) * 16
        rp, rs, c = f"R{20 + 2 * k}", f"R{21 + 2 * k}", f"C{37 + k}"
        d.put(rp, cx + 4, cy + 2)
        d.put(rs, cx + 9, cy + 5, rot=90)
        d.put(c, cx + 14, cy + 7.5)
        d.block(rp, rs, c)


CH = {1: dict(rd="R39", rs="R40", cs="C48", ina="U8", cd="C49", rf="R41", ci="C50", rg="R42", rp="R43", qk="Q3", qi="Q4", j="J11", opa=("U10", 1)),
      2: dict(rd="R44", rs="R45", cs="C51", ina="U9", cd="C52", rf="R46", ci="C53", rg="R47", rp="R48", qk="Q5", qi="Q6", j="J12", opa=("U10", 2)),
      3: dict(rd="R49", rs="R50", cs="C55", ina="U11", cd="C56", rf="R51", ci="C57", rg="R52", rp="R53", qk="Q7", qi="Q8", j="J13", opa=("U13", 1)),
      4: dict(rd="R54", rs="R55", cs="C58", ina="U12", cd="C59", rf="R56", ci="C60", rg="R57", rp="R58", qk="Q9", qi="Q10", j="J14", opa=("U13", 2))}


def channel(d, n, ox, oy):
    c = CH[n]
    d.text(ox + 2, oy + 1, f"Voie {n}", size=1.8)
    d.put(c["rd"], ox + 8, oy + 5, rot=90)
    d.put(c["rs"], ox + 14, oy + 8.5)
    d.put(c["cs"], ox + 19, oy + 8.5)
    d.stub(4, f"{c['rs']}.1", f"{c['cs']}.1")
    ref, unit = c["opa"]
    d.put(ref, ox + 30, oy + 6, unit=unit)
    d.put(c["ci"], ox + 30, oy + 10, rot=270)
    d.put(c["qi"], ox + 30, oy + 15.5, rot=90, mirror="y")
    d.put(c["rf"], ox + 22, oy + 17, rot=90)
    d.put(c["ina"], ox + 12, oy + 22)
    d.put(c["cd"], ox + 5, oy + 16.5)
    d.put(c["rg"], ox + 39, oy + 6, rot=90)
    d.put(c["rp"], ox + 43, oy + 9.5)
    d.stub(4, f"{c['rp']}.1")
    d.put(c["qk"], ox + 51, oy + 10)
    d.stub(4, f"{c['qk']}.3")
    d.put(c["j"], ox + 60, oy + 7, f={"side": "tr", "dy": -0.5})
    ina = c["ina"]
    d.group(f"{ina}.2", f"{ina}.5")
    for p in (f"{c['j']}.2", f"{c['j']}.3", f"{ina}.3", f"{ina}.4"):
        d.group(p)
    d.block(c["rd"], c["rs"], c["cs"], f"{ref}:{unit}", c["ci"], c["qi"], c["rf"], ina, c["cd"], c["rg"], c["rp"], c["qk"], c["j"],
            power=("+5V",))


def charge(d):
    channel(d, 1, 4, 20)
    channel(d, 2, 65, 20)
    channel(d, 3, 4, 52)
    channel(d, 4, 65, 52)
    # --- DAC
    d.text(130, 20, "Consignes (DAC MCP4728)", size=1.8)
    d.put("U7", 149, 31)
    d.put("C46", 131, 25.5)
    d.put("C47", 137, 25.5)
    d.group("U7.4", "U7.10")
    d.block("U7", "C46", "C47", power=("+3V3",))
    # --- KILL
    d.text(130, 42, "Blocage des grilles (KILL)", size=1.8)
    d.put("R38", 145, 49.5)
    d.put("Q1", 144, 55)
    d.put("Q2", 144, 61)
    d.block("R38", "Q1", "Q2")
    # --- op-amp supplies
    d.text(130, 69, "Alimentation des OPA2196", size=1.8)
    d.put("U10", 136, 77, unit=3)
    d.put("C54", 141, 77)
    d.put("U13", 150, 77, unit=3)
    d.put("C61", 155, 77)
    d.block("U10:3", "C54", power=("+12V",))
    d.block("U13:3", "C61", power=("+12V",))
    # --- fan
    d.text(6, 86, "Ventilateur 4 fils", size=1.8)
    d.put("J15", 44, 102, rot=270)
    d.put("Q11", 34, 96)
    d.put("R59", 28, 99.5)
    d.put("R60", 54, 92, rot=180)
    d.put("R61", 60, 95, rot=90)
    d.block("J15", "Q11", "R59", "R60", "R61")


def securite(d):
    # --- hardwired loop, watchdog relay K_WD, latching relay K_SAFE
    d.text(8, 20, "Boucle de sécurité, relais chien de garde (K1) et relais à auto-maintien (K2)", size=1.8)
    d.put("F2", 14, 36, rot=90)
    d.put("J16", 20, 39, mirror="y", f={"side": "below"})
    d.put("K1", 32, 38, mirror="y", f={"side": "bl", "dx": -5, "dy": 1.5})
    d.put("D7", 39, 38, rot=270)
    d.put("Q12", 37, 48)
    d.put("J17", 46, 27, mirror="y")
    d.put("K2", 60, 38)
    d.put("D8", 52, 38, rot=270)
    d.put("F3", 70, 46, rot=270)
    d.put("R63", 78, 38)
    d.put("R64", 78, 44)
    d.put("C63", 83, 44)
    d.put("R65", 90, 38)
    d.put("D9", 90, 44, rot=90)
    d.group("F2.1")
    d.group("F3.1")
    d.block("F2", "J16", "K1", "D7", "Q12", "J17", "K2", "D8", "F3", "R63", "R64", "C63", "R65", "D9", power=("+12V",))
    # --- watchdog
    d.text(8, 56, "Chien de garde TPS3431 (1,6 s)", size=1.8)
    d.put("U14", 15.5, 66)
    d.put("C62", 24, 60.5)
    d.put("R62", 28, 63.5, rot=180)
    d.group("U14.1", "C62.1", "R62.2", "U14.3", "U14.5")
    d.group("U14.4", "U14.9")
    d.block("U14", "C62", "R62")
    # --- main relay driver
    d.text(42, 56, "Relais principal BT", size=1.8)
    d.put("R66", 46, 68, rot=90)
    d.put("R67", 52, 71.5)
    d.stub(4, "R67.1")
    d.put("Q13", 60, 68)
    d.stub(4, "Q13.3")
    d.put("D10", 61, 61, rot=270)
    d.block("R66", "R67", "Q13", "D10")
    # --- charge / discharge interlock and charger relay
    d.text(8, 80, "Verrouillage charge / décharge et relais du chargeur", size=1.8)
    d.put("R68", 12, 88, rot=90)
    d.put("R69", 18, 91.5)
    d.stub(4, "R69.1")
    d.put("Q14", 24, 92)
    d.stub(4, "Q14.3")
    d.block("R68", "R69", "Q14")
    d.put("R70", 42, 88, rot=90)
    d.put("R71", 48, 91.5)
    d.stub(4, "R71.1")
    d.put("Q15", 54, 92)
    d.stub(4, "Q15.3")
    d.put("Q16", 64, 88)
    d.stub(4, "Q16.3")
    d.put("D11", 65, 81, rot=270)
    d.block("R70", "R71", "Q15", "Q16", "D11")
    d.text(84, 80, "Bobines des relais BT (hors carte)", size=1.8)
    d.put("J18", 96, 90)


SHEETS = {"Alimentation": alimentation, "MCU et CAN-FD": mcu, "Mesure": mesure,
          "Charge linéaire": charge, "Sécurité": securite}
