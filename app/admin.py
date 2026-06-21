from django.contrib import admin
from .models import (
    Category, Product, Cart, CartItem, Order, OrderItem, 
    UserProfile, AdminActionLog, ReturnRequest, Review
)

@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ['name', 'slug', 'icon']
    prepopulated_fields = {'slug': ('name',)}
    search_fields = ['name']


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ['name', 'brand', 'category', 'price', 'discount_price', 'stock', 'is_featured', 'is_active']
    list_filter = ['category', 'is_featured', 'is_active', 'brand']
    list_editable = ['price', 'discount_price', 'stock', 'is_featured', 'is_active']
    search_fields = ['name', 'brand', 'description']
    prepopulated_fields = {'slug': ('name',)}
    readonly_fields = ['created_at']
    fieldsets = (
        ('Thông tin cơ bản', {
            'fields': ('category', 'name', 'slug', 'brand', 'description', 'specs')
        }),
        ('Hình ảnh', {
            'fields': ('image', 'image2', 'image3')
        }),
        ('Giá & Kho', {
            'fields': ('price', 'discount_price', 'stock', 'warranty')
        }),
        ('Trạng thái', {
            'fields': ('is_featured', 'is_active', 'created_at')
        }),
    )


class CartItemInline(admin.TabularInline):
    model = CartItem
    extra = 0
    readonly_fields = ['product', 'quantity']


@admin.register(Cart)
class CartAdmin(admin.ModelAdmin):
    list_display = ['user', 'total_items', 'total_price', 'created_at']
    readonly_fields = ['created_at']
    inlines = [CartItemInline]


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ['product_name', 'product_price', 'quantity', 'subtotal']

    def subtotal(self, obj):
        return f"{obj.subtotal:,.0f} ₫"


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ['id', 'user', 'fullname', 'phone', 'total_price', 'status', 'payment_method', 'payment_status', 'created_at']
    list_filter = ['status', 'payment_status', 'payment_method', 'created_at']
    list_editable = ['status', 'payment_status']
    search_fields = ['user__username', 'fullname', 'phone']
    readonly_fields = ['user', 'total_price', 'created_at', 'updated_at']
    inlines = [OrderItemInline]


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ['user', 'phone', 'city']
    search_fields = ['user__username', 'user__email', 'phone']


@admin.register(AdminActionLog)
class AdminActionLogAdmin(admin.ModelAdmin):
    list_display = ['admin_user', 'action', 'target_type', 'target_id', 'created_at']
    list_filter = ['action', 'target_type', 'created_at']
    search_fields = ['admin_user__username', 'description', 'target_id']
    readonly_fields = ['before_data', 'after_data', 'created_at']


# --- CÁC MODEL MỚI BỔ SUNG ---

@admin.register(ReturnRequest)
class ReturnRequestAdmin(admin.ModelAdmin):
    list_display = ['order', 'reason', 'is_approved', 'created_at']
    list_filter = ['is_approved', 'reason', 'created_at']
    search_fields = ['order__id', 'description']
    # Khóa các trường do người dùng cung cấp
    readonly_fields = ['order', 'reason', 'description', 'proof_image', 'created_at']
    list_editable = ['is_approved']


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ('product', 'user', 'rating', 'created_at', 'is_visible', 'has_reply')
    list_filter = ('rating', 'is_visible', 'product')
    search_fields = ('comment', 'product__name', 'user__username')
    
    # KHÓA CÁC TRƯỜNG NÀY: Admin không thể fake hay sửa review của khách
    readonly_fields = ('product', 'user', 'rating', 'comment', 'created_at', 'replied_at')
    
    fieldsets = (
        ('Thông tin đánh giá (Chỉ đọc)', {
            'fields': ('product', 'user', 'rating', 'comment', 'created_at')
        }),
        ('Phản hồi từ Cửa hàng', {
            'fields': ('admin_reply', 'replied_at')
        }),
        ('Kiểm duyệt', {
            'fields': ('is_visible', 'hidden_reason'),
            'description': 'Lưu ý: Chỉ ẩn đánh giá khi vi phạm chuẩn mực (spam, chửi bới). Không ẩn đánh giá chê bai sản phẩm để đảm bảo tính khách quan.'
        }),
    )

    def has_reply(self, obj):
        return bool(obj.admin_reply)
    has_reply.short_description = 'Đã phản hồi'
    has_reply.boolean = True