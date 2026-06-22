from django.db import models
from django.contrib.auth.models import User
from django.utils.text import slugify
from django.utils import timezone


class Category(models.Model):
    name = models.CharField(max_length=200)
    parent = models.ForeignKey(
        'self',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='subcategories',
        help_text='Chọn danh mục cha nếu đây là danh mục phụ',
    )
    slug = models.SlugField(max_length=200, unique=True, blank=True)
    image = models.ImageField(upload_to='categories/', blank=True, null=True)
    description = models.TextField(blank=True)
    icon = models.CharField(max_length=100, blank=True, help_text='Bootstrap icon class, e.g. bi-laptop')

    class Meta:
        verbose_name_plural = 'Categories'
        ordering = ['name']

    def save(self, *args, **kwargs):
        if not self.slug:
            base_slug = slugify(self.name)
            slug = base_slug
            n = 1
            while Category.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f"{base_slug}-{n}"
                n += 1
            self.slug = slug
        super().save(*args, **kwargs)

    def __str__(self):
        if self.parent:
            return f"{self.parent.name} -> {self.name}"
        return self.name


class Product(models.Model):
    category = models.ForeignKey(Category, on_delete=models.CASCADE, related_name='products')
    name = models.CharField(max_length=300)
    slug = models.SlugField(max_length=300, unique=True, blank=True)
    brand = models.CharField(max_length=100, blank=True)
    image = models.ImageField(upload_to='products/')
    image2 = models.ImageField(upload_to='products/', blank=True, null=True)
    image3 = models.ImageField(upload_to='products/', blank=True, null=True)
    description = models.TextField()
    specs = models.TextField(blank=True, help_text='Thông số kỹ thuật (mỗi dòng 1 thông số)')
    price = models.DecimalField(max_digits=12, decimal_places=0)
    discount_price = models.DecimalField(max_digits=12, decimal_places=0, blank=True, null=True)
    stock = models.PositiveIntegerField(default=0, help_text="Tồn kho vật lý thực tế")
    reserved_stock = models.PositiveIntegerField(default=0, help_text="Tồn kho đang tạm giữ chờ thanh toán")
    warranty = models.CharField(max_length=100, blank=True, default='12 tháng')
    is_featured = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def save(self, *args, **kwargs):
        if not self.slug:
            base_slug = slugify(self.name)
            slug = base_slug
            n = 1
            while Product.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f"{base_slug}-{n}"
                n += 1
            self.slug = slug
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name

    @property
    def discount_percent(self):
        if self.discount_price and self.price > 0:
            return int((1 - self.discount_price / self.price) * 100)
        return 0

    @property
    def final_price(self):
        return self.discount_price if self.discount_price else self.price

    @property
    def get_specs(self):
        if self.specs:
            return [s.strip() for s in self.specs.split('\n') if s.strip()]
        return []

    @property
    def available_stock(self):
        return max(0, self.stock - self.reserved_stock)

    @property
    def is_in_stock(self):
        return self.available_stock > 0


class Cart(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='cart')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Cart of {self.user.username}"

    @property
    def total_items(self):
        return sum(item.quantity for item in self.items.all())

    @property
    def total_price(self):
        return sum(item.subtotal for item in self.items.all())


class CartItem(models.Model):
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='cart_items')
    quantity = models.PositiveIntegerField(default=1)
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('cart', 'product')
        ordering = ['-added_at']

    def __str__(self):
        return f"{self.quantity}x {self.product.name}"

    @property
    def subtotal(self):
        return self.product.final_price * self.quantity


