"""Model lists for the builder: vehicles, peds and weapons."""

from vehicles import VEHICLES
from peds_data import PED_NAMES

# Ped / skin IDs 0-312 (unused IDs 74, 149, 208 have empty names)
PEDS = [(i, name) for i, name in enumerate(PED_NAMES) if name]

# Weapon model IDs (GTA SA object IDs 321-372)
WEAPON_NAMES = [
    (321, "Purple Dildo"),
    (322, "Dildo"),
    (323, "Vibrator"),
    (324, "Silver Vibrator"),
    (325, "Flowers"),
    (326, "Cane"),
    (331, "Brass Knuckles"),
    (333, "Golf Club"),
    (334, "Nightstick"),
    (335, "Knife"),
    (336, "Baseball Bat"),
    (337, "Shovel"),
    (338, "Pool Cue"),
    (339, "Katana"),
    (341, "Chainsaw"),
    (342, "Grenade"),
    (343, "Teargas"),
    (344, "Molotov Cocktail"),
    (345, "Rocket (missile)"),
    (346, "Colt-45"),
    (347, "Silenced Pistol"),
    (348, "Desert Eagle"),
    (349, "Shotgun"),
    (350, "Sawn-off Shotgun"),
    (351, "Combat Shotgun"),
    (352, "Micro SMG (Uzi)"),
    (353, "MP5"),
    (355, "AK-47"),
    (356, "M4"),
    (357, "Rifle"),
    (358, "Sniper Rifle"),
    (359, "Rocket Launcher"),
    (360, "Heat-Seeking Rocket Launcher"),
    (361, "Flamethrower"),
    (362, "Minigun"),
    (363, "Satchel Charge"),
    (364, "Detonator"),
    (365, "Spray Can"),
    (366, "Fire Extinguisher"),
    (367, "Camera"),
    (368, "Night Vision Goggles"),
    (369, "Infrared Goggles"),
    (370, "Jetpack"),
    (371, "Parachute"),
    (372, "Tec-9"),
]
WEAPONS = list(WEAPON_NAMES)

CATEGORY_VEHICLES = "Vehicles (400-611)"
CATEGORY_PEDS = "Peds / Skins (0-312)"
CATEGORY_WEAPONS = "Weapons (321-372)"
CATEGORY_CUSTOM = "Custom ID (any model)"

CATEGORIES = [CATEGORY_VEHICLES, CATEGORY_PEDS, CATEGORY_WEAPONS, CATEGORY_CUSTOM]

CATEGORY_LISTS = {
    CATEGORY_VEHICLES: VEHICLES,
    CATEGORY_PEDS: PEDS,
    CATEGORY_WEAPONS: WEAPONS,
}

CUSTOM_ID_MIN = 0
CUSTOM_ID_MAX = 29999
