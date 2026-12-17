import os
import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

from core.models import Hotel, MenuItem

hotel = Hotel.objects.first()
if not hotel:
    print("No hotel found — create one in admin first.")
else:
    items = [
        ("Food", "food", "Jollof Rice", "Smoky party-style rice with chicken", 5500),
        ("Food", "food", "Fried Rice", "Stir-fried rice with mixed vegetables", 5000),
        ("Food", "food", "Pepper Soup", "Spicy goat meat pepper soup", 4500),
        ("Food", "food", "Egusi Soup & Pounded Yam", "Melon seed soup with assorted meat", 6500),
        ("Food", "food", "Suya Platter", "Spicy grilled beef skewers with onions", 6000),
        ("Food", "food", "Grilled Chicken & Chips", "Half chicken with fries", 7000),
        ("Food", "food", "Club Sandwich", "Triple-decker with chicken, bacon, egg", 4500),
        ("Food", "food", "Beef Burger & Chips", "Beef patty, lettuce, tomato, fries", 5000),
        ("Food", "food", "Omelette & Toast", "3-egg omelette with bread and butter", 2500),
        ("Food", "food", "Fruit Platter", "Seasonal fresh fruits", 3000),

        ("Beer", "drinks", "Star Lager", "Chilled 60cl bottle", 1500),
        ("Beer", "drinks", "Goldberg", "Smooth lager, 60cl", 1500),
        ("Beer", "drinks", "Gulder", "Full-bodied lager, 60cl", 1600),
        ("Beer", "drinks", "Heineken", "Premium lager, 60cl", 2000),
        ("Beer", "drinks", "Guinness Stout", "Rich dark stout, 60cl", 1800),
        ("Beer", "drinks", "Trophy Lager", "Light lager, 60cl", 1500),
        ("Beer", "drinks", "Budweiser", "American lager, 33cl", 2200),

        ("Wine", "drinks", "Bachus Red Wine", "Full bottle, merlot blend", 8000),
        ("Wine", "drinks", "Carlo Rossi Red", "Full bottle", 12000),
        ("Wine", "drinks", "Four Cousins Sweet Red", "Full bottle", 9500),
        ("Wine", "drinks", "Carlo Rossi White", "Full bottle", 12000),
        ("Wine", "drinks", "Andre Brut Sparkling", "Full bottle, sparkling", 18000),

        ("Soft Drink", "drinks", "Coca-Cola 50cl", "Chilled PET bottle", 700),
        ("Soft Drink", "drinks", "Pepsi 50cl", "Chilled PET bottle", 700),
        ("Soft Drink", "drinks", "Fanta Orange 50cl", "Chilled PET bottle", 700),
        ("Soft Drink", "drinks", "Sprite 50cl", "Chilled PET bottle", 700),
        ("Soft Drink", "drinks", "Malta Guinness", "Non-alcoholic malt, can", 1000),
        ("Soft Drink", "drinks", "Bottled Water", "Eva 75cl", 500),
        ("Soft Drink", "drinks", "Chivita Juice", "100% orange, 1L", 1800),

        ("Spirits", "drinks", "Hennessy VS", "70cl bottle", 35000),
        ("Spirits", "drinks", "Jack Daniel's", "70cl bottle", 28000),
        ("Spirits", "drinks", "Johnnie Walker Black", "75cl bottle", 32000),
        ("Spirits", "drinks", "Gordon's Gin", "75cl bottle", 15000),
        ("Spirits", "drinks", "Smirnoff Vodka", "75cl bottle", 12000),
        ("Spirits", "drinks", "Baileys Irish Cream", "70cl bottle", 18000),
    ]

    created = 0
    for category, section, name, description, price in items:
        _, was_created = MenuItem.objects.get_or_create(
            hotel=hotel,
            name=name,
            defaults={
                "category": category,
                "section": section,
                "description": description,
                "price": price,
                "is_available": True,
            },
        )
        if was_created:
            created += 1

    print(f"Created {created} new items. Total: {MenuItem.objects.count()}")
    print("Food:", MenuItem.objects.filter(section="food").count())
    print("Drinks:", MenuItem.objects.filter(section="drinks").count())