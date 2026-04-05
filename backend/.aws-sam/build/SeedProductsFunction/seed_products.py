"""Seed products table with initial data (admin only)."""

import uuid
from datetime import datetime, timezone
from decimal import Decimal

from shared.auth import is_admin
from shared.dynamodb import get_products_table
from shared.response import error, success

DEFAULT_PRODUCTS = [
    {
        "name": "MacBook Pro 16\" M3 Max",
        "price": Decimal("3499.00"),
        "image": "https://images.unsplash.com/photo-1517336714731-489689fd1ca8?w=600&h=400&fit=crop",
        "description": "Apple M3 Max Chip, 36 GB RAM, 1 TB SSD, Liquid Retina XDR Display. Das ultimative Notebook für Profis.",
        "category": "Apple",
    },
    {
        "name": "ThinkPad X1 Carbon Gen 11",
        "price": Decimal("1899.00"),
        "image": "https://images.unsplash.com/photo-1588872657578-7efd1f1555ed?w=600&h=400&fit=crop",
        "description": "Intel Core i7-1365U, 32 GB RAM, 512 GB SSD. Der Business-Klassiker – ultraleicht und zuverlässig.",
        "category": "Business",
    },
    {
        "name": "Dell XPS 15 OLED",
        "price": Decimal("2199.00"),
        "image": "https://images.unsplash.com/photo-1593642632559-0c6d3fc62b89?w=600&h=400&fit=crop",
        "description": "Intel Core i9, 32 GB RAM, 1 TB SSD, 3.5K OLED Display. Perfekt für Kreative und Designer.",
        "category": "Creator",
    },
    {
        "name": "ASUS ROG Zephyrus G16",
        "price": Decimal("2599.00"),
        "image": "https://images.unsplash.com/photo-1603302576837-37561b2e2302?w=600&h=400&fit=crop",
        "description": "Intel Core i9, RTX 4090, 32 GB RAM, 240Hz Display. Gaming-Power ohne Kompromisse.",
        "category": "Gaming",
    },
    {
        "name": "Microsoft Surface Laptop 5",
        "price": Decimal("1299.00"),
        "image": "https://images.unsplash.com/photo-1625842268584-8f3296236761?w=600&h=400&fit=crop",
        "description": "Intel Core i7, 16 GB RAM, 512 GB SSD, PixelSense Touchscreen. Elegant und leistungsstark.",
        "category": "Ultrabook",
    },
    {
        "name": "HP Spectre x360 14",
        "price": Decimal("1599.00"),
        "image": "https://images.unsplash.com/photo-1496181133206-80ce9b88a853?w=600&h=400&fit=crop",
        "description": "Intel Core i7, 16 GB RAM, 1 TB SSD, 2-in-1 Convertible mit OLED Touch. Vielseitig und premium.",
        "category": "2-in-1",
    },
]


def handler(event, context):
    if not is_admin(event):
        return error("Forbidden — admin access required", 403)

    try:
        table = get_products_table()
        now = datetime.now(timezone.utc).isoformat()

        created = 0
        for product_data in DEFAULT_PRODUCTS:
            product = {
                "id": str(uuid.uuid4()),
                **product_data,
                "createdAt": now,
                "updatedAt": now,
            }
            table.put_item(Item=product)
            created += 1

        return success({"message": f"Seeded {created} products"})
    except Exception as e:
        print(f"Error seeding products: {e}")
        return error("Failed to seed products", 500)
