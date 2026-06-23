from django.contrib import admin
from django.urls import path
from django.contrib.auth import views as auth_views
from . import views

urlpatterns = [
    # Home
    path('', views.home, name='home'),

    # Products
    path('products/', views.product_list, name='product_list'),
    path('product/<slug:slug>/', views.product_detail, name='product_detail'),

    # Cart
    path('cart/', views.cart_view, name='cart'),
    path('cart/add/<int:product_id>/', views.add_to_cart, name='add_to_cart'),
    path('cart/update/<int:item_id>/', views.update_cart, name='update_cart'),
    path('cart/remove/<int:item_id>/', views.remove_from_cart, name='remove_from_cart'),

    # Checkout & Orders
    path('checkout/', views.checkout, name='checkout'),
    path('order-success/<int:order_id>/', views.order_success, name='order_success'),
    path('payment/failed/<int:order_id>/', views.payment_failed, name='payment_failed'),
    path('order/<int:order_id>/confirm-receipt/', views.user_confirm_receipt, name='user_confirm_receipt'),
    path('order/<int:order_id>/report-not-received/', views.user_report_not_received, name='user_report_not_received'),
    path('order/<int:order_id>/request-return/', views.user_request_return, name='user_request_return'),

    # Payment Gateways
    path('payment/vnpay-return/', views.vnpay_return, name='vnpay_return'),
    path('payment/vnpay-ipn/', views.vnpay_ipn, name='vnpay_ipn'),

    path('payment/paypal-return/', views.paypal_return, name='paypal_return'),
    path('payment/paypal-cancel/', views.paypal_cancel, name='paypal_cancel'),

    path('payment/retry/<int:order_id>/', views.retry_payment, name='retry_payment'),

    # Authentication
    path('login/', views.login_view, name='login'),
    path('register/', views.register_view, name='register'),
    path('activate/<uidb64>/<token>/', views.activate, name='activate'),
    path('verify-otp/', views.verify_otp, name='verify_otp'),
    path('logout/', views.logout_view, name='logout'),

    # --- KHÔI PHỤC MẬT KHẨU ---
    path('password-reset/', auth_views.PasswordResetView.as_view(
        template_name='app/password_reset.html',
        html_email_template_name='app/password_reset_email.html', 
        email_template_name='app/password_reset_email_text.html'
    ), name='password_reset'), 

    path('password-reset/done/', auth_views.PasswordResetDoneView.as_view(template_name='app/password_reset_done.html'), name='password_reset_done'),
         
    path('password-reset-confirm/<uidb64>/<token>/', auth_views.PasswordResetConfirmView.as_view(template_name='app/password_reset_confirm.html'), name='password_reset_confirm'),
         
    path('password-reset-complete/', auth_views.PasswordResetCompleteView.as_view(template_name='app/password_reset_complete.html'), name='password_reset_complete'),

    # Profile
    path('profile/', views.profile_view, name='profile'),
    path('profile/orders/<int:order_id>/cancel/', views.user_cancel_order, name='user_cancel_order'),
    path('profile/orders/<int:order_id>/', views.order_history_detail, name='order_history_detail'),

    # Admin Dashboard
    path('manage/', views.AdminDashboardView.as_view(), name='admin_dashboard'),

    # Product Management (CRUD)
    path('manage/products/', views.ProductListView.as_view(), name='manage_product_list'),
    path('manage/product/add/', views.ProductCreateView.as_view(), name='manage_product_create'),
    path('manage/product/edit/<int:pk>/', views.ProductUpdateView.as_view(), name='manage_product_update'),
    path('manage/product/delete/<int:pk>/', views.ProductDeleteView.as_view(), name='manage_product_delete'),

    # Category Management (CRUD + parent/subcategory)
    path('manage/categories/', views.CategoryListView.as_view(), name='manage_category_list'),
    path('manage/category/add/', views.CategoryCreateView.as_view(), name='manage_category_create'),
    path('manage/category/edit/<int:pk>/', views.CategoryUpdateView.as_view(), name='manage_category_update'),
    path('manage/category/delete/<int:pk>/', views.CategoryDeleteView.as_view(), name='manage_category_delete'),

    # User Management
    path('manage/users/', views.AdminUserListView.as_view(), name='manage_user_list'),
    path('manage/user/add/', views.AdminUserCreateView.as_view(), name='manage_user_create'),
    path('manage/user/edit/<int:pk>/', views.AdminUserUpdateView.as_view(), name='manage_user_update'),
    path('manage/user/delete/<int:pk>/', views.AdminUserDeleteView.as_view(), name='manage_user_delete'),

    # Order Management
    path('manage/orders/', views.AdminOrderListView.as_view(), name='manage_order_list'),
    path('manage/order/edit/<int:pk>/', views.AdminOrderUpdateView.as_view(), name='manage_order_update'),

    # Review Management
    path('manage/reviews/', views.AdminReviewListView.as_view(), name='manage_review_list'),
    path('manage/reviews/<int:pk>/edit/', views.AdminReviewUpdateView.as_view(), name='manage_review_update'),

    # Return request management
    path('manage/returns/', views.AdminReturnListView.as_view(), name='manage_return_list'),
    path('manage/returns/<int:pk>/edit/', views.AdminReturnUpdateView.as_view(), name='manage_return_update'),

    # Admin Action Logs
    path('manage/logs/', views.AdminActionLogListView.as_view(), name='manage_log_list'),

    # Policies
    path('policies/', views.policies_view, name='policies'),
]