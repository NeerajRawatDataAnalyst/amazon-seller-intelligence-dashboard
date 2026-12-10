"""Fictional seller catalogs used to generate synthetic data.

Both sellers, every brand, ASIN and competitor below are invented for this
portfolio project. Each product carries a "scenario" so the generated data
contains realistic problems and opportunities for the AI analyst to find.
"""

CLIENTS = {
    "client_a": {
        "client_name": "Northpeak Home & Kitchen",
        "brand": "Northpeak",
        "bi_tool": "Tableau",
        "marketplace": "ATVPDKIKX0DER",  # Amazon.com marketplace id
        "seed": 11,
    },
    "client_b": {
        "client_name": "Lumora Pet Supplies",
        "brand": "Lumora",
        "bi_tool": "Power BI",
        "marketplace": "ATVPDKIKX0DER",
        "seed": 22,
    },
}

# Field guide
#   price, unit_cost (landed COGS), fba_fee (per unit), referral (fee %)
#   sessions: baseline daily detail-page sessions, cvr: baseline unit session %
#   growth: multiplicative demand change across the year (1.3 = +30 %)
#   scenario: which story the data should tell
#   keywords: (keyword, monthly search volume, relevance 0-1)
#   in_listing: keywords present in title/bullets/backend (others are "missing")
#   cube_ft: cubic feet per unit (storage fees)

