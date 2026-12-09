"""Sample structured data of the warehouse and a generator of large datasets."""

import random
from typing import Any

ProductRecord = dict[str, Any]

CATEGORIES: tuple[str, ...] = ("electronics", "accessories", "office", "furniture", "network")

products: list[ProductRecord] = [
    {
        "code": "P-001",
        "name": "Laptop Lenovo IdeaPad",
        "category": "electronics",
        "quantity": 12,
        "price": 28500.0,
    },
    {
        "code": "P-002",
        "name": "Wireless mouse",
        "category": "accessories",
        "quantity": 3,
        "price": 650.0,
    },
    {
        "code": "P-003",
        "name": "USB-C cable",
        "category": "accessories",
        "quantity": 40,
        "price": 199.0,
    },
    {
        "code": "P-004",
        "name": "Monitor 27 inch",
        "category": "electronics",
        "quantity": 4,
        "price": 9800.0,
    },
    {
        "code": "P-005",
        "name": "Mechanical keyboard",
        "category": "accessories",
        "quantity": 15,
        "price": 2400.0,
    },
    {
        "code": "P-006",
        "name": "Office chair",
        "category": "furniture",
        "quantity": 2,
        "price": 5600.0,
    },
    {
        "code": "P-007",
        "name": "A4 paper (500 sheets)",
        "category": "office",
        "quantity": 120,
        "price": 260.0,
    },
    {
        "code": "P-008",
        "name": "Wi-Fi router",
        "category": "network",
        "quantity": 7,
        "price": 3100.0,
    },
    {
        "code": "P-009",
        "name": "Network switch 8 ports",
        "category": "network",
        "quantity": 0,
        "price": 1450.0,
    },
    {
        "code": "P-010",
        "name": "Desk 140x70",
        "category": "furniture",
        "quantity": 5,
        "price": 7200.0,
    },
    {"code": "P-011", "name": "Stapler", "category": "office", "quantity": 25, "price": 180.0},
    {
        "code": "P-012",
        "name": "Webcam Full HD",
        "category": "electronics",
        "quantity": 9,
        "price": 1900.0,
    },
]


def generate_products(count: int, seed: int = 42) -> list[ProductRecord]:
    """Generate `count` random product records (deterministic for a given seed)."""
    rng = random.Random(seed)
    return [
        {
            "code": f"P-{index:07d}",
            "name": f"Product {index}",
            "category": rng.choice(CATEGORIES),
            "quantity": rng.randint(0, 500),
            "price": round(rng.uniform(10, 50_000), 2),
        }
        for index in range(1, count + 1)
    ]
