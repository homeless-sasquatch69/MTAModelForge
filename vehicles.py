# GTA San Andreas vehicle model IDs and names (MTA vehicle list, IDs 400-611).
# Source: https://wiki.multitheftauto.com/wiki/Vehicle_IDs

VEHICLE_NAMES = [
    # 400
    "Landstalker", "Bravura", "Buffalo", "Linerunner", "Perennial", "Sentinel",
    "Dumper", "Fire Truck", "Trashmaster", "Stretch", "Manana", "Infernus",
    "Voodoo", "Pony", "Mule", "Cheetah", "Ambulance", "Leviathan", "Moonbeam",
    "Esperanto", "Taxi", "Washington", "Bobcat", "Mr. Whoopee", "BF Injection",
    "Hunter", "Premier", "Enforcer", "Securicar", "Banshee", "Predator", "Bus",
    "Rhino", "Barracks", "Hotknife", "Trailer 1", "Previon", "Coach", "Cabbie",
    "Stallion", "Rumpo", "RC Bandit", "Romero", "Packer", "Monster", "Admiral",
    "Squalo", "Seasparrow", "Pizzaboy", "Tram", "Trailer 2", "Turismo", "Speeder",
    "Reefer", "Tropic", "Flatbed", "Yankee", "Caddy", "Solair", "Berkley's RC Van",
    "Skimmer", "PCJ-600", "Faggio", "Freeway", "RC Baron", "RC Raider", "Glendale",
    "Oceanic", "Sanchez", "Sparrow", "Patriot", "Quadbike", "Coastguard", "Dinghy",
    "Hermes", "Sabre", "Rustler", "ZR-350", "Walton", "Regina", "Comet", "BMX",
    "Burrito", "Camper", "Marquis", "Baggage", "Dozer", "Maverick", "News Chopper",
    "Rancher", "FBI Rancher", "Virgo", "Greenwood", "Jetmax", "Hotring Racer",
    "Sandking", "Blista Compact", "Police Maverick", "Boxville", "Benson", "Mesa",
    "RC Goblin", "Hotring Racer 2", "Hotring Racer 3", "Bloodring Banger",
    "Rancher Lure", "Super GT", "Elegant", "Journey", "Bike", "Mountain Bike",
    "Beagle", "Cropduster", "Stuntplane", "Tanker", "Roadtrain", "Nebula",
    "Majestic", "Buccaneer", "Shamal", "Hydra", "FCR-900", "NRG-500", "HPV1000",
    "Cement Truck", "Towtruck", "Fortune", "Cadrona", "FBI Truck", "Willard",
    "Forklift", "Tractor", "Combine Harvester", "Feltzer", "Remington", "Slamvan",
    "Blade", "Freight", "Brown Streak", "Vortex", "Vincent", "Bullet", "Clover",
    "Sadler", "Fire Truck Ladder", "Hustler", "Intruder", "Primo", "Cargobob",
    "Tampa", "Sunrise", "Merit", "Utility Van", "Nevada", "Yosemite", "Windsor",
    "Monster 2", "Monster 3", "Uranus", "Jester", "Sultan", "Stratum", "Elegy",
    "Raindance", "RC Tiger", "Flash", "Tahoma", "Savanna", "Bandito",
    "Freight Train Flatbed", "Streak Train Trailer", "Kart", "Mower", "Dune",
    "Sweeper", "Broadway", "Tornado", "AT-400", "DFT-30", "Huntley", "Stafford",
    "BF-400", "Newsvan", "Tug", "Trailer (Tanker Commando)", "Emperor", "Wayfarer",
    "Euros", "Hotdog", "Club", "Box Freight", "Trailer 3", "Andromada", "Dodo",
    "RC Cam", "Launch", "Police LS", "Police SF", "Police LV", "Police Ranger",
    "Picador", "S.W.A.T.", "Alpha", "Phoenix", "Glendale Damaged",
    "Sadler Damaged", "Baggage Trailer (covered)", "Baggage Trailer (Uncovered)",
    "Trailer (Stairs)", "Boxville Mission", "Farm Trailer", "Street Clean Trailer",
]

FIRST_ID = 400

# List of (model_id, vehicle_name)
VEHICLES = [(FIRST_ID + i, name) for i, name in enumerate(VEHICLE_NAMES)]
