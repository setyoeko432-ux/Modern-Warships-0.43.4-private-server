import json
import os

def patch_offline_game():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    extracted_dir = os.path.join(base_dir, "extracted", "assets", "offline")
    if not os.path.isdir(extracted_dir):
        extracted_dir = os.path.join(base_dir, "offline_data")

    title_path = os.path.join(extracted_dir, "title-data.json")
    catalog_path = os.path.join(extracted_dir, "catalog.json")
    players_path = os.path.join(extracted_dir, "players.json")
    seed_path = os.path.join(extracted_dir, "player-seed.json")

    # 1. Patch title-data.json
    print("Patching title-data.json...")
    with open(title_path, "r", encoding="utf-8") as f:
        title_raw = json.load(f)

    ver_key = list(title_raw.keys())[0]
    inner = json.loads(title_raw[ver_key])

    # Enable Hard Currency (Gold) and show currencies
    inner["settings"]["disableHardCurrency"] = False
    inner["settings"]["hideZeroCurrencies"] = False
    inner["settings"]["unlockHiddedItems"] = True
    inner["settings"]["starterOfferAutoShowInterval"] = 999999

    # Ensure currency UI widgets are visible at level 0
    inner["currencyVisibility"] = [
        {"currencyCode": "SF", "level": 0},
        {"currencyCode": "HD", "level": 0},
        {"currencyCode": "RS", "level": 0},
        {"currencyCode": "DT", "level": 0},
        {"currencyCode": "PL", "level": 0},
        {"currencyCode": "UP", "level": 0},
    ]

    # Ensure battle end rewards (soft currency & exp/rank) have valid drop rates per tier
    inner["dropRate"] = [
        {"tier": 0, "softRate": 1.0, "expRate": 1.0},
        {"tier": 1, "softRate": 1.5, "expRate": 1.5},
        {"tier": 2, "softRate": 2.0, "expRate": 2.0},
    ]

    # Rebalance Ship HP per Tier & Class:
    # Tier 1 (tier 0): 50k - 100k
    # Tier 2 (tier 1): 125k - 450k
    # Tier 3 (tier 2): 450k - 1,000,000
    ship_hp_rebalance = {
        # Tier 1 (tier 0)
        "Hurricane": 50000.0,
        "FortWorth": 75000.0,
        "Type056": 80000.0,
        "Sovetsk": 100000.0,
        # Tier 2 (tier 1)
        "IndependenceLC2": 125000.0,
        "Loon": 135000.0,
        "Seawolf": 140000.0,
        "Type636": 145000.0,
        "GradSviyajinsk": 185000.0,
        "Kursk": 210000.0,
        "AdmiralGrigorovich": 215000.0,
        "Type053H2G": 220000.0,
        "AdmiralPanteleev": 225000.0,
        "Barrakuda": 235000.0,
        "Type054": 235000.0,
        "YaroslavMudryi": 240000.0,
        "Kurama": 240000.0,
        "CaioDuilio": 255000.0,
        "Project941Bis": 260000.0,
        "Chennai": 260000.0,
        "Duncan": 265000.0,
        "ArleighBurke": 280000.0,
        "Type052D": 290000.0,
        "KDDX": 300000.0,
        "Gravely": 320000.0,
        "Cavour": 380000.0,
        "AdmiralKuznetzov": 405000.0,
        "Shandong": 420000.0,
        "Nimitz": 445000.0,
        "QueenElizabeth": 450000.0,
        # Tier 3 (tier 2)
        "Type094": 450000.0,
        "DmitryDonskoy": 500000.0,
        "YuriyDolgorukiy": 550000.0,
        "Ashigara": 560000.0,
        "PortRoyal": 580000.0,
        "AdmiralUshakov": 610000.0,
        "VellaGulf": 640000.0,
        "Type055": 670000.0,
        "Varyag": 700000.0,
        "Zumwalt": 720000.0,
        "Ulyanovsk": 780000.0,
        "PyotrVelikiy": 810000.0,
        "AdmiralNahimov": 850000.0,
        "GeraldFord": 860000.0,
        "Nemesis": 940000.0,
        "Yamato": 1000000.0,
    }
    # Buff RepairKit heal percentage (0.01 -> 0.05) to stay respectable for 50k-1M ship HP pools
    inner["settings"]["battleConsumablesMax"] = 8
    inner["settings"]["requiredLevelToPlayOnline"] = 1
    inner["settings"]["battleRoundTimerMax"] = 1800  # 30 minutes
    for ship in inner.get("ships", []):
        rname = ship.get("resourceName")
        if rname in ship_hp_rebalance:
            ship["health"] = ship_hp_rebalance[rname]
        ship["healthRegenPrecent"] = 0.05
        ship["healthRegenTime"] = 5.0

    # Increase speed of slow ships by class in 25-50 knots range (finalSpeed ~= knots / 1.94384)
    ship_speed_rebalance = {
        # Carrier (C5): 25 - 30 knots
        "AdmiralKuznetzov": 12.9,
        "Cavour": 13.4,
        "QueenElizabeth": 13.9,
        "Nimitz": 14.4,
        "Shandong": 14.4,
        "Ulyanovsk": 14.9,
        "GeraldFord": 15.4,
        "Nemesis": 15.4,
        # Battleship (C4): 28 knots
        "Yamato": 14.4,
        # Submarine (C6): 28 - 35 knots
        "Project941Bis": 14.4,
        "Kursk": 15.4,
        "DmitryDonskoy": 15.9,
        "Barrakuda": 16.5,
        "YuriyDolgorukiy": 17.0,
        "Type636": 17.5,
        "Seawolf": 18.0,
        # Cruiser (C3): 33 - 35 knots
        "PyotrVelikiy": 17.0,
        "AdmiralNahimov": 18.0,
        # Destroyer (C2) & Frigate (C1): 37 - 39 knots
        "AdmiralPanteleev": 19.0,
        "YaroslavMudryi": 20.0,
        # Corvette (C0): 46 - 48 knots
        "FortWorth": 23.7,
        "Sovetsk": 24.7,
    }
    for ship in inner.get("ships", []):
        rname = ship.get("resourceName")
        if rname in ship_speed_rebalance:
            ship["finalSpeed"] = ship_speed_rebalance[rname]

    # Rebalance Aircraft & Helicopter HP Pool (10,000 - 25,000)
    aircraft_hp_rebalance = {
        # Fighters & Strike Fighters
        "J10": 10000.0,
        "Harrier": 10500.0,
        "F18": 11000.0,
        "J15": 11500.0,
        "YamatoAircraft": 11500.0,
        "MIG29": 12000.0,
        "F15": 12500.0,
        "SU34": 13500.0,
        "SU57A": 15000.0,
        "F22": 16000.0,
        "SU57B": 16500.0,
        "F35": 17500.0,
        "F37": 19000.0,
        # Drones
        "MQ9": 18000.0,
        "X47B": 22000.0,
        "C70": 25000.0,
    }
    heli_hp_rebalance = {
        "KA27": 10000.0,
        "Harbin": 10500.0,
        "BlackHawk": 11500.0,
        "S97Raider": 13500.0,
        "AH64": 14500.0,
        "Invictus": 15000.0,
        "Z10": 15500.0,
        "KA52": 16500.0,
        "Osprey": 18500.0,
        "RAH66": 20000.0,
        "Z19": 21000.0,
        "KA58": 22000.0,
    }
    # Rebalance Aircraft & Helicopter Speeds (faster than 25-50 knot ships)
    # 1 unit ~= 1.94384 knots
    aircraft_speed_rebalance = {
        # Fighters / Interceptors (fast, agile)
        "J10":            {"max": 68.0, "forsage": 96.0,  "min": 28.0, "accel": 2.5, "rot": 36.0},
        "F18":            {"max": 60.0, "forsage": 88.0,  "min": 25.0, "accel": 2.3, "rot": 38.0},
        "J15":            {"max": 58.0, "forsage": 84.0,  "min": 24.0, "accel": 2.2, "rot": 38.0},
        "MIG29":          {"max": 64.0, "forsage": 92.0,  "min": 26.0, "accel": 2.4, "rot": 36.0},
        "F15":            {"max": 62.0, "forsage": 90.0,  "min": 26.0, "accel": 2.3, "rot": 32.0},
        "SU57A":          {"max": 72.0, "forsage": 102.0, "min": 30.0, "accel": 2.7, "rot": 36.0},
        "F22":            {"max": 75.0, "forsage": 105.0, "min": 32.0, "accel": 2.8, "rot": 40.0},
        "SU57B":          {"max": 68.0, "forsage": 96.0,  "min": 28.0, "accel": 2.5, "rot": 36.0},
        # Strike Fighters / VTOL / Hydroaircraft
        "Harrier":        {"max": 44.0, "forsage": 66.0,  "min": 8.0,  "accel": 2.0, "rot": 34.0},
        "YamatoAircraft": {"max": 42.0, "forsage": 62.0,  "min": 16.0, "accel": 1.9, "rot": 36.0},
        "SU34":           {"max": 50.0, "forsage": 76.0,  "min": 20.0, "accel": 2.0, "rot": 34.0},
        "F35":            {"max": 56.0, "forsage": 84.0,  "min": 8.0,  "accel": 2.3, "rot": 38.0},
        "F37":            {"max": 58.0, "forsage": 88.0,  "min": 22.0, "accel": 2.3, "rot": 42.0},
        # Drones / UCAV
        "MQ9":            {"max": 38.0, "forsage": 58.0,  "min": 12.0, "accel": 1.8, "rot": 45.0},
        "X47B":           {"max": 54.0, "forsage": 82.0,  "min": 20.0, "accel": 2.1, "rot": 42.0},
        "C70":            {"max": 52.0, "forsage": 78.0,  "min": 18.0, "accel": 2.0, "rot": 45.0},
    }
    heli_speed_rebalance = {
        "KA27":      {"max": 32.0, "forsage": 58.0, "accel": 2.2, "rot": 45.0},
        "Harbin":    {"max": 34.0, "forsage": 60.0, "accel": 2.2, "rot": 38.0},
        "BlackHawk": {"max": 33.0, "forsage": 59.0, "accel": 2.2, "rot": 35.0},
        "AH64":      {"max": 36.0, "forsage": 64.0, "accel": 2.3, "rot": 42.0},
        "Invictus":  {"max": 37.0, "forsage": 65.0, "accel": 2.3, "rot": 38.0},
        "Z10":       {"max": 38.0, "forsage": 66.0, "accel": 2.3, "rot": 36.0},
        "KA52":      {"max": 35.0, "forsage": 62.0, "accel": 2.3, "rot": 45.0},
        "RAH66":     {"max": 39.0, "forsage": 68.0, "accel": 2.4, "rot": 38.0},
        "KA58":      {"max": 38.0, "forsage": 66.0, "accel": 2.4, "rot": 45.0},
        "Osprey":    {"max": 41.0, "forsage": 70.0, "accel": 2.2, "rot": 36.0},
        "S97Raider": {"max": 43.0, "forsage": 72.0, "accel": 2.5, "rot": 45.0},
        "Z19":       {"max": 44.0, "forsage": 72.0, "accel": 2.5, "rot": 40.0},
    }

    for ac in inner.get("aircrafts", []):
        rn = ac.get("resourceName")
        if rn in aircraft_hp_rebalance:
            ac["health"] = aircraft_hp_rebalance[rn]
        if rn in aircraft_speed_rebalance:
            sp = aircraft_speed_rebalance[rn]
            ac["speedMax"] = sp["max"]
            ac["forsageSpeed"] = sp["forsage"]
            ac["speedMin"] = sp["min"]
            ac["speedAcceleration"] = sp["accel"]
            ac["rotationSpeed"] = sp["rot"]
    for hc in inner.get("helicopters", []):
        rn = hc.get("resourceName")
        if rn in heli_hp_rebalance:
            hc["health"] = heli_hp_rebalance[rn]
        if rn in heli_speed_rebalance:
            sp = heli_speed_rebalance[rn]
            hc["speedMax"] = sp["max"]
            hc["forsageSpeed"] = sp["forsage"]
            hc["speedAcceleration"] = sp["accel"]
            hc["rotationSpeed"] = sp["rot"]

    # Allow all missiles to launch from underwater (for submarines)
    for sub in inner.get("subsystems", []):
        if sub.get("subsystemType") == 4 or sub.get("itemClass") == 0:
            sub["useUnderwater"] = True

    # Index weapons, projectiles, and cruiseMissiles by resourceName
    weapons_by_name = {w["resourceName"]: w for w in inner.get("weapons", [])}
    projs_by_name = {p["resourceName"]: p for p in inner.get("projectiles", [])}
    cmiss_by_name = {c["resourceName"]: c for c in inner.get("cruiseMissiles", [])}

    # Rebalance Missile Salvo Counts (lauchCnt & lauchDelayMax)
    missile_salvo_rebalance = {
        "MK208":    {"cnt": 4, "delay": 0.18},
        "RIM161":   {"cnt": 3, "delay": 0.20},
        "CJ20":     {"cnt": 3, "delay": 0.30},
        "X35":      {"cnt": 3, "delay": 0.35},
        "CJ10":     {"cnt": 2, "delay": 0.35},
        "Harpoon":  {"cnt": 2, "delay": 0.35},
        "Tomahawk": {"cnt": 2, "delay": 0.35},
        "RGM184":   {"cnt": 2, "delay": 0.30},
        "Kalibr":   {"cnt": 2, "delay": 0.40},
        "YJ18":     {"cnt": 2, "delay": 0.40, "reload": 10.0},
        "BrahMos":  {"cnt": 2, "delay": 0.40, "reload": 16.0},
    }
    for w_name, cfg in missile_salvo_rebalance.items():
        w = weapons_by_name.get(w_name)
        if w:
            w["lauchCnt"] = cfg["cnt"]
            w["lauchDelayMax"] = cfg["delay"]
            if "reload" in cfg:
                w["reloadTimeMax"] = cfg["reload"]

    def set_proj_stats(proj_name, dmg=None, start_spd=None, max_spd=None, hp=None):
        obj = cmiss_by_name.get(proj_name) or projs_by_name.get(proj_name)
        if not obj:
            return
        if dmg is not None:
            obj["damage"] = dmg
        if start_spd is not None:
            obj["startSpeed"] = start_spd
        if max_spd is not None:
            obj["maxSpeed"] = max_spd
        if hp is not None and "health" in obj:
            obj["health"] = hp

    # Rebalance Ship Missiles (speed around median ~135 for ~2000u engagement, damage by class)
    ship_missile_rebalance = {
        # Light / Tactical / Anti-Sub
        "R77":       {"dmg": 2500,  "start": 80.0,  "max": 160.0, "hp": None},
        "RIM161":    {"dmg": 6500,  "start": 60.0,  "max": 175.0, "hp": 150.0},
        "MK208":     {"dmg": 5500,  "start": 60.0,  "max": 165.0, "hp": 150.0},
        "HellFire":  {"dmg": 4500,  "start": 50.0,  "max": 160.0, "hp": None},
        "HJ10":      {"dmg": 8000,  "start": 50.0,  "max": 160.0, "hp": None},
        "PTUR":      {"dmg": 14000, "start": 55.0,  "max": 165.0, "hp": None},
        "RUM139":    {"dmg": 15000, "start": 60.0,  "max": 180.0, "hp": 180.0},
        # Standard Anti-Ship
        "CJ10":      {"dmg": 22000, "start": 45.0,  "max": 130.0, "hp": None},
        "CJ20":      {"dmg": 18000, "start": 45.0,  "max": 135.0, "hp": None},
        "Harpoon":   {"dmg": 24000, "start": 45.0,  "max": 130.0, "hp": 220.0},
        "Kalibr":    {"dmg": 28000, "start": 45.0,  "max": 135.0, "hp": None},
        "X35":       {"dmg": 20000, "start": 50.0,  "max": 145.0, "hp": None},
        "Moskit":    {"dmg": 30000, "start": 55.0,  "max": 140.0, "hp": 260.0},
        "Tomahawk":  {"dmg": 32000, "start": 45.0,  "max": 125.0, "hp": 280.0},
        # Heavy / Strategic Anti-Ship
        "EMPMissile":{"dmg": 38000, "start": 50.0,  "max": 140.0, "hp": None},
        "Onix":      {"dmg": 42000, "start": 55.0,  "max": 150.0, "hp": 320.0},
        "YJ18":      {"dmg": 48000, "start": 55.0,  "max": 155.0, "hp": None},
        "P700Granit":{"dmg": 75000, "start": 40.0,  "max": 115.0, "hp": None},
    }
    for wname, cfg in ship_missile_rebalance.items():
        w = weapons_by_name.get(wname)
        if w:
            set_proj_stats(w["projectile"], cfg["dmg"], cfg["start"], cfg["max"], cfg["hp"])

    # Rebalance Aircraft & Helicopter Armaments (boosted for 50k-1M ship HP & 10k-25k air HP)
    air_armament_rebalance = {
        # Air-launched cruise / heavy missiles
        "RGM184":           {"dmg": 20000, "start": 60.0, "max": 155.0, "hp": 220.0},
        "AircraftX35":      {"dmg": 28000, "start": 60.0, "max": 160.0, "hp": 240.0},
        "AGM158":           {"dmg": 38000, "start": 70.0, "max": 165.0, "hp": 280.0},
        "BrahMos":          {"dmg": 45000, "start": 75.0, "max": 185.0, "hp": 320.0},
        "TomahawkNuke":     {"dmg": 55000, "start": 65.0, "max": 150.0, "hp": 350.0},
        "OnixCluster":      {"dmg": 60000, "start": 75.0, "max": 180.0, "hp": 340.0},
        "Zircon":           {"dmg": 65000, "start": 90.0, "max": 210.0, "hp": 380.0},
        "AircraftZircon":   {"dmg": 85000, "start": 95.0, "max": 220.0, "hp": 420.0},
        # Air-to-surface bombs / rockets / torpedoes
        "AGM88Harm":        {"dmg": 6000,  "start": None, "max": None, "hp": None},
        "AircraftLAU3":     {"dmg": 3600,  "start": None, "max": None, "hp": None},
        "AircraftMark50":   {"dmg": 28000, "start": None, "max": None, "hp": None},
        "GBU31":            {"dmg": 16000, "start": None, "max": None, "hp": None},
        "J15Missiles":      {"dmg": 5500,  "start": None, "max": None, "hp": None},
        "KAB1500":          {"dmg": 15000, "start": None, "max": None, "hp": None},
        "KAB500":           {"dmg": 24000, "start": None, "max": None, "hp": None},
        "MK82":             {"dmg": 20000, "start": None, "max": None, "hp": None},
        "SPEAR3":           {"dmg": 9000,  "start": None, "max": None, "hp": None},
        "HelicopterLAU3":   {"dmg": 2800,  "start": None, "max": None, "hp": None},
        "HelicopterMark50": {"dmg": 22000, "start": None, "max": None, "hp": None},
        # Aircraft / Helicopter cannons
        "2A42":             {"dmg": 1800,  "start": None, "max": None, "hp": None},
        "Aden":             {"dmg": 1200,  "start": None, "max": None, "hp": None},
        "GAU17":            {"dmg": 900,   "start": None, "max": None, "hp": None},
        "GAU22":            {"dmg": 2000,  "start": None, "max": None, "hp": None},
        "GAU8":             {"dmg": 350,   "start": None, "max": None, "hp": None},
        "GSH23":            {"dmg": 900,   "start": None, "max": None, "hp": None},
        "GSH31":            {"dmg": 1400,  "start": None, "max": None, "hp": None},
        "KA582A42":         {"dmg": 1800,  "start": None, "max": None, "hp": None},
        "M197":             {"dmg": 1500,  "start": None, "max": None, "hp": None},
        "M230":             {"dmg": 1700,  "start": None, "max": None, "hp": None},
        "Vulcan":           {"dmg": 1400,  "start": None, "max": None, "hp": None},
        "XM301":            {"dmg": 1700,  "start": None, "max": None, "hp": None},
        "Z19M197":          {"dmg": 1500,  "start": None, "max": None, "hp": None},
        # Air-to-air missiles
        "K13":              {"dmg": 2200,  "start": None, "max": None, "hp": None},
        "OSAM":             {"dmg": 2000,  "start": None, "max": None, "hp": None},
        "PL8":              {"dmg": 2800,  "start": None, "max": None, "hp": None},
    }
    for wname, cfg in air_armament_rebalance.items():
        w = weapons_by_name.get(wname)
        if w:
            set_proj_stats(w["projectile"], cfg["dmg"], cfg["start"], cfg["max"], cfg["hp"])

    # Rebalance AA (Anti-Aircraft) effectiveness against 10k-25k HP aircraft & 150-420 HP missiles
    aa_rebalance = {
        # Autocannons / CIWS / Lasers (high fire-rate)
        "YamatoAA27mm": {"rng": 300.0, "dmg": 65,   "start": None,  "max": None},
        "HitroleG":     {"rng": 480.0, "dmg": 75,   "start": None,  "max": None},
        "AK630":        {"rng": 280.0, "dmg": 85,   "start": None,  "max": None},
        "Phalax":       {"rng": 380.0, "dmg": 90,   "start": None,  "max": None},
        "AK6302":       {"rng": 340.0, "dmg": 95,   "start": None,  "max": None},
        "Kashtan":      {"rng": 300.0, "dmg": 100,  "start": None,  "max": None},
        "Type730":      {"rng": 420.0, "dmg": 115,  "start": None,  "max": None},
        "ANSEQ3":       {"rng": 320.0, "dmg": 140,  "start": None,  "max": None},
        "Type1130":     {"rng": 400.0, "dmg": 145,  "start": None,  "max": None},
        "9K502":        {"rng": 550.0, "dmg": 420,  "start": None,  "max": None},
        "M242":         {"rng": 650.0, "dmg": 750,  "start": None,  "max": None},
        # SAM / Missile AA
        "AIM4":         {"rng": 750.0, "dmg": 1400, "start": 90.0,  "max": 160.0},
        "AIM9":         {"rng": 800.0, "dmg": 2200, "start": 95.0,  "max": 170.0},
        "Gibka":        {"rng": 480.0, "dmg": 1800, "start": 95.0,  "max": 165.0},
        "RIM116":       {"rng": 560.0, "dmg": 2400, "start": 100.0, "max": 175.0},
        "SeaRAM":       {"rng": 580.0, "dmg": 2600, "start": 110.0, "max": 185.0},
        "HHQ10":        {"rng": 450.0, "dmg": 3200, "start": 100.0, "max": 175.0},
        "HQ7":          {"rng": 500.0, "dmg": 3400, "start": 100.0, "max": 175.0},
        "RIM7":         {"rng": 650.0, "dmg": 4200, "start": 110.0, "max": 185.0},
        "Uragan":       {"rng": 620.0, "dmg": 5200, "start": 110.0, "max": 185.0},
    }
    for wname, cfg in aa_rebalance.items():
        w = weapons_by_name.get(wname)
        if w:
            w["fireRange"] = cfg["rng"]
            set_proj_stats(w["projectile"], cfg["dmg"], cfg["start"], cfg["max"], None)
    # KashtanM has 2 weapons (gun + missile) in subsystems
    for w in inner.get("weapons", []):
        wn = w.get("resourceName", "")
        if "KashtanM" in wn:
            p = projs_by_name.get(w.get("projectile", ""))
            if p and p.get("damage", 0) <= 20:
                w["fireRange"] = 360.0
                p["damage"] = 135
            elif p:
                w["fireRange"] = 480.0
                p["damage"] = 2200
                p["startSpeed"] = 110.0
                p["maxSpeed"] = 180.0

    # Rebalance Cannon & Secondary Autocannon accuracy
    cannon_accuracy_rebalance = {
        # Railguns / Long-range precision
        "EMRG":              {"accMax": 1.35, "stab": 0.65, "perFire": 0.15, "perRot": 0.02},
        "Railgun":           {"accMax": 1.35, "stab": 0.65, "perFire": 0.15, "perRot": 0.02},
        # Main Naval Guns
        "A190":              {"accMax": 1.20, "stab": 0.55, "perFire": 0.18, "perRot": 0.025},
        "AK100":             {"accMax": 1.25, "stab": 0.55, "perFire": 0.18, "perRot": 0.025},
        "AK130":             {"accMax": 1.20, "stab": 0.55, "perFire": 0.10, "perRot": 0.025},
        "HPJ38":             {"accMax": 1.20, "stab": 0.55, "perFire": 0.20, "perRot": 0.025},
        "Koalitsiya":        {"accMax": 1.25, "stab": 0.55, "perFire": 0.18, "perRot": 0.025},
        "Mark45":            {"accMax": 1.20, "stab": 0.55, "perFire": 0.14, "perRot": 0.025},
        "Mark45Mod4":        {"accMax": 1.25, "stab": 0.60, "perFire": 0.14, "perRot": 0.025},
        "OTOMelara":         {"accMax": 1.20, "stab": 0.55, "perFire": 0.18, "perRot": 0.025},
        "Type210":           {"accMax": 1.20, "stab": 0.55, "perFire": 0.20, "perRot": 0.025},
        # Fast small-caliber guns
        "AK176MA":           {"accMax": 1.25, "stab": 0.65, "perFire": 0.15, "perRot": 0.02},
        "Bofos57":           {"accMax": 1.25, "stab": 0.65, "perFire": 0.12, "perRot": 0.02},
        "HPJ26":             {"accMax": 1.25, "stab": 0.65, "perFire": 0.15, "perRot": 0.02},
        # Shotgun
        "AK130Buckshot":     {"accMax": 0.30, "stab": 0.20, "perFire": 0.10, "perRot": 0.03},
        # Yamato Batteries
        "Yamato460mm":       {"accMax": 1.20, "stab": 0.45, "perFire": 0.18, "perRot": 0.035},
        "Yamato155mm":       {"accMax": 1.15, "stab": 0.45, "perFire": 0.18, "perRot": 0.035},
        "Yamato52mm":        {"accMax": 1.15, "stab": 0.45, "perFire": 0.22, "perRot": 0.04},
        # Secondary / Autocannons (itemClass=9)
        "DP65":              {"accMax": 1.15, "stab": 0.50, "perFire": 0.18, "perRot": 0.02},
        "MK19":              {"accMax": 1.15, "stab": 0.50, "perFire": 0.18, "perRot": 0.02},
        "MK46":              {"accMax": 1.15, "stab": 0.50, "perFire": 0.18, "perRot": 0.02},
        "Yamato127mm":       {"accMax": 1.15, "stab": 0.50, "perFire": 0.18, "perRot": 0.02},
        "OerlikonKCB":       {"accMax": 0.45, "stab": 0.50, "perFire": 0.15, "perRot": 0.02},
        "OerlikonMillenium": {"accMax": 0.65, "stab": 0.50, "perFire": 0.08, "perRot": 0.02},
        "Yamato13mm":        {"accMax": 0.45, "stab": 0.50, "perFire": 0.15, "perRot": 0.02},
    }
    for wname, cfg in cannon_accuracy_rebalance.items():
        w = weapons_by_name.get(wname)
        if w:
            w["accuracyMax"] = cfg["accMax"]
            w["accuracyStabilizationSpeed"] = cfg["stab"]
            w["accuracyPerFire"] = cfg["perFire"]
            w["accuracyPerRotation"] = cfg["perRot"]

    # Rebalance Ship Maneuverability (turningFactor, turningTorqueFactor, accelerationFactor)
    # Brings all below-average slow ships up to/above their class average
    ship_maneuver_rebalance = {
        # Corvettes / Patrol (C0) - class avg turn=11.20, tq=1.17, acc=4.14
        "GradSviyajinsk":   {"turn": 11.2, "turnTq": 1.18, "acc": 4.1},
        "Sovetsk":          {"turn": 11.3, "turnTq": 1.18, "acc": 4.2},
        "Type056":          {"turn": 11.3, "turnTq": 1.18, "acc": 4.2},
        "FortWorth":        {"turn": 11.5, "turnTq": 1.20, "acc": 4.2},
        "Hurricane":        {"turn": 12.0, "turnTq": 1.25, "acc": 4.5},
        # Frigates (C1) - class avg turn=8.80
        "Type054":          {"turn": 9.0,  "turnTq": 0.80, "acc": 3.0},
        "YaroslavMudryi":   {"turn": 9.0,  "turnTq": 0.80, "acc": 3.0},
        # Destroyers (C2) - class avg turn=7.73
        "AdmiralPanteleev": {"turn": 8.0,  "turnTq": 0.85, "acc": 3.1},
        "ArleighBurke":     {"turn": 8.0,  "turnTq": 0.80, "acc": 2.9},
        "Ashigara":         {"turn": 8.0,  "turnTq": 0.80, "acc": 2.9},
        "Chennai":          {"turn": 8.0,  "turnTq": 0.80, "acc": 2.9},
        "Gravely":          {"turn": 8.0,  "turnTq": 0.80, "acc": 2.9},
        "Type052D":         {"turn": 8.0,  "turnTq": 0.80, "acc": 2.9},
        "AdmiralUshakov":   {"turn": 8.5,  "turnTq": 0.95, "acc": 3.4},
        # Cruisers (C3) - class avg turn=7.40
        "PyotrVelikiy":     {"turn": 7.6,  "turnTq": 0.90, "acc": 3.2},
        "Varyag":           {"turn": 7.8,  "turnTq": 0.90, "acc": 3.2},
        "AdmiralNahimov":   {"turn": 8.0,  "turnTq": 0.95, "acc": 3.3},
        # Battleship (C4)
        "Yamato":           {"turn": 7.0,  "turnTq": 0.85, "acc": 3.0},
        # Aircraft Carriers (C5) - class avg turn=7.12 (peers at 7.5-8.0)
        "Shandong":         {"turn": 7.5,  "turnTq": 0.90, "acc": 3.2},
        "Cavour":           {"turn": 7.5,  "turnTq": 0.90, "acc": 3.2},
        "AdmiralKuznetzov": {"turn": 7.5,  "turnTq": 0.90, "acc": 3.2},
        "Nimitz":           {"turn": 7.5,  "turnTq": 0.90, "acc": 3.2},
        "QueenElizabeth":   {"turn": 7.5,  "turnTq": 0.90, "acc": 3.2},
        "Ulyanovsk":        {"turn": 7.5,  "turnTq": 0.90, "acc": 3.2},
        "GeraldFord":       {"turn": 8.0,  "turnTq": 0.95, "acc": 3.4},
        "Nemesis":          {"turn": 8.0,  "turnTq": 0.95, "acc": 3.4},
        # Submarines (C6) - class avg turn=8.50, tq=0.96, acc=3.45
        "Project941Bis":    {"turn": 8.5,  "turnTq": 0.96, "acc": 3.5},
        "DmitryDonskoy":    {"turn": 8.5,  "turnTq": 0.96, "acc": 3.5},
        "Type636":          {"turn": 8.5,  "turnTq": 0.95, "acc": 3.5},
        "Kursk":            {"turn": 8.5,  "turnTq": 0.95, "acc": 3.5},
        "Type094":          {"turn": 8.5,  "turnTq": 0.95, "acc": 3.4},
        "YuriyDolgorukiy":  {"turn": 8.5,  "turnTq": 0.95, "acc": 3.4},
        "Barrakuda":        {"turn": 9.0,  "turnTq": 1.00, "acc": 3.6},
        "Seawolf":          {"turn": 9.5,  "turnTq": 1.05, "acc": 3.8},
    }
    for ship in inner.get("ships", []):
        cfg = ship_maneuver_rebalance.get(ship.get("resourceName"))
        if cfg:
            ship["turningFactor"] = cfg["turn"]
            ship["turningTorqueFactor"] = cfg["turnTq"]
            ship["accelerationFactor"] = cfg["acc"]

    # Rebalance Grenade Launchers (itemClass=3)
    gl_rebalance = {
        "RBU1000":        {"rng": 1300.0, "dmg": 4500, "exp": 400,   "spd": 240.0},
        "RBU6000":        {"rng": 1500.0, "dmg": 5500, "exp": 500,   "spd": 250.0},
        "RBU12000":       {"rng": 1800.0, "dmg": 6500, "exp": 600,   "spd": 260.0},
        "RUR5ASROC":      {"rng": 1800.0, "dmg": 4800, "exp": 450,   "spd": 250.0},
        "RUR5BSROC":      {"rng": 2000.0, "dmg": 5400, "exp": 500,   "spd": 260.0},
        "PLAB100":        {"rng": 300.0,  "dmg": 5000, "exp": 35000, "spd": None},
        "HelicopterLAU3": {"rng": 600.0,  "dmg": 6000, "exp": 300,   "spd": 240.0},
    }
    for wname, cfg in gl_rebalance.items():
        w = weapons_by_name.get(wname)
        if w:
            w["fireRange"] = cfg["rng"]
            pn = w.get("projectile", "")
            p = cmiss_by_name.get(pn) or projs_by_name.get(pn)
            if p:
                p["damage"] = cfg["dmg"]
                p["explosionDamage"] = cfg["exp"]
                if cfg["spd"] is not None:
                    p["maxSpeed"] = cfg["spd"]

    # Set maps to 12 players (6 per team) - balanced for mobile FPS while larger than 5v5
    for mp in inner.get("maps", []):
        mp["maxPlayers"] = 12

    # Generate valid StaticOffer objects matching C# POCO fields
    offers = []

    # Add offers for ships
    for ship in inner.get("ships", []):
        offers.append({
            "value": 1,
            "addValue": 0,
            "reloadTime": 0,
            "type": 0,
            "sellType": 1,       # 1 = Shop
            "discount": 0,
            "name": f"Offer_{ship['resourceName']}",
            "purchaseId": ship["resourceName"],
            "allowed": True,
            "saleType": 0        # 0 = Standart
        })

    # Add offers for subsystems / weapons
    for weapon in inner.get("subsystems", []):
        offers.append({
            "value": 1,
            "addValue": 0,
            "reloadTime": 0,
            "type": 0,
            "sellType": 1,       # 1 = Shop
            "discount": 0,
            "name": f"Offer_{weapon['resourceName']}",
            "purchaseId": weapon["resourceName"],
            "allowed": True,
            "saleType": 0        # 0 = Standart
        })

    # Add Consumables offers (OfferType=2, OfferSellType=1 Shop)
    for cons_id in ("RepairKit", "MissileDecoy"):
        offers.append({
            "value": 10,
            "addValue": 0,
            "reloadTime": 0,
            "type": 2,
            "sellType": 1,
            "discount": 0,
            "name": f"Offer_{cons_id}",
            "purchaseId": cons_id,
            "allowed": True,
            "saleType": 0
        })

    inner["offers"] = offers

    # Generate valid StaticStarterOffer objects to prevent StarterOffersManager NullReferenceException
    inner["starterOffers"] = [
        {
            "offerName": "Starter_Pack_1",
            "discount": 0,
            "lifetimeInHours": 999999,
            "requiredPlayerLevel": 1,
            "items": [
                {
                    "itemType": 0,
                    "itemSubType": "AdmiralGrigorovich",
                    "count": 1,
                    "showCounter": True,
                    "skipOfferIfUserHasThisItem": False
                }
            ]
        }
    ]

    title_raw[ver_key] = json.dumps(inner)

    with open(title_path, "w", encoding="utf-8") as f:
        json.dump(title_raw, f, indent=2)
    print(f"-> Updated {len(offers)} offers and starterOffers in title-data.json.")

    # 2. Patch catalog.json
    print("Patching catalog.json...")
    with open(catalog_path, "r", encoding="utf-8") as f:
        catalog = json.load(f)

    existing_cat_ids = {item.get("ItemId") for item in catalog}
    for cons_id, cons_name in (("RepairKit", "Repair Kit"), ("MissileDecoy", "Missile Decoy")):
        if cons_id not in existing_cat_ids:
            catalog.append({
                "ItemId": cons_id,
                "ItemClass": "Consumable",
                "CatalogVersion": "Development",
                "DisplayName": cons_name,
                "Consumable": {"UsageCount": 1},
                "VirtualCurrencyPrices": {"SF": 25000, "HD": 25},
                "IsStackable": True
            })

    for item in catalog:
        # Give price in SF (Dollar / Soft) and HD (Gold / Hard)
        if item.get("ItemClass") == "Ship":
            item["VirtualCurrencyPrices"] = {"SF": 1500000, "HD": 1000}
        elif item.get("ItemClass") == "Consumable":
            item["VirtualCurrencyPrices"] = {"SF": 25000, "HD": 25}
        else:
            item["VirtualCurrencyPrices"] = {"SF": 500000, "HD": 250}

    with open(catalog_path, "w", encoding="utf-8") as f:
        json.dump(catalog, f, indent=2)
    print(f"-> Updated VirtualCurrencyPrices for {len(catalog)} catalog items.")

    default_currencies = {"SF": 999999999, "HD": 999999999, "RS": 999999999, "DT": 999999999, "PL": 999999999, "UP": 999999999}

    # 3. Patch players.json (optional if not present yet)
    if os.path.exists(players_path):
        print("Patching players.json...")
        with open(players_path, "r", encoding="utf-8") as f:
            players = json.load(f)

        for pid, player in players.items():
            player["currency"] = dict(default_currencies)

        with open(players_path, "w", encoding="utf-8") as f:
            json.dump(players, f, indent=2)
        print(f"-> Updated initial currency in players.json for {len(players)} player profiles.")
    else:
        print("Skipping players.json (not present; will be created at runtime from player-seed.json).")

    # 4. Patch player-seed.json
    print("Patching player-seed.json...")
    with open(seed_path, "r", encoding="utf-8") as f:
        seed = json.load(f)

    seed["currency"] = dict(default_currencies)
    if "data" in seed and "HeroStatus" in seed["data"]:
        seed["data"]["HeroStatus"]["Value"] = "2"
    seed_inv = seed.setdefault("inventory", [])
    seed_ids = {it.get("ItemId") for it in seed_inv}
    for cons_id in ("RepairKit", "MissileDecoy"):
        if cons_id not in seed_ids:
            seed_inv.append({
                "ItemId": cons_id,
                "ItemInstanceId": f"local-cons-{cons_id.lower()}",
                "ItemClass": "Consumable",
                "CatalogVersion": "Development",
                "RemainingUses": 999,
                "CustomData": {"Level": "0"}
            })

    with open(seed_path, "w", encoding="utf-8") as f:
        json.dump(seed, f, indent=2)
    print("-> Updated player-seed.json initial template currency.")

    print("\nSUCCESS: All offline game server data files patched successfully!")

if __name__ == "__main__":
    patch_offline_game()
