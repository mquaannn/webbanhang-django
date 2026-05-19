from django.contrib import admin
from .models import Category, Product, Cart, CartItem, Order, OrderItem, UserProfile, AdminActionLog


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ['name', 'slug', 'icon']
    prepopulated_fields = {'slug': ('name',)}
    search_fields = ['name']


class ProductImageInline(admin.TabularInline):
    model = Product
    fields = ['image', 'image2', 'image3']
    extra = 0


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
    list_display = ['id', 'user', 'fullname', 'phone', 'total_price', 'status', 'payment_method', 'created_at']
    list_filter = ['status', 'payment_method', 'created_at']
    list_editable = ['status']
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
