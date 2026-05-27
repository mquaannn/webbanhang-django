import sys
sys.stdout.reconfigure(encoding='utf-8')
import os
import django
from django.core.files.base import ContentFile
from io import BytesIO

from manage import load_env
load_env()
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'webbanhang.settings')
django.setup()

from app.models import Category, Product

def create_placeholder_image(text, color="#e0e0e0"):
    try:
        from PIL import Image, ImageDraw
        img = Image.new('RGB', (600, 600), color=color)
        d = ImageDraw.Draw(img)
        d.text((20, 280), text[:35], fill=(200, 10, 10))
        buffer = BytesIO()
        img.save(buffer, format='PNG')
        return buffer.getvalue()
    except ImportError:
        return b''

def create_data():
    categories = [
        {'name': 'Điện thoại', 'icon': 'bi-phone', 'desc': 'Các dòng điện thoại thông minh'},
        {'name': 'Laptop', 'icon': 'bi-laptop', 'desc': 'Máy tính xách tay cấu hình cao'},
        {'name': 'Tablet', 'icon': 'bi-tablet', 'desc': 'Máy tính bảng giải trí và làm việc'},
        {'name': 'Phụ kiện', 'icon': 'bi-earbuds', 'desc': 'Tai nghe, cáp sạc, ốp lưng...'},
    ]

    for cat_data in categories:
        cat, created = Category.objects.get_or_create(name=cat_data['name'], defaults={'icon': cat_data['icon'], 'description': cat_data['desc']})
        if created:
            print(f"Created category: {cat.name}")

    phone_cat = Category.objects.get(name='Điện thoại')
    laptop_cat = Category.objects.get(name='Laptop')
    acc_cat = Category.objects.get(name='Phụ kiện')

    products = [
        {
            'category': phone_cat, 'name': 'iPhone 15 Pro Max 256GB', 'brand': 'Apple',
            'price': 34990000, 'discount_price': 32990000, 'stock': 50,
            'specs': "Màn hình: 6.7 inch\nChip: Apple A17 Pro\nRAM: 8GB\nROM: 256GB",
            'desc': 'iPhone 15 Pro Max là mẫu flagship mới nhất của Apple với khung Titanium và camera đỉnh cao.',
            'color': '#f2f2f2',
            'is_featured': True
        },
        {
            'category': phone_cat, 'name': 'Samsung Galaxy S24 Ultra 5G', 'brand': 'Samsung',
            'price': 33990000, 'discount_price': 31990000, 'stock': 30,
            'specs': "Màn hình: 6.8 inch\nChip: Snapdragon 8 Gen 3\nRAM: 12GB\nROM: 256GB",
            'desc': 'Galaxy S24 Ultra với AI tiên tiến và bút S-Pen quyền năng.',
            'color': '#8a8a8a',
            'is_featured': True
        },
        {
            'category': laptop_cat, 'name': 'MacBook Air M3 2024 13-inch', 'brand': 'Apple',
            'price': 27990000, 'discount_price': 26990000, 'stock': 20,
            'specs': "Màn hình: 13.6 inch Liquid Retina\nChip: Apple M3\nRAM: 8GB\nSSD: 256GB",
            'desc': 'MacBook Air M3 thiết kế mỏng nhẹ, sức mạnh đột phá từ chip M3.',
            'color': '#c0c0c0',
            'is_featured': True
        },
        {
            'category': laptop_cat, 'name': 'Laptop ASUS ROG Strix G15', 'brand': 'ASUS',
            'price': 24990000, 'discount_price': 23490000, 'stock': 15,
            'specs': "Màn hình: 15.6 inch 144Hz\nChip: Ryzen 7\nRAM: 16GB\nSSD: 512GB\nVGA: RTX 3050",
            'desc': 'Laptop gaming cấu hình khủng, chiến mọi tựa game.',
            'color': '#111111',
            'is_featured': False
        },
        {
            'category': acc_cat, 'name': 'Tai nghe AirPods Pro 2', 'brand': 'Apple',
            'price': 6500000, 'discount_price': 5800000, 'stock': 100,
            'specs': "Loại: In-ear\nKết nối: Bluetooth 5.3\nPin: 6 giờ",
            'desc': 'Tai nghe chống ồn chủ động tốt nhất từ Apple.',
            'color': '#ffffff',
            'is_featured': True
        }
    ]

    for p_data in products:
        p, created = Product.objects.get_or_create(name=p_data['name'], defaults={
            'category': p_data['category'],
            'brand': p_data['brand'],
            'price': p_data['price'],
            'discount_price': p_data['discount_price'],
            'stock': p_data['stock'],
            'specs': p_data['specs'],
            'description': p_data['desc'],
            'is_featured': p_data['is_featured']
        })
        if created:
            img_bytes = create_placeholder_image(p.name, p_data['color'])
            if img_bytes:
                p.image.save(f"product_{p.id}.png", ContentFile(img_bytes), save=True)
            print(f"Created product: {p.name}")

if __name__ == '__main__':
    create_data()
    print("Done generating sample data!")
