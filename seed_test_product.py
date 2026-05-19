# -*- coding: utf-8 -*-
import os, django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'webbanhang.settings')
django.setup()

from app.models import Category, Product

cat, _ = Category.objects.get_or_create(
    name='Laptop',
    defaults={
        'description': 'Laptop va may tinh xach tay',
        'icon': 'bi-laptop'
    }
)

p, created = Product.objects.get_or_create(
    name='Laptop Test - Dell XPS 15',
    defaults={
        'category': cat,
        'brand': 'Dell',
        'description': 'Laptop test de kiem tra chuc nang thanh toan. Intel Core i7, RAM 16GB, SSD 512GB.',
        'specs': 'CPU: Intel Core i7-13700H\nRAM: 16GB DDR5\nSSD: 512GB NVMe\nMan hinh: 15.6 inch FHD\nPin: 86Whr',
        'price': 25990000,
        'discount_price': 22990000,
        'stock': 10,
        'warranty': '12 thang',
        'is_featured': True,
        'is_active': True,
    }
)

if created:
    print('[OK] San pham da duoc tao thanh cong!')
    print(f'     Ten: {p.name}')
    print(f'     Slug: {p.slug}')
    print(f'     Gia goc: {p.price:,}d')
    print(f'     Gia KM:  {p.discount_price:,}d')
    print(f'     Ton kho: {p.stock}')
    print(f'     URL thu: http://127.0.0.1:8000/product/{p.slug}/')
else:
    print(f'[INFO] San pham da ton tai: {p.name}')
    print(f'     URL: http://127.0.0.1:8000/product/{p.slug}/')
