from datetime import datetime, timezone

from .models import Campus, Squad

CAMPUS = Campus(id="northstar", name="Northstar University", gates=[
    {"id": "gate-b", "name": "Gate B · Library Road", "lat": 12.9341, "lng": 77.6102},
    {"id": "gate-a", "name": "Gate A · Main Road", "lat": 12.9360, "lng": 77.6120},
])

_members = [
    ("m1", "Aarav", "aarav@upi", "veg", "Paneer bowl, medium spicy, under ₹220", "north Indian", ["paneer"]),
    ("m2", "Diya", "diya@upi", "veg", "Something crispy and South Indian, max ₹180", "south Indian", ["crispy"]),
    ("m3", "Kabir", "kabir@upi", "nonveg", "Chicken biryani, not too spicy, up to ₹250", "biryani", ["chicken"]),
    ("m4", "Meera", "meera@upi", "egg", "Egg roll or a filling wrap, max ₹200", "street food", ["egg"]),
]
SQUAD = Squad(id="squad-42", name="Maple Floor 4", campusId=CAMPUS.id, gateId="gate-b", captainId="m1", budgetPerHead=250, windowMinutes=15, members=[
    {"id": mid, "name": name, "upiHandle": upi, "diet": diet, "intentText": text,
     "parsedIntent": {"cuisines": [cuisine], "diet": diet, "maxPrice": price, "spice": "medium", "avoid": [], "mustHave": tags, "mood": "hungry"}, "status": "intent_submitted"}
    for (mid, name, upi, diet, text, cuisine, tags), price in zip(_members, [220, 180, 250, 200])
])

RESTAURANTS = [
    {"id": "r1", "name": "Curry Leaf Kitchen", "cuisines": ["north Indian", "south Indian"], "rating": 4.5, "etaMinutes": 24, "priceForTwo": 360, "distanceKm": 1.2, "menu": [
        {"id": "i1", "name": "Paneer Tikka Rice Bowl", "description": "Smoky paneer, jeera rice, mint yogurt", "price": 199, "diet": "veg", "tags": ["paneer", "bowl", "north Indian"]},
        {"id": "i2", "name": "Crispy Gobi 65", "description": "Crisp cauliflower with curry leaves", "price": 159, "diet": "veg", "tags": ["crispy", "south Indian"]},
        {"id": "i3", "name": "Chicken Dum Biryani", "description": "Aromatic basmati and tender chicken", "price": 229, "diet": "nonveg", "tags": ["chicken", "biryani"]},
        {"id": "i4", "name": "Egg Kathi Roll", "description": "Double egg, onions, green chutney", "price": 149, "diet": "egg", "tags": ["egg", "wrap", "street food"]},
    ]},
    {"id": "r2", "name": "Dosa & Co.", "cuisines": ["south Indian", "street food"], "rating": 4.3, "etaMinutes": 19, "priceForTwo": 280, "distanceKm": 0.8, "menu": [
        {"id": "i5", "name": "Paneer Masala Dosa", "description": "Golden dosa with paneer filling", "price": 189, "diet": "veg", "tags": ["paneer", "south Indian"]},
        {"id": "i6", "name": "Mysore Masala Dosa", "description": "Crisp dosa, potato masala", "price": 139, "diet": "veg", "tags": ["crispy", "south Indian"]},
        {"id": "i7", "name": "Chicken Frankie", "description": "Spiced chicken in a flaky wrap", "price": 179, "diet": "nonveg", "tags": ["chicken", "wrap"]},
        {"id": "i8", "name": "Egg Bhurji Roll", "description": "Egg bhurji wrapped with salad", "price": 129, "diet": "egg", "tags": ["egg", "wrap"]},
    ]},
]

MCP_CALLS = [{"id": "call-seed-1", "server": "food", "tool": "mock.search_restaurants", "latencyMs": 84, "ok": True, "timestamp": datetime.now(timezone.utc).isoformat()}]