class Order(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Chờ xử lý'),
        ('confirmed', 'Đã xác nhận'),
        ('shipping', 'Đang giao hàng'),
        ('delivered', 'Đã giao (Chờ khách xác nhận)'), 
        ('completed', 'Hoàn tất (Khách đã nhận)'),    
        ('return_requested', 'Yêu cầu trả hàng'),
        ('not_received', 'Báo không nhận được hàng'),      
        ('returned', 'Đã trả hàng/Hoàn tiền'),         
        ('cancelled', 'Đã hủy'),
    ]
    PAYMENT_CHOICES = [
        ('cod', 'Thanh toán khi nhận hàng (COD)'),
        ('transfer', 'Chuyển khoản ngân hàng'),
        ('vnpay', 'Thanh toán qua VNPay'),
        ('paypal', 'Thanh toán qua Paypal'),
    ]
    PAYMENT_STATUS_CHOICES = [
        ('pending', 'Chờ thanh toán'),
        ('paid', 'Đã thanh toán'),
        ('failed', 'Thanh toán thất bại'),
        ('refunding', 'Chờ hoàn tiền'), 
        ('refunded', 'Đã hoàn tiền'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='orders')
    fullname = models.CharField(max_length=200)
    phone = models.CharField(max_length=20)
    address = models.TextField()
    city = models.CharField(max_length=100)
    note = models.TextField(blank=True)
    payment_method = models.CharField(max_length=20, choices=PAYMENT_CHOICES, default='cod')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    total_price = models.DecimalField(max_digits=14, decimal_places=0, default=0)
    payment_status = models.CharField(max_length=20, choices=PAYMENT_STATUS_CHOICES, default='pending')
    payment_id = models.CharField(max_length=200, blank=True)
    is_paid = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Đơn hàng #{self.id} - {self.user.username}"

    def get_status_display_class(self):
        mapping = {
            'pending': 'warning',
            'confirmed': 'info',
            'shipping': 'primary',
            'delivered': 'success',
            'cancelled': 'danger',
        }
        return mapping.get(self.status, 'secondary')

    def get_payment_status_display_class(self):
        mapping = {
            'pending': 'warning',       
            'paid': 'success',          
            'failed': 'danger',         
            'refunding': 'info',        
            'refunded': 'secondary',    
        }
        return mapping.get(self.payment_status, 'secondary')


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.SET_NULL, null=True)
    product_name = models.CharField(max_length=300)
    product_price = models.DecimalField(max_digits=12, decimal_places=0)
    quantity = models.PositiveIntegerField(default=1)

    def __str__(self):
        return f"{self.quantity}x {self.product_name}"

    @property
    def subtotal(self):
        return self.product_price * self.quantity


class UserProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    phone = models.CharField(max_length=20, blank=True)
    address = models.TextField(blank=True)
    city = models.CharField(max_length=100, blank=True)
    avatar = models.ImageField(upload_to='avatars/', blank=True, null=True)
    is_email_verified = models.BooleanField(default=False)

    def __str__(self):
        return f"Profile of {self.user.username}"


class Review(models.Model):
    product = models.ForeignKey('Product', on_delete=models.CASCADE, related_name='reviews')
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    rating = models.PositiveIntegerField(default=5)
    comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    admin_reply = models.TextField(blank=True, null=True, help_text="Phản hồi từ Chủ cửa hàng")
    replied_at = models.DateTimeField(blank=True, null=True)
    
    is_visible = models.BooleanField(default=True, help_text="Tắt nếu review chứa từ ngữ thô tục/spam")
    hidden_reason = models.CharField(
        max_length=255, blank=True, 
        help_text="Ghi chú lý do ẩn để đảm bảo tính minh bạch (VD: Chứa từ ngữ thô tục)"
    )

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user.username} - {self.product.name} ({self.rating} sao)"

    def save(self, *args, **kwargs):
        # Tự động lưu thời gian phản hồi nếu admin nhập câu trả lời
        if self.admin_reply and not self.replied_at:
            self.replied_at = timezone.now()
        super().save(*args, **kwargs)


class AdminActionLog(models.Model):
    admin_user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='admin_action_logs')
    action = models.CharField(max_length=50)
    target_type = models.CharField(max_length=50)
    target_id = models.CharField(max_length=50, blank=True)
    description = models.TextField(blank=True)
    before_data = models.JSONField(blank=True, null=True)
    after_data = models.JSONField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.admin_user} - {self.action} {self.target_type}#{self.target_id}"

class ReturnRequest(models.Model):
    REASON_CHOICES = [
        ('damaged', 'Hàng bị hỏng/vỡ'),
        ('wrong_item', 'Giao sai sản phẩm'),
        ('missing_parts', 'Thiếu phụ kiện/sản phẩm'),
        ('not_as_described', 'Không giống mô tả'),
        ('other', 'Lý do khác'),
    ]

    order = models.OneToOneField(Order, on_delete=models.CASCADE, related_name='return_request')
    reason = models.CharField(max_length=50, choices=REASON_CHOICES)
    description = models.TextField(help_text="Chi tiết vấn đề khách hàng gặp phải")
    proof_image = models.ImageField(upload_to='returns/proofs/', blank=True, null=True)
    is_approved = models.BooleanField(null=True, blank=True, help_text="Null: Chờ duyệt, True: Đồng ý, False: Từ chối")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Yêu cầu hoàn trả - Đơn #{self.order.id}"