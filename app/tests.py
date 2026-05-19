from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from .forms import ProductForm
from .models import AdminActionLog, Category, Product


class AdminManageTests(TestCase):
    def setUp(self):
        cache.clear()
        self.admin = User.objects.create_user(
            username='admin1',
            password='adminpass123',
            is_staff=True,
        )
        self.user = User.objects.create_user(
            username='user1',
            password='userpass123',
            is_staff=False,
        )
        self.category = Category.objects.create(name='Laptop')
        self.product = Product.objects.create(
            category=self.category,
            name='Test Product',
            description='Desc',
            price=10000000,
            stock=10,
            image='products/test.jpg',
        )

    def test_non_admin_cannot_access_manage_dashboard(self):
        self.client.login(username='user1', password='userpass123')
        resp = self.client.get(reverse('admin_dashboard'))
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.url, reverse('home'))

    def test_admin_update_product_creates_log(self):
        self.client.login(username='admin1', password='adminpass123')
        url = reverse('manage_product_update', kwargs={'pk': self.product.pk})
        response = self.client.post(
            url,
            data={
                'category': self.category.pk,
                'name': 'Product Updated',
                'brand': '',
                'description': 'Desc',
                'specs': '',
                'price': 10000000,
                'discount_price': '',
                'stock': 9,
                'warranty': '12 tháng',
                'is_featured': '',
                'is_active': 'on',
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            AdminActionLog.objects.filter(
                action='update',
                target_type='product',
                target_id=str(self.product.pk),
            ).exists()
        )
        latest = AdminActionLog.objects.filter(target_type='product').first()
        self.assertIsNotNone(latest.before_data)
        self.assertIsNotNone(latest.after_data)

    def test_category_delete_blocked_when_has_product(self):
        self.client.login(username='admin1', password='adminpass123')
        url = reverse('manage_category_delete', kwargs={'pk': self.category.pk})
        response = self.client.post(url)
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Category.objects.filter(pk=self.category.pk).exists())


class ProductFormValidationTests(TestCase):
    def setUp(self):
        self.category = Category.objects.create(name='Phone')

    def test_discount_must_be_less_than_price(self):
        image = SimpleUploadedFile('test.jpg', b'filecontent', content_type='image/jpeg')
        form = ProductForm(
            data={
                'category': self.category.pk,
                'name': 'Phone X',
                'brand': 'Brand',
                'description': 'Desc',
                'specs': '',
                'price': 1000,
                'discount_price': 1200,
                'stock': 5,
                'warranty': '12 tháng',
                'is_featured': False,
                'is_active': True,
            },
            files={'image': image}
        )
        self.assertFalse(form.is_valid())
        self.assertIn('discount_price', form.errors)


class LoginRateLimitTests(TestCase):
    def setUp(self):
        cache.clear()
        User.objects.create_user(username='user-rate', password='goodpass123')

    def test_login_rate_limit_blocks_after_many_attempts(self):
        url = reverse('login')
        for _ in range(10):
            response = self.client.post(url, data={'username': 'user-rate', 'password': 'wrong-password'})
            self.assertEqual(response.status_code, 200)

        blocked_response = self.client.post(url, data={'username': 'user-rate', 'password': 'wrong-password'})
        self.assertEqual(blocked_response.status_code, 302)
        self.assertEqual(blocked_response.url, reverse('login'))