PRODUCTS = {
    "client_a": [
        dict(sku="NP-CB-3PC", title="Northpeak Bamboo Cutting Board Set of 3 with Juice Groove, Organic Kitchen Chopping Boards for Meat, Vegetables and Cheese",
             category="Kitchen Utensils", price=34.99, unit_cost=9.80, fba_fee=6.10, referral=0.15, sessions=520, cvr=0.135, growth=1.25,
             scenario="star", return_rate=0.025, cube_ft=0.35, images=8, aplus=True, video=True, rating=4.7, reviews=3120,
             keywords=[("bamboo cutting board", 74000, 1.0), ("cutting board set", 61000, 1.0), ("wood cutting board", 52000, .9), ("cutting boards for kitchen", 88000, .95), ("charcuterie board", 135000, .5), ("chopping board", 23000, .9)],
             in_listing=["bamboo cutting board", "cutting board set", "wood cutting board", "cutting boards for kitchen", "chopping board"]),
        dict(sku="NP-BM-2PK", title="Northpeak Silicone Baking Mat 2 Pack Non-Stick Reusable Half Sheet Liners",
             category="Bakeware", price=12.99, unit_cost=4.35, fba_fee=4.10, referral=0.15, sessions=610, cvr=0.11, growth=1.0,
             scenario="loss_maker", return_rate=0.03, cube_ft=0.08, images=6, aplus=True, video=False, rating=4.5, reviews=1840,
             keywords=[("silicone baking mat", 90500, 1.0), ("baking mat", 40500, 1.0), ("macaron mat", 12100, .6), ("non stick baking sheet liner", 9900, .9), ("cookie sheet", 110000, .3)],
             in_listing=["silicone baking mat", "baking mat", "non stick baking sheet liner"]),
        dict(sku="NP-GP-SS", title="Northpeak Stainless Steel Garlic Press Rocker and Peeler Set, Dishwasher Safe Garlic Mincer",
             category="Kitchen Utensils", price=19.99, unit_cost=4.10, fba_fee=4.75, referral=0.15, sessions=430, cvr=0.14, growth=1.0,
             scenario="declining_competitor", return_rate=0.02, cube_ft=0.05, images=7, aplus=True, video=False, rating=4.6, reviews=2210,
             keywords=[("garlic press", 135000, 1.0), ("garlic mincer", 33100, 1.0), ("garlic crusher", 18100, .9), ("garlic rocker", 6600, .9), ("garlic peeler", 14800, .7)],
             in_listing=["garlic press", "garlic mincer", "garlic rocker", "garlic peeler"]),
        dict(sku="NP-FS-10", title="Northpeak Glass Food Storage Containers with Lids 10 Pack, Airtight Meal Prep Containers, Oven and Microwave Safe",
             category="Food Storage", price=39.99, unit_cost=12.40, fba_fee=8.25, referral=0.15, sessions=480, cvr=0.12, growth=1.35,
             scenario="stockout_risk", return_rate=0.035, cube_ft=0.55, images=9, aplus=True, video=True, rating=4.6, reviews=4050,
             keywords=[("glass food storage containers", 110000, 1.0), ("meal prep containers", 165000, .85), ("glass containers with lids", 60500, 1.0), ("food storage containers", 201000, .9), ("pyrex containers", 74000, .4)],
             in_listing=["glass food storage containers", "meal prep containers", "glass containers with lids", "food storage containers"]),
        dict(sku="NP-WB-32", title="Northpeak Insulated Water Bottle 32 oz with Straw Lid, Stainless Steel Vacuum Flask, Leak Proof",
             category="Drinkware", price=24.99, unit_cost=6.90, fba_fee=5.40, referral=0.15, sessions=560, cvr=0.10, growth=1.05,
             scenario="high_returns", return_rate=0.13, cube_ft=0.18, images=7, aplus=True, video=False, rating=4.1, reviews=1675,
             keywords=[("insulated water bottle", 165000, 1.0), ("water bottle with straw", 110000, .9), ("32 oz water bottle", 90500, 1.0), ("stainless steel water bottle", 74000, 1.0), ("hydro flask", 450000, .3)],
             in_listing=["insulated water bottle", "water bottle with straw", "32 oz water bottle", "stainless steel water bottle"]),
        dict(sku="NP-PK-1L", title="Northpeak Gooseneck Pour Over Kettle 1L with Thermometer, Stainless Steel Coffee and Tea Kettle",
             category="Coffee & Tea", price=44.99, unit_cost=13.20, fba_fee=7.10, referral=0.15, sessions=260, cvr=0.095, growth=1.8,
             scenario="growth", launch="2025-06-02", return_rate=0.03, cube_ft=0.42, images=8, aplus=True, video=True, rating=4.7, reviews=860,
             keywords=[("gooseneck kettle", 40500, 1.0), ("pour over kettle", 22200, 1.0), ("coffee kettle", 27100, .9), ("tea kettle stovetop", 49500, .6), ("pour over coffee maker", 33100, .5)],
             in_listing=["gooseneck kettle", "pour over kettle", "coffee kettle"]),
        dict(sku="NP-HK-01", title="Northpeak Herb Keeper Fresh Herb Saver Container for Refrigerator",
             category="Food Storage", price=21.99, unit_cost=5.60, fba_fee=5.05, referral=0.15, sessions=140, cvr=0.07, growth=0.85,
             scenario="overstock", return_rate=0.03, cube_ft=0.30, images=5, aplus=False, video=False, rating=4.3, reviews=410,
             keywords=[("herb keeper", 12100, 1.0), ("herb saver", 9900, 1.0), ("produce saver", 18100, .7), ("cilantro keeper", 4400, .9), ("asparagus keeper", 2900, .8)],
             in_listing=["herb keeper", "herb saver"]),
        dict(sku="NP-KS-01", title="Northpeak Knife Sharpener",
             category="Kitchen Utensils", price=17.99, unit_cost=3.90, fba_fee=4.40, referral=0.15, sessions=390, cvr=0.055, growth=1.0,
             scenario="weak_listing", return_rate=0.04, cube_ft=0.06, images=3, aplus=False, video=False, rating=4.2, reviews=290,
             keywords=[("knife sharpener", 165000, 1.0), ("kitchen knife sharpener", 40500, 1.0), ("3 stage knife sharpener", 14800, 1.0), ("knife sharpening tool", 18100, .9), ("whetstone", 90500, .4)],
             in_listing=["knife sharpener"]),
        dict(sku="NP-SR-24", title="Northpeak 24 Jar Spice Rack Organizer for Cabinet, Pull Out Spice Drawer with Labels",
             category="Storage & Organization", price=29.99, unit_cost=8.75, fba_fee=6.40, referral=0.15, sessions=300, cvr=0.10, growth=1.1,
             scenario="steady", return_rate=0.035, cube_ft=0.45, images=7, aplus=True, video=False, rating=4.5, reviews=980,
             keywords=[("spice rack", 135000, 1.0), ("spice rack organizer for cabinet", 33100, 1.0), ("spice organizer", 49500, 1.0), ("spice drawer organizer", 22200, .9), ("spice jars", 60500, .5)],
             in_listing=["spice rack", "spice rack organizer for cabinet", "spice organizer"]),
        dict(sku="NP-US-12", title="Northpeak Silicone Cooking Utensils Set 12 Piece with Holder, Heat Resistant Kitchen Utensil Set",
             category="Kitchen Utensils", price=27.99, unit_cost=7.20, fba_fee=6.05, referral=0.15, sessions=330, cvr=0.105, growth=1.0,
             scenario="seasonal", return_rate=0.025, cube_ft=0.40, images=8, aplus=True, video=False, rating=4.6, reviews=1530,
             keywords=[("silicone cooking utensils set", 60500, 1.0), ("kitchen utensil set", 110000, 1.0), ("cooking utensils", 90500, .95), ("spatula set", 27100, .8), ("kitchen gadgets", 74000, .4)],
             in_listing=["silicone cooking utensils set", "kitchen utensil set", "cooking utensils", "spatula set"]),
    ],
    "client_b": [
        dict(sku="LM-DB-L", title="Lumora Orthopedic Dog Bed Large, Memory Foam Bolster Bed with Removable Washable Cover and Waterproof Liner",
             category="Dog Beds", price=69.99, unit_cost=21.50, fba_fee=11.90, referral=0.15, sessions=410, cvr=0.10, growth=1.3,
             scenario="star", return_rate=0.04, cube_ft=2.40, images=9, aplus=True, video=True, rating=4.7, reviews=5210,
             keywords=[("orthopedic dog bed", 90500, 1.0), ("dog bed large", 165000, 1.0), ("memory foam dog bed", 49500, 1.0), ("washable dog bed", 22200, .9), ("dog crate bed", 60500, .5)],
             in_listing=["orthopedic dog bed", "dog bed large", "memory foam dog bed", "washable dog bed"]),
        dict(sku="LM-CF-2L", title="Lumora Cat Water Fountain 2L Ultra Quiet Pet Fountain with LED Light and 3 Filters",
             category="Cat Supplies", price=29.99, unit_cost=8.10, fba_fee=6.20, referral=0.15, sessions=520, cvr=0.095, growth=1.05,
             scenario="ppc_waste", return_rate=0.05, cube_ft=0.35, images=8, aplus=True, video=False, rating=4.4, reviews=2380,
             keywords=[("cat water fountain", 201000, 1.0), ("pet water fountain", 74000, 1.0), ("cat fountain", 60500, 1.0), ("water fountain for cats", 27100, 1.0), ("cat water bowl", 49500, .6)],
             in_listing=["cat water fountain", "pet water fountain", "cat fountain", "water fountain for cats"]),
        dict(sku="LM-PB-360", title="Lumora Dog Poop Bags 360 Count, Leak Proof Extra Thick Waste Bags with Dispenser",
             category="Dog Supplies", price=13.99, unit_cost=4.80, fba_fee=4.55, referral=0.15, sessions=900, cvr=0.16, growth=1.0,
             scenario="loss_maker", return_rate=0.01, cube_ft=0.12, images=7, aplus=True, video=False, rating=4.8, reviews=9120,
             keywords=[("dog poop bags", 246000, 1.0), ("poop bags", 110000, 1.0), ("dog waste bags", 49500, 1.0), ("biodegradable poop bags", 40500, .6), ("poop bag dispenser", 27100, .8)],
             in_listing=["dog poop bags", "poop bags", "dog waste bags", "poop bag dispenser"]),
        dict(sku="LM-NH-M", title="Lumora No Pull Dog Harness Medium, Adjustable Reflective Vest Harness with Front Clip",
             category="Dog Supplies", price=26.99, unit_cost=6.40, fba_fee=5.10, referral=0.15, sessions=640, cvr=0.11, growth=1.1,
             scenario="high_returns", return_rate=0.16, cube_ft=0.10, images=8, aplus=True, video=False, rating=4.2, reviews=3305,
             keywords=[("no pull dog harness", 165000, 1.0), ("dog harness", 368000, 1.0), ("dog harness medium", 40500, 1.0), ("reflective dog harness", 14800, .9), ("dog vest harness", 18100, .9)],
             in_listing=["no pull dog harness", "dog harness", "dog harness medium", "reflective dog harness", "dog vest harness"]),
        dict(sku="LM-SP-32", title="Lumora Cat Scratching Post 32 Inch Tall Sisal Rope Scratcher",
             category="Cat Supplies", price=32.99, unit_cost=9.60, fba_fee=7.80, referral=0.15, sessions=360, cvr=0.10, growth=1.0,
             scenario="declining_rank", return_rate=0.03, cube_ft=1.10, images=6, aplus=False, video=False, rating=4.4, reviews=1190,
             keywords=[("cat scratching post", 135000, 1.0), ("tall cat scratching post", 22200, 1.0), ("sisal scratching post", 9900, 1.0), ("cat scratcher", 110000, .9), ("cat tree", 301000, .4)],
             in_listing=["cat scratching post", "tall cat scratching post", "sisal scratching post"]),
        dict(sku="LM-PZ-L2", title="Lumora Interactive Dog Puzzle Toy Level 2, Treat Dispensing Enrichment Game for Smart Dogs",
             category="Dog Toys", price=22.99, unit_cost=5.90, fba_fee=5.20, referral=0.15, sessions=280, cvr=0.115, growth=1.9,
             scenario="growth", launch="2025-12-01", return_rate=0.025, cube_ft=0.25, images=8, aplus=True, video=True, rating=4.6, reviews=740,
             keywords=[("dog puzzle toy", 74000, 1.0), ("interactive dog toys", 135000, 1.0), ("dog enrichment toys", 49500, 1.0), ("treat dispensing dog toy", 33100, .9), ("dog toys for boredom", 60500, .8)],
             in_listing=["dog puzzle toy", "interactive dog toys", "dog enrichment toys", "treat dispensing dog toy"]),
        dict(sku="LM-HR-01", title="Lumora Pet Hair Remover Roller, Reusable Dog and Cat Hair Remover for Couch and Carpet",
             category="Grooming", price=24.99, unit_cost=5.30, fba_fee=5.00, referral=0.15, sessions=700, cvr=0.135, growth=1.4,
             scenario="stockout_risk", return_rate=0.03, cube_ft=0.12, images=8, aplus=True, video=True, rating=4.5, reviews=6800,
             keywords=[("pet hair remover", 165000, 1.0), ("dog hair remover", 74000, 1.0), ("lint roller for pet hair", 90500, .9), ("cat hair remover", 40500, 1.0), ("pet hair remover for couch", 33100, 1.0)],
             in_listing=["pet hair remover", "dog hair remover", "cat hair remover", "pet hair remover for couch"]),
        dict(sku="LM-SF-01", title="Lumora Slow Feeder Bowl",
             category="Dog Supplies", price=15.99, unit_cost=3.40, fba_fee=4.35, referral=0.15, sessions=420, cvr=0.06, growth=1.0,
             scenario="weak_listing", return_rate=0.035, cube_ft=0.14, images=3, aplus=False, video=False, rating=4.3, reviews=380,
             keywords=[("slow feeder dog bowl", 110000, 1.0), ("slow feeder", 49500, 1.0), ("dog bowl", 201000, .8), ("puzzle feeder for dogs", 18100, .9), ("anti gulp dog bowl", 9900, 1.0)],
             in_listing=["slow feeder"]),
        dict(sku="LM-GB-01", title="Lumora Self Cleaning Slicker Brush for Dogs and Cats, Deshedding Grooming Tool",
             category="Grooming", price=16.99, unit_cost=3.70, fba_fee=4.30, referral=0.15, sessions=160, cvr=0.08, growth=0.8,
             scenario="overstock", return_rate=0.03, cube_ft=0.08, images=6, aplus=False, video=False, rating=4.4, reviews=520,
             keywords=[("dog brush", 201000, 1.0), ("slicker brush", 40500, 1.0), ("deshedding brush", 60500, 1.0), ("cat brush", 90500, .9), ("self cleaning slicker brush", 22200, 1.0)],
             in_listing=["slicker brush", "self cleaning slicker brush"]),
        dict(sku="LM-NG-01", title="Lumora Pet Nail Grinder, Quiet Rechargeable Dog Nail Trimmer with 2 Speed and LED Light",
             category="Grooming", price=34.99, unit_cost=9.20, fba_fee=5.30, referral=0.15, sessions=380, cvr=0.11, growth=1.0,
             scenario="declining_competitor", return_rate=0.045, cube_ft=0.15, images=8, aplus=True, video=False, rating=4.4, reviews=2140,
             keywords=[("dog nail grinder", 110000, 1.0), ("dog nail trimmer", 201000, .9), ("pet nail grinder", 33100, 1.0), ("quiet dog nail grinder", 14800, 1.0), ("cat nail clipper", 60500, .4)],
             in_listing=["dog nail grinder", "dog nail trimmer", "pet nail grinder", "quiet dog nail grinder"]),
    ],
}

COMPETITOR_BRANDS = {
    "client_a": ["Kitchora", "Bellmont Home", "Zestique", "Urban Hearth", "Cookwell"],
    "client_b": ["Pawsome Co", "Barkhaven", "Whiskerly", "Tailwise", "FurNest"],
}

# Search terms shoppers type that do not match the product (drive wasted spend)
IRRELEVANT_TERMS = {
    "client_a": ["plastic cutting board", "electric knife sharpener", "baking sheet pan", "garlic powder", "plastic food containers", "kids water bottle", "electric kettle", "herb garden kit", "spice set", "wooden spoons"],
    "client_b": ["dog water bowl", "fountain pump replacement", "automatic cat feeder", "cat litter", "dog bed for small dogs", "cat toys", "dog leash", "dog food", "cat tree for large cats", "dog nail clippers for large dogs"],
}
