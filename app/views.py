from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib import messages
from django.http import JsonResponse, HttpResponse
from django.db.models import Q, Count, Sum
from django.conf import settings
from django.core.cache import cache
from django.forms.models import model_to_dict
from django.core.serializers.json import DjangoJSONEncoder
import json
import uuid
import random
from .models import Category, Product, Cart, CartItem, Order, OrderItem, UserProfile, Review, AdminActionLog, ReturnRequest
from .forms import (
    LoginForm, RegisterForm, ProfileForm, CheckoutForm, PasswordChangeForm, ProductForm,
    CategoryForm, AdminUserForm, OrderAdminForm, AdminUserCreateForm, AdminReviewForm, AdminReturnRequestForm
)
from .vnpay import VNPay
from django.views.generic import ListView, CreateView, UpdateView, DeleteView
from django.urls import reverse_lazy
from django.urls import reverse
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.core.paginator import Paginator
from django.contrib.sites.shortcuts import get_current_site
from django.template.loader import render_to_string
from django.utils.http import urlsafe_base64_encode
from django.utils.encoding import force_bytes
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import EmailMessage
from django.contrib.auth import get_user_model
from django.utils.http import urlsafe_base64_decode
from django.utils.encoding import force_str
from django.db import transaction
from .paypal import PayPalAPI
from django.utils import timezone
from datetime import timedelta


# ─── Helpers ─────────────────────────────────────────────────────────────────
def get_cart_count(request):
    if request.user.is_authenticated:
        cart, _ = Cart.objects.get_or_create(user=request.user)
        return cart.total_items
    return 0

def get_client_ip(request):
    forwarded = request.META.get('HTTP_X_FORWARDED_FOR')
    if forwarded:
        return forwarded.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR', '')

def is_rate_limited(key, limit, window_seconds):
    attempts = cache.get(key, 0)
    if attempts >= limit:
        return True
    cache.set(key, attempts + 1, timeout=window_seconds)
    return False

def model_snapshot(instance, fields):
    if not instance:
        return None
    raw = model_to_dict(instance, fields=fields)
    return json.loads(json.dumps(raw, cls=DjangoJSONEncoder))

def log_admin_action(request, action, target_type, target_id='', description='', before_data=None, after_data=None):
    if request.user.is_authenticated and request.user.is_staff:
        AdminActionLog.objects.create(
            admin_user=request.user,
            action=action,
            target_type=target_type,
            target_id=str(target_id) if target_id else '',
            description=description,
            before_data=before_data,
            after_data=after_data,
        )


# ─── Home ────────────────────────────────────────────────────────────────────
def home(request):
    parent_categories = Category.objects.filter(
        parent__isnull=True
    ).prefetch_related('subcategories').order_by('name')
    
    featured_products = Product.objects.filter(is_featured=True, is_active=True)[:8]
    new_arrivals = Product.objects.filter(is_active=True).order_by('-created_at')[:8]
    
    context = {
        'parent_categories': parent_categories, 
        'featured_products': featured_products,
        'new_arrivals': new_arrivals,
        'cart_count': get_cart_count(request),
    }
    return render(request, 'app/home.html', context)


# ─── Products ─────────────────────────────────────────────────────────────────
def product_list(request):
    products = Product.objects.filter(is_active=True).select_related('category')
    categories = Category.objects.all()

    category_slug = request.GET.get('category', '')
    search_query = request.GET.get('q', '').strip()
    sort = request.GET.get('sort', 'newest')
    min_price = request.GET.get('min_price', '')
    max_price = request.GET.get('max_price', '')

    selected_category = None
    if category_slug:
        selected_category = get_object_or_404(Category, slug=category_slug)
        products = products.filter(category=selected_category)

    if search_query:
        products = products.filter(
            Q(name__unaccent__icontains=search_query) |
            Q(brand__unaccent__icontains=search_query) |
            Q(description__unaccent__icontains=search_query)
        )

    if min_price:
        try:
            mp = float(min_price)
            products = products.filter(
                Q(discount_price__isnull=True, price__gte=mp) |
                Q(discount_price__isnull=False, discount_price__gte=mp)
            )
        except ValueError:
            pass
    if max_price:
        try:
            mp = float(max_price)
            products = products.filter(
                Q(discount_price__isnull=True, price__lte=mp) |
                Q(discount_price__isnull=False, discount_price__lte=mp)
            )
        except ValueError:
            pass

    sort_map = {
        'newest': '-created_at',
        'oldest': 'created_at',
        'name': 'name',
        'price_asc': 'price',
        'price_desc': '-price',
    }
    products = products.order_by(sort_map.get(sort, '-created_at'))

    paginator = Paginator(products, 8)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    context = {
        'products': page_obj,  # Pass page_obj instead of queryset
        'page_obj': page_obj,
        'categories': categories,
        'selected_category': selected_category,
        'search_query': search_query,
        'sort': sort,
        'min_price': min_price,
        'max_price': max_price,
        'cart_count': get_cart_count(request),
        'total_results': paginator.count,
    }
    return render(request, 'app/product_list.html', context)

def product_detail(request, slug):
    product = get_object_or_404(Product, slug=slug, is_active=True)
    
    # --- LOGIC KIỂM TRA QUYỀN ĐÁNH GIÁ ---
    can_review = False
    if request.user.is_authenticated:
        # Cho phép đánh giá nếu đơn hàng ở trạng thái 'Đã giao' hoặc 'Hoàn tất'
        has_purchased = OrderItem.objects.filter(
            order__user=request.user,
            order__status__in=['delivered', 'completed'], # Đã cập nhật dòng này
            product=product
        ).exists()
        
        # Kiểm tra xem user đã đánh giá sản phẩm này chưa
        has_reviewed = Review.objects.filter(
            user=request.user, 
            product=product
        ).exists()
        
        can_review = has_purchased and not has_reviewed

    # --- XỬ LÝ POST REVIEW ---
    if request.method == 'POST' and request.user.is_authenticated:
        # Chặn ngay ở backend nếu user cố tình gửi POST request mà không có quyền
        if not can_review:
            messages.error(request, 'Bạn chỉ có thể đánh giá sau khi đã mua và nhận sản phẩm này, hoặc bạn đã đánh giá rồi!')
            return redirect('product_detail', slug=product.slug)

        try:
            rating = int(request.POST.get('rating', 5))
        except ValueError:
            rating = 5
            
        comment = request.POST.get('comment', '').strip()
        if comment:
            Review.objects.create(product=product, user=request.user, rating=rating, comment=comment)
            messages.success(request, 'Cảm ơn bạn đã đánh giá sản phẩm!')
            return redirect('product_detail', slug=product.slug)

    # --- RENDER DỮ LIỆU ---
    reviews = product.reviews.all()
    avg_rating = sum([r.rating for r in reviews]) / reviews.count() if reviews.exists() else 0

    related_products = Product.objects.filter(
        category=product.category, is_active=True
    ).exclude(id=product.id)[:4]

    images = [img for img in [product.image, product.image2, product.image3] if img]

    context = {
        'product': product,
        'related_products': related_products,
        'images': images,
        'reviews': reviews,
        'avg_rating': round(avg_rating, 1),
        'cart_count': get_cart_count(request),
        'can_review': can_review,
    }
    return render(request, 'app/product_detail.html', context)

# ─── Cart ─────────────────────────────────────────────────────────────────────
@login_required
def cart_view(request):
    cart, _ = Cart.objects.get_or_create(user=request.user)
    items = cart.items.select_related('product').all()
    context = {
        'cart': cart,
        'items': items,
        'cart_count': cart.total_items,
    }
    return render(request, 'app/cart.html', context)

@login_required
def add_to_cart(request, product_id):
    product = get_object_or_404(Product, id=product_id, is_active=True)
    
    if not product.is_in_stock:
        messages.error(request, 'Sản phẩm đã hết hàng!')
        return redirect('product_detail', slug=product.slug)

    quantity = int(request.POST.get('quantity', 1))
    cart, _ = Cart.objects.get_or_create(user=request.user)

    current_item = CartItem.objects.filter(cart=cart, product=product).first()
    current_qty = current_item.quantity if current_item else 0
    
    if current_qty + quantity > product.available_stock:
        messages.error(request, f'Không đủ hàng. Sản phẩm {product.name} chỉ còn {product.available_stock} cái có thể mua.')
        return redirect('product_detail', slug=product.slug)

    item, created = CartItem.objects.get_or_create(
        cart=cart, product=product,
        defaults={'quantity': quantity}
    )
    if not created:
        item.quantity += quantity
        item.save()

    messages.success(request, f'Đã thêm <strong>{product.name}</strong> vào giỏ hàng!')
    return redirect('cart')

@login_required
def update_cart(request, item_id):
    item = get_object_or_404(CartItem, id=item_id, cart__user=request.user)
    action = request.GET.get('action')

    if action == 'plus':
        if item.quantity + 1 > item.product.available_stock:
            if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                return JsonResponse({'error': 'Vượt quá số lượng có thể mua', 'quantity': item.quantity})
            messages.error(request, f'Không đủ hàng. Sản phẩm này chỉ còn {item.product.available_stock} cái có thể mua.')
        else:
            item.quantity += 1
            item.save()
            
    elif action == 'minus':
        if item.quantity > 1:
            item.quantity -= 1
            item.save()
        else:
            item.delete()
            if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                cart, _ = Cart.objects.get_or_create(user=request.user)
                return JsonResponse({
                    'removed': True,
                    'total': float(cart.total_price),
                    'total_items': cart.total_items,
                })
            return redirect('cart')
            
    elif action == 'set':
        try:
            qty = int(request.GET.get('qty', 1))
            if qty < 1:
                item.delete()
                cart, _ = Cart.objects.get_or_create(user=request.user)
                if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                    return JsonResponse({'removed': True, 'total': float(cart.total_price), 'total_items': cart.total_items})
                return redirect('cart')
            else:
                if qty > item.product.available_stock:
                    qty = item.product.available_stock
                item.quantity = qty
                item.save()
        except (ValueError, TypeError):
            pass

    if request.headers.get('x-requested-with') == 'XMLHttpRequest':
        cart, _ = Cart.objects.get_or_create(user=request.user)
        refreshed_item = CartItem.objects.filter(id=item_id).first()
        return JsonResponse({
            'removed': False,
            'quantity': refreshed_item.quantity if refreshed_item else 0,
            'subtotal': float(refreshed_item.subtotal) if refreshed_item else 0,
            'total': float(cart.total_price),
            'total_items': cart.total_items,
        })
    return redirect('cart')

@login_required
def remove_from_cart(request, item_id):
    item = get_object_or_404(CartItem, id=item_id, cart__user=request.user)
    item.delete()
    messages.success(request, 'Đã xóa sản phẩm khỏi giỏ hàng.')
    return redirect('cart')

# ─── Checkout & Order ─────────────────────────────────────────────────────────
@login_required
def checkout(request):
    cart, _ = Cart.objects.get_or_create(user=request.user)
    items = cart.items.select_related('product').all()

    if not items.exists():
        messages.warning(request, 'Giỏ hàng của bạn đang trống!')
        return redirect('cart')

    profile = getattr(request.user, 'profile', None)
    initial = {
        'fullname': request.user.get_full_name() or request.user.username,
        'phone': profile.phone if profile else '',
        'address': profile.address if profile else '',
        'city': profile.city if profile else '',
    }

    if request.method == 'POST':
        form = CheckoutForm(request.POST)
        if form.is_valid():
            payment_method = form.cleaned_data['payment_method']
            
            # --- BLOCK 1: GIAO DỊCH DATABASE AN TOÀN (ATOMIC) ---
            try:
                with transaction.atomic():
                    # 1. Lấy ID sản phẩm & Khóa (Lock) dòng dữ liệu
                    product_ids = [item.product_id for item in items]
                    locked_products = Product.objects.select_for_update().filter(id__in=product_ids)
                    product_map = {p.id: p for p in locked_products}

                    # 2. Kiểm tra tồn kho an toàn
                    for item in items:
                        p = product_map.get(item.product_id)
                        if not p:
                            raise ValueError(f"Sản phẩm {item.product.name} không còn tồn tại.")
                        
                        if item.quantity > p.available_stock:
                            raise ValueError(f'Sản phẩm "{p.name}" chỉ còn {p.available_stock} cái có thể mua. Vui lòng cập nhật lại.')

                    # 3. Tạo Order (Trạng thái Pending)
                    order = form.save(commit=False)
                    order.user = request.user
                    order.total_price = cart.total_price
                    order.payment_status = 'pending'
                    order.status = 'pending'
                    order.save()

                    # 4. Tăng kho tạm giữ (reserved_stock) & Lưu OrderItem
                    for item in items:
                        p = product_map[item.product_id]
                        p.reserved_stock += item.quantity
                        p.save()

                        OrderItem.objects.create(
                            order=order,
                            product=p,
                            product_name=p.name,
                            product_price=p.final_price,
                            quantity=item.quantity,
                        )

                    # 5. Xóa giỏ hàng sau khi chốt đơn thành công
                    cart.items.all().delete()
                    
            except ValueError as e:
                # Bắt lỗi thiếu kho, thông báo cho user và dừng tiến trình
                messages.error(request, str(e))
                return redirect('cart')

            # --- BLOCK 2: GỌI API THANH TOÁN  ---
            if payment_method == 'vnpay':
                vnpay_config = {
                    'VNPAY_TMN_CODE': settings.VNPAY_TMN_CODE,
                    'VNPAY_HASH_SECRET_KEY': settings.VNPAY_HASH_SECRET_KEY,
                    'VNPAY_PAYMENT_URL': settings.VNPAY_PAYMENT_URL,
                    'VNPAY_RETURN_URL': settings.VNPAY_RETURN_URL,
                }
                gateway = VNPay(vnpay_config)
                ip = get_client_ip(request)
                
                pay_url = gateway.get_payment_url(
                    order_id=order.id,
                    amount=int(order.total_price),
                    order_desc=f'Thanh toan don hang #{order.id}',
                    ip_addr=ip,
                )
                return redirect(pay_url)

            elif payment_method == 'paypal':
                paypal_api = PayPalAPI(settings.PAYPAL_CLIENT_ID, settings.PAYPAL_SECRET, settings.PAYPAL_MODE)
                
                # Chuyển đổi VNĐ sang USD (Tạm tính tỷ giá 25,400)
                amount_usd = round(float(order.total_price) / 25400, 2)
                
                # PayPal cho phép cấu hình linh hoạt URL trả về ngay trong lúc gọi API
                return_url = request.build_absolute_uri(reverse('paypal_return')) + f"?order_id={order.id}"
                cancel_url = request.build_absolute_uri(reverse('paypal_cancel')) + f"?order_id={order.id}"
                
                try:
                    paypal_response = paypal_api.create_order(order.id, amount_usd, return_url, cancel_url)
                    
                    # Tìm link chuyển hướng user sang PayPal
                    for link in paypal_response.get('links', []):
                        if link['rel'] == 'approve':
                            return redirect(link['href'])
                            
                except Exception as e:
                    # Rollback thủ công nếu lỗi API (Giống hệt MoMo)
                    order.payment_status = 'failed'
                    order.status = 'cancelled'
                    order.save()
                    for order_item in order.items.all():
                        if order_item.product:
                            order_item.product.reserved_stock -= order_item.quantity
                            order_item.product.save()
                    messages.error(request, 'Không thể kết nối tới PayPal lúc này.')
                    return redirect('checkout')

            else:
                # COD hoặc Chuyển khoản (Xong ngay lập tức)
                messages.success(request, 'Đặt hàng thành công! Đơn hàng của bạn đang được xử lý.')
                return redirect('order_success', order_id=order.id)

    else:
        form = CheckoutForm(initial=initial)

    context = {'form': form, 'cart': cart, 'items': items, 'cart_count': cart.total_items}
    return render(request, 'app/checkout.html', context)

@login_required
def order_success(request, order_id):
    order = get_object_or_404(Order, id=order_id, user=request.user)
    return render(request, 'app/order_success.html', {'order': order, 'cart_count': get_cart_count(request)})

def user_cancel_order(request, order_id):
    order = get_object_or_404(Order, id=order_id, user=request.user)
    
    # 1. Chỉ cho phép khách tự hủy khi hàng chưa xuất kho (pending hoặc confirmed)
    if order.status not in ['pending', 'confirmed']:
        messages.error(request, 'Đơn hàng đang trên đường giao hoặc đã hoàn tất, bạn không thể tự hủy. Vui lòng liên hệ CSKH.')
        return redirect('order_history_detail', order_id=order.id)

    try:
        with transaction.atomic():
            locked_order = Order.objects.select_for_update().get(id=order.id)
            
            # Double check trạng thái sau khi lock
            if locked_order.status not in ['pending', 'confirmed']:
                messages.error(request, 'Trạng thái đơn hàng đã thay đổi, không thể hủy.')
                return redirect('order_history_detail', order_id=order.id)

            locked_order.status = 'cancelled'

            # 2. Xử lý logic theo dòng tiền
            if locked_order.is_paid:
                # Đã thanh toán online -> Chuyển sang chờ hoàn tiền
                locked_order.payment_status = 'refunding'
                locked_order.note = f"{locked_order.note}\n[Hệ thống] Khách tự hủy đơn. Chuyển kế toán hoàn tiền."
                
                # Trả lại kho vật lý vì đơn online đã trừ stock khi thanh toán thành công
                for item in locked_order.items.all():
                    if item.product:
                        item.product.stock += item.quantity
                        item.product.save()
            else:
                # Chưa thanh toán (COD hoặc pending MoMo/VNPay)
                locked_order.payment_status = 'failed' 
                locked_order.note = f"{locked_order.note}\n[Hệ thống] Khách tự hủy đơn COD/Chưa thanh toán."
                
                # Trả lại kho tạm giữ (vì COD chỉ giữ reserved_stock lúc chốt đơn)
                for item in locked_order.items.all():
                    if item.product:
                        item.product.reserved_stock -= item.quantity
                        item.product.save()

            locked_order.save()
            messages.success(request, 'Đã hủy đơn hàng thành công.')

    except Exception as e:
        messages.error(request, 'Đã xảy ra lỗi khi hủy đơn. Vui lòng thử lại.')
        
    return redirect('order_history_detail', order_id=order.id)

@login_required
def retry_payment(request, order_id):
    """Xử lý tính năng Thanh toán lại cho các đơn hàng chưa thanh toán xong (Drop-off)"""
    order = get_object_or_404(Order, id=order_id, user=request.user)

    # 1. Ràng buộc bảo mật & logic
    if order.status == 'cancelled':
        messages.error(request, 'Đơn hàng này đã bị hủy, không thể tiếp tục thanh toán.')
        return redirect('order_history_detail', order_id=order.id)

    if order.is_paid or order.payment_status != 'pending':
        messages.info(request, 'Đơn hàng này đã được thanh toán hoặc không ở trạng thái chờ thanh toán.')
        return redirect('order_history_detail', order_id=order.id)

    # 2. Định tuyến lại cổng thanh toán
    if order.payment_method == 'vnpay':
        vnpay_config = {
            'VNPAY_TMN_CODE': settings.VNPAY_TMN_CODE,
            'VNPAY_HASH_SECRET_KEY': settings.VNPAY_HASH_SECRET_KEY,
            'VNPAY_PAYMENT_URL': settings.VNPAY_PAYMENT_URL,
            'VNPAY_RETURN_URL': settings.VNPAY_RETURN_URL,
        }
        gateway = VNPay(vnpay_config)
        ip = get_client_ip(request)

        # Tạo lại URL thanh toán VNPay với mã đơn hàng cũ
        pay_url = gateway.get_payment_url(
            order_id=order.id,
            amount=int(order.total_price),
            order_desc=f'Thanh toan don hang #{order.id}',
            ip_addr=ip,
        )
        return redirect(pay_url)

    elif order.payment_method == 'paypal':
        paypal_api = PayPalAPI(settings.PAYPAL_CLIENT_ID, settings.PAYPAL_SECRET, settings.PAYPAL_MODE)
        amount_usd = round(float(order.total_price) / 25400, 2)

        return_url = request.build_absolute_uri(reverse('paypal_return')) + f"?order_id={order.id}"
        cancel_url = request.build_absolute_uri(reverse('paypal_cancel')) + f"?order_id={order.id}"

        try:
            # Tạo lại session thanh toán PayPal
            paypal_response = paypal_api.create_order(order.id, amount_usd, return_url, cancel_url)
            
            for link in paypal_response.get('links', []):
                if link['rel'] == 'approve':
                    return redirect(link['href'])
                    
        except Exception as e:
            messages.error(request, 'Không thể kết nối tới PayPal lúc này. Vui lòng thử lại sau.')
            return redirect('order_history_detail', order_id=order.id)

    else:
        messages.error(request, 'Phương thức thanh toán này không hỗ trợ thanh toán lại online.')
        return redirect('order_history_detail', order_id=order.id)
        
# ─── VNPay Return ─────────────────────────────────────────────────────────────
def vnpay_return(request):
    """Handle VNPay redirect after payment (both success and failure)."""
    params = request.GET.dict()
    vnpay_config = {
        'VNPAY_TMN_CODE': settings.VNPAY_TMN_CODE,
        'VNPAY_HASH_SECRET_KEY': settings.VNPAY_HASH_SECRET_KEY,
        'VNPAY_PAYMENT_URL': settings.VNPAY_PAYMENT_URL,
        'VNPAY_RETURN_URL': settings.VNPAY_RETURN_URL,
    }
    gateway = VNPay(vnpay_config)
    is_valid = gateway.verify_return(params)
    response_code = params.get('vnp_ResponseCode', '')
    order_id = params.get('vnp_TxnRef', '')
    txn_id = params.get('vnp_TransactionNo', '')

    try:
        order = Order.objects.get(id=order_id)
    except Order.DoesNotExist:
        messages.error(request, 'Không tìm thấy đơn hàng.')
        return redirect('home')

    if not is_valid:
        messages.error(request, 'Sai chữ ký bảo mật từ VNPay!')
        return redirect('home')

    # --- SỬ DỤNG LOCK Ở ĐÂY ĐỂ TRÁNH ĐỤNG ĐỘ VỚI IPN ---
    with transaction.atomic():
        # Khóa đơn hàng lại cho đến khi xử lý xong
        locked_order = Order.objects.select_for_update().get(id=order.id)
        
        if response_code == '00':
            # Chỉ cập nhật nếu đơn hàng chưa được xử lý bởi IPN
            if locked_order.payment_status == 'pending':
                locked_order.payment_status = 'paid'
                locked_order.is_paid = True
                locked_order.payment_id = txn_id
                locked_order.status = 'confirmed' # Chuyển sang đã xác nhận
                locked_order.save()
                
                # Xuất kho: Trừ kho vật lý và nhả kho tạm giữ
                for item in locked_order.items.all():
                    if item.product:
                        item.product.stock -= item.quantity
                        item.product.reserved_stock -= item.quantity
                        item.product.save()
            
            # Xóa sản phẩm đã mua khỏi giỏ hàng
            cart, _ = Cart.objects.get_or_create(user=locked_order.user)
            ordered_product_ids = locked_order.items.values_list('product_id', flat=True)
            cart.items.filter(product_id__in=ordered_product_ids).delete()
            
            messages.success(request, f'Thanh toán VNPay thành công! Mã giao dịch: {txn_id}')
            return redirect('order_success', order_id=locked_order.id)
            
        else:
            # Xử lý khi giao dịch thất bại / hủy
            if locked_order.payment_status == 'pending':
                locked_order.payment_status = 'failed'
                locked_order.status = 'cancelled'
                locked_order.save()
                
                # Rollback: Chỉ nhả kho tạm giữ (reserved_stock), KHÔNG được cộng stock
                for item in locked_order.items.all():
                    if item.product:
                        item.product.reserved_stock -= item.quantity
                        item.product.save()
            
            messages.error(request, 'Thanh toán VNPay thất bại hoặc bị hủy. Giỏ hàng của bạn vẫn được giữ nguyên.')
            return redirect('payment_failed', order_id=locked_order.id)

# ─── VNPay IPN (Xử lý ngầm Server-to-Server) ──────────────────────────────────
def vnpay_ipn(request):
    """VNPay gọi ngầm vào đây để báo kết quả (Đảm bảo độ chính xác tuyệt đối)."""
    params = request.GET.dict()
    vnpay_config = {
        'VNPAY_TMN_CODE': settings.VNPAY_TMN_CODE,
        'VNPAY_HASH_SECRET_KEY': settings.VNPAY_HASH_SECRET_KEY,
        'VNPAY_PAYMENT_URL': settings.VNPAY_PAYMENT_URL,
        'VNPAY_RETURN_URL': settings.VNPAY_RETURN_URL,
    }
    gateway = VNPay(vnpay_config)
    is_valid = gateway.verify_return(params)
    
    if not is_valid:
        return JsonResponse({'RspCode': '97', 'Message': 'Invalid Signature'})

    order_id = params.get('vnp_TxnRef', '')
    response_code = params.get('vnp_ResponseCode', '')
    txn_id = params.get('vnp_TransactionNo', '')

    try:
        with transaction.atomic():
            order = Order.objects.select_for_update().get(id=order_id)
            
            # Kiểm tra xem đơn đã được xử lý chưa (tránh trừ kho 2 lần)
            if order.payment_status != 'pending':
                return JsonResponse({'RspCode': '02', 'Message': 'Order already confirmed'})
            
            # Khớp số tiền
            vnp_Amount = int(params.get('vnp_Amount', 0)) / 100
            if int(order.total_price) != int(vnp_Amount):
                return JsonResponse({'RspCode': '04', 'Message': 'Invalid Amount'})

            if response_code == '00':
                order.payment_status = 'paid'
                order.is_paid = True
                order.payment_id = txn_id
                order.status = 'confirmed'
                order.save()
                
                # Trừ kho vật lý, nhả kho tạm giữ
                for item in order.items.all():
                    if item.product:
                        item.product.stock -= item.quantity
                        item.product.reserved_stock -= item.quantity
                        item.product.save()
            else:
                order.payment_status = 'failed'
                order.status = 'cancelled'
                order.save()
                
                # Nhả kho tạm giữ
                for item in order.items.all():
                    if item.product:
                        item.product.reserved_stock -= item.quantity
                        item.product.save()

            return JsonResponse({'RspCode': '00', 'Message': 'Confirm Success'})

    except Order.DoesNotExist:
        return JsonResponse({'RspCode': '01', 'Message': 'Order not found'})
    except Exception as e:
        return JsonResponse({'RspCode': '99', 'Message': 'Unknown error'})

# ─── PayPal Return & Cancel ───────────────────────────────────────────────────
def paypal_return(request):
    """Xử lý Capture tiền sau khi khách Approve trên PayPal."""
    paypal_order_id = request.GET.get('token')
    local_order_id = request.GET.get('order_id')

    try:
        order = Order.objects.get(id=local_order_id)
    except Order.DoesNotExist:
        messages.error(request, 'Không tìm thấy đơn hàng.')
        return redirect('home')

    paypal_api = PayPalAPI(settings.PAYPAL_CLIENT_ID, settings.PAYPAL_SECRET, settings.PAYPAL_MODE)

    with transaction.atomic():
        locked_order = Order.objects.select_for_update().get(id=order.id)
        
        if locked_order.payment_status == 'pending':
            # Thực hiện Capture (Chốt tiền ngầm từ Server)
            capture_res = paypal_api.capture_order(paypal_order_id)
            status = capture_res.get('status')
            
            if status == 'COMPLETED':
                locked_order.payment_status = 'paid'
                locked_order.is_paid = True
                locked_order.payment_id = paypal_order_id
                locked_order.status = 'confirmed'
                locked_order.save()
                
                # Trừ kho vật lý, nhả kho tạm giữ
                for item in locked_order.items.all():
                    if item.product:
                        item.product.stock -= item.quantity
                        item.product.reserved_stock -= item.quantity
                        item.product.save()

                # Xóa giỏ hàng
                cart, _ = Cart.objects.get_or_create(user=locked_order.user)
                ordered_product_ids = locked_order.items.values_list('product_id', flat=True)
                cart.items.filter(product_id__in=ordered_product_ids).delete()
                
                messages.success(request, f'Thanh toán PayPal thành công! Mã GD: {paypal_order_id}')
                return redirect('order_success', order_id=locked_order.id)
            else:
                locked_order.payment_status = 'failed'
                locked_order.status = 'cancelled'
                locked_order.save()
                
                # Rollback kho
                for item in locked_order.items.all():
                    if item.product:
                        item.product.reserved_stock -= item.quantity
                        item.product.save()
                        
                messages.error(request, 'Giao dịch PayPal không thành công hoặc bị từ chối.')
                return redirect('payment_failed', order_id=locked_order.id)
        else:
            # Đơn đã xử lý
            return redirect('order_success', order_id=locked_order.id)

def paypal_cancel(request):
    """Xử lý khi khách bấm nút Cancel ngay trên màn hình PayPal."""
    local_order_id = request.GET.get('order_id')
    try:
        order = Order.objects.get(id=local_order_id)
    except Order.DoesNotExist:
        return redirect('cart')

    with transaction.atomic():
        locked_order = Order.objects.select_for_update().get(id=order.id)
        if locked_order.payment_status == 'pending':
            locked_order.payment_status = 'failed'
            locked_order.status = 'cancelled'
            locked_order.save()
            
            # Rollback kho tạm giữ
            for item in locked_order.items.all():
                if item.product:
                    item.product.reserved_stock -= item.quantity
                    item.product.save()

    messages.error(request, 'Bạn đã hủy giao dịch PayPal. Giỏ hàng được giữ nguyên.')
    return redirect('payment_failed', order_id=locked_order.id)

@login_required
def payment_failed(request, order_id):
    """Show payment failure page with option to retry or return to cart."""
    order = get_object_or_404(Order, id=order_id, user=request.user)
    return render(request, 'app/payment_failed.html', {'order': order, 'cart_count': get_cart_count(request)})

@login_required
def user_confirm_receipt(request, order_id):
    """Khách hàng xác nhận đã nhận đủ hàng và hài lòng"""
    try:
        with transaction.atomic():
            order = Order.objects.select_for_update().get(id=order_id, user=request.user)

            # Chỉ cho phép xác nhận khi đơn đang ở trạng thái 'đã giao'
            if order.status != 'delivered':
                messages.error(request, 'Bạn chỉ có thể xác nhận khi đơn hàng đã được giao.')
                return redirect('order_history_detail', order_id=order.id)

            order.status = 'completed'
            
            # Nếu thanh toán COD, chuyển trạng thái tiền thành Đã thanh toán
            if order.payment_method == 'cod' and order.payment_status == 'pending':
                order.payment_status = 'paid'
                order.is_paid = True
                
            order.note = f"{order.note}\n[{timezone.now().strftime('%Y-%m-%d %H:%M')}] Khách hàng đã xác nhận nhận đủ hàng."
            order.save()

            messages.success(request, 'Cảm ơn bạn đã xác nhận. Đơn hàng đã hoàn tất!')

    except Order.DoesNotExist:
        messages.error(request, 'Không tìm thấy đơn hàng.')
    except Exception as e:
        messages.error(request, 'Đã xảy ra lỗi, vui lòng thử lại.')

    return redirect('order_history_detail', order_id=order_id)

@login_required
def user_request_return(request, order_id):
    """Khách hàng yêu cầu trả hàng/hoàn tiền"""
    order = get_object_or_404(Order, id=order_id, user=request.user)

    if order.status != 'delivered':
        messages.error(request, 'Bạn chỉ có thể yêu cầu trả hàng đối với đơn đã giao.')
        return redirect('order_history_detail', order_id=order.id)

    if request.method == 'POST':
        reason = request.POST.get('reason')
        description = request.POST.get('description', '').strip()
        proof_image = request.FILES.get('proof_image')

        try:
            with transaction.atomic():
                locked_order = Order.objects.select_for_update().get(id=order.id)
                
                # Double check
                if locked_order.status != 'delivered':
                    raise ValueError('Trạng thái đơn hàng không hợp lệ.')
                
                # Cập nhật trạng thái đơn hàng
                locked_order.status = 'return_requested'
                
                if locked_order.is_paid:
                    locked_order.payment_status = 'refunding'
                    
                locked_order.save()

                # Tạo phiếu yêu cầu hoàn trả
                ReturnRequest.objects.create(
                    order=locked_order,
                    reason=reason,
                    description=description,
                    proof_image=proof_image
                )

                messages.success(request, 'Đã gửi yêu cầu trả hàng/hoàn tiền. Hệ thống sẽ phản hồi trong 24h.')
                return redirect('order_history_detail', order_id=order.id)

        except ValueError as ve:
            messages.error(request, str(ve))
        except Exception as e:
            messages.error(request, 'Đã xảy ra lỗi hệ thống khi tạo yêu cầu.')

    return render(request, 'app/request_return.html', {'order': order, 'reasons': ReturnRequest.REASON_CHOICES})

@login_required
def user_report_not_received(request, order_id):
    """Khách hàng báo cáo chưa nhận được hàng dù hệ thống báo đã giao"""
    try:
        with transaction.atomic():
            locked_order = Order.objects.select_for_update().get(id=order_id, user=request.user)

            # Chỉ được báo cáo khi đơn đang ở trạng thái 'delivered'
            if locked_order.status != 'delivered':
                messages.error(request, 'Đơn hàng chưa được đánh dấu là đã giao, hoặc trạng thái không hợp lệ.')
                return redirect('order_history_detail', order_id=locked_order.id)

            # Cập nhật trạng thái sang không nhận được hàng
            locked_order.status = 'not_received'
            
            # Ghi chú lại thời gian khách báo cáo để Admin có căn cứ làm việc với shipper
            note_line = f"\n[{timezone.now().strftime('%Y-%m-%d %H:%M')}] Khách hàng báo cáo KHÔNG nhận được hàng."
            locked_order.note = locked_order.note + note_line if locked_order.note else note_line
            
            locked_order.save()

            messages.success(request, 'Đã ghi nhận yêu cầu. Cửa hàng sẽ liên hệ với đơn vị vận chuyển để kiểm tra và phản hồi cho bạn sớm nhất.')

    except Order.DoesNotExist:
        messages.error(request, 'Không tìm thấy đơn hàng.')
    except Exception as e:
        messages.error(request, 'Đã xảy ra lỗi hệ thống, vui lòng thử lại sau.')

    return redirect('order_history_detail', order_id=order_id)

# ─── Authentication ───────────────────────────────────────────────────────────
def login_view(request):
    if request.user.is_authenticated:
        return redirect('home')
        
    if request.method == 'POST':
        ip = get_client_ip(request) or 'unknown'
        rate_key = f"login_attempts:{ip}"
        
        if is_rate_limited(rate_key, limit=10, window_seconds=300):
            messages.error(request, 'Bạn đã thử đăng nhập quá nhiều lần. Vui lòng thử lại sau 5 phút.')
            return redirect('login')
            
        form = LoginForm(request, data=request.POST)
        
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            cache.delete(rate_key)
            messages.success(request, f'Chào mừng trở lại, <strong>{user.first_name or user.username}</strong>!')
            return redirect(request.GET.get('next', 'home'))
        else:
            # --- RÀO LẠI: KIỂM TRA TÀI KHOẢN CHƯA KÍCH HOẠT ---
            username_input = request.POST.get('username')
            password_input = request.POST.get('password')
            
            User = get_user_model()
            # Tìm user theo username, email hoặc số điện thoại (từ model UserProfile)
            user_obj = User.objects.filter(
                Q(username=username_input) | 
                Q(email=username_input) | 
                Q(profile__phone=username_input)
            ).first()

            # Nếu tìm thấy user VÀ nhập đúng mật khẩu
            if user_obj and user_obj.check_password(password_input):
                if not user_obj.is_active:
                    is_email = '@' in username_input
                    
                    if is_email:
                        # Trường hợp chưa xác thực Email
                        messages.warning(request, 'Tài khoản chưa được kích hoạt. Vui lòng kiểm tra hộp thư Email (kể cả mục Spam) để nhấp vào link xác thực.')
                        return redirect('login')
                    else:
                        # Trường hợp chưa xác thực Số điện thoại: Tạo OTP mới và chuyển hướng
                        otp_code = str(random.randint(100000, 999999))
                        cache.set(f"otp_{username_input}", otp_code, timeout=300) # Lưu 5 phút
                        
                        # Hiện OTP lên màn hình (mô phỏng SMS)
                        messages.warning(request, f'Tài khoản của bạn chưa xác thực. Mã OTP mới là: {otp_code}')
                        
                        # Lưu SĐT vào session và đẩy sang trang verify
                        request.session['verify_phone'] = username_input
                        return redirect('verify_otp')
            
            # Nếu sai tài khoản hoặc sai mật khẩu thực sự
            messages.error(request, 'Số điện thoại/Email hoặc mật khẩu không đúng.')
    else:
        form = LoginForm(request)
        
    return render(request, 'app/login.html', {'form': form})

def register_view(request):
    if request.user.is_authenticated:
        return redirect('home')
        
    if request.method == 'POST':
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save(commit=False)
            identifier = form.cleaned_data.get('identifier')
            
            # 1. Tự động sinh username ngẫu nhiên và duy nhất
            user.username = uuid.uuid4().hex[:30]
            
            # 2. Kiểm tra xem người dùng nhập Email hay Số điện thoại
            is_email = '@' in identifier if identifier else False
            
            if is_email:
                user.email = identifier
                user.is_active = False # Yêu cầu kích hoạt qua Email
            else:
                # Nếu là Số điện thoại, tạm thời cho phép kích hoạt luôn 
                user.is_active = False
                
            # Lưu user vào Database
            user.save()
            
            # 3. Tạo Profile và lưu số điện thoại nếu có
            profile = UserProfile.objects.create(user=user)
            if not is_email:
                profile.phone = identifier
                profile.save()
                
            # 4. Xử lý gửi Email kích hoạt (chỉ gửi nếu đăng ký bằng Email)
            if is_email:
                try:
                    current_site = get_current_site(request)
                    message = render_to_string('app/acc_active_email.html', {
                        'user': user,
                        'domain': current_site.domain,
                        'uid': urlsafe_base64_encode(force_bytes(user.pk)),
                        'token': default_token_generator.make_token(user),
                    })
                    
                    email = EmailMessage('Kích hoạt tài khoản TechZone của bạn', message, to=[user.email])
                    email.content_subtype = 'html'
                    email.send()
                    
                    messages.success(request, 'Đăng ký thành công! Vui lòng kiểm tra email để kích hoạt tài khoản trước khi đăng nhập.')
                except Exception:
                    # Ghi log lỗi gửi email ở đây nếu cần thiết
                    messages.warning(request, 'Tài khoản đã tạo nhưng có lỗi khi gửi email kích hoạt. Vui lòng liên hệ Admin.')
            else:
                otp_code = str(random.randint(100000, 999999))
                cache.set(f"otp_{identifier}", otp_code, timeout=300) # Lưu 5 phút
                
                # Hiển thị mã OTP lên màn hình thay vì gửi tin nhắn
                messages.info(request, f"Mã OTP mô phỏng của bạn là: {otp_code}") # Hiện lên UI
                
                # Lưu số điện thoại vào session để mang sang trang Xác thực
                request.session['verify_phone'] = identifier
                return redirect('verify_otp')
                
            return redirect('login') 
    else:
        form = RegisterForm()
        
    return render(request, 'app/register.html', {'form': form})


def activate(request, uidb64, token):
    User = get_user_model()
    try:
        uid = force_str(urlsafe_base64_decode(uidb64))
        user = User.objects.get(pk=uid)
    except(TypeError, ValueError, OverflowError, User.DoesNotExist):
        user = None
        
    if user is not None and default_token_generator.check_token(user, token):
        # 1. Mở khóa tài khoản user
        user.is_active = True
        user.save()
        
        # 2. Đánh dấu profile là đã xác thực email
        user.profile.is_email_verified = True
        user.profile.save()
        
        # 3. Đăng nhập và chuyển hướng
        login(request, user, backend='app.backends.EmailOrPhoneBackend')
        messages.success(request, 'Tài khoản đã được xác thực thành công!')
        return redirect('home')
    else:
        messages.error(request, 'Link xác thực không hợp lệ hoặc đã hết hạn!')
        return redirect('register')

def verify_otp(request):
    # Lấy số điện thoại từ session, nếu không có thì về trang đăng ký
    phone = request.session.get('verify_phone')
    if not phone:
        messages.error(request, 'Không tìm thấy phiên xác thực. Vui lòng đăng ký lại.')
        return redirect('register')

    if request.method == 'POST':
        otp_input = request.POST.get('otp')
        saved_otp = cache.get(f"otp_{phone}")

        if saved_otp and otp_input == saved_otp:
            # 1. Tìm user và kích hoạt
            profile = UserProfile.objects.filter(phone=phone).first()
            if profile:
                user = profile.user
                user.is_active = True
                user.save()
                
                # 2. Xóa Cache và Session để dọn dẹp
                cache.delete(f"otp_{phone}")
                del request.session['verify_phone']
                
                messages.success(request, 'Xác thực số điện thoại thành công! Bạn có thể đăng nhập ngay.')
                return redirect('login')
        else:
            messages.error(request, 'Mã OTP không chính xác hoặc đã hết hạn (5 phút).')

    return render(request, 'app/verify_otp.html', {'phone': phone})


def logout_view(request):
    logout(request)
    messages.info(request, 'Bạn đã đăng xuất thành công.')
    return redirect('home')

# ─── Profile ──────────────────────────────────────────────────────────────────
@login_required
def profile_view(request):
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    orders = request.user.orders.prefetch_related('items').all()
    active_tab = request.GET.get('tab', 'info')

    profile_form = ProfileForm(instance=profile, initial={
        'first_name': request.user.first_name,
        'email': request.user.email,
    })
    password_form = PasswordChangeForm()

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'update_profile':
            active_tab = 'info'
            profile_form = ProfileForm(request.POST, request.FILES, instance=profile, initial={
                'first_name': request.user.first_name,
                'email': request.user.email,
            })
            if profile_form.is_valid():
                request.user.first_name = request.POST.get('first_name', '')
                request.user.email = request.POST.get('email', '')
                request.user.save()
                profile_form.save()
                messages.success(request, 'Cập nhật thông tin thành công!')
                return redirect(f"{reverse_lazy('profile')}?tab=info")

        elif action == 'change_password':
            active_tab = 'password'
            password_form = PasswordChangeForm(request.POST)
            if password_form.is_valid():
                old_pw = password_form.cleaned_data['old_password']
                new_pw1 = password_form.cleaned_data['new_password1']
                new_pw2 = password_form.cleaned_data['new_password2']
                if not request.user.check_password(old_pw):
                    messages.error(request, 'Mật khẩu hiện tại không đúng.')
                elif new_pw1 != new_pw2:
                    messages.error(request, 'Mật khẩu mới không khớp.')
                elif len(new_pw1) < 8:
                    messages.error(request, 'Mật khẩu phải có ít nhất 8 ký tự.')
                else:
                    request.user.set_password(new_pw1)
                    request.user.save()
                    update_session_auth_hash(request, request.user)
                    messages.success(request, 'Đổi mật khẩu thành công!')
                    return redirect(f"{reverse_lazy('profile')}?tab=password")

    context = {
        'profile': profile,
        'orders': orders,
        'profile_form': profile_form,
        'password_form': password_form,
        'active_tab': active_tab,
        'cart_count': get_cart_count(request),
    }
    return render(request, 'app/profile.html', context)

@login_required
def order_history_detail(request, order_id):
    order = get_object_or_404(
        Order.objects.prefetch_related('items__product'),
        id=order_id,
        user=request.user,
    )
    context = {
        'order': order,
        'cart_count': get_cart_count(request),
    }
    return render(request, 'app/order_history_detail.html', context)


# ─── Product Management (CRUD) ────────────────────────────────────────────────
class StaffRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    def test_func(self):
        return self.request.user.is_staff

    def dispatch(self, request, *args, **kwargs):
        # Protect admin endpoints from brute-force/abusive requests.
        if request.method in ('POST', 'PUT', 'PATCH', 'DELETE'):
            ip = get_client_ip(request) or 'unknown'
            rate_key = f"manage_write:{request.user.id}:{ip}"
            if is_rate_limited(rate_key, limit=120, window_seconds=300):
                messages.error(request, 'Bạn thao tác quá nhanh. Vui lòng thử lại sau ít phút.')
                return redirect('admin_dashboard')
        return super().dispatch(request, *args, **kwargs)

    def handle_no_permission(self):
        messages.error(self.request, 'Bạn không có quyền truy cập khu vực quản trị.')
        return redirect('home')

class ProductListView(StaffRequiredMixin, ListView):
    model = Product
    template_name = 'app/manage/product_list.html'
    context_object_name = 'products'
    paginate_by = 10
    
    def get_queryset(self):
        queryset = Product.objects.select_related('category').all().order_by('-created_at')
        q = self.request.GET.get('q', '').strip()
        category = self.request.GET.get('category', '').strip()
        status = self.request.GET.get('status', '').strip()
        min_price = self.request.GET.get('min_price', '').strip()
        max_price = self.request.GET.get('max_price', '').strip()
        if q:
            queryset = queryset.filter(
                Q(name__icontains=q) |
                Q(brand__icontains=q) |
                Q(category__name__icontains=q)
            )
        if category:
            queryset = queryset.filter(category_id=category)
        if status == 'active':
            queryset = queryset.filter(is_active=True)
        elif status == 'inactive':
            queryset = queryset.filter(is_active=False)
        if min_price:
            try:
                queryset = queryset.filter(price__gte=float(min_price))
            except ValueError:
                pass
        if max_price:
            try:
                queryset = queryset.filter(price__lte=float(max_price))
            except ValueError:
                pass
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['cart_count'] = get_cart_count(self.request)
        context['search_query'] = self.request.GET.get('q', '').strip()
        context['selected_category'] = self.request.GET.get('category', '').strip()
        context['status_filter'] = self.request.GET.get('status', '').strip()
        context['min_price'] = self.request.GET.get('min_price', '').strip()
        context['max_price'] = self.request.GET.get('max_price', '').strip()
        context['categories'] = Category.objects.filter(parent__isnull=True).order_by('name')
        return context

class ProductCreateView(StaffRequiredMixin, CreateView):
    model = Product
    form_class = ProductForm
    template_name = 'app/manage/product_form.html'
    success_url = reverse_lazy('manage_product_list')

    def form_valid(self, form):
        messages.success(self.request, "Thêm sản phẩm thành công!")
        response = super().form_valid(form)
        log_admin_action(
            self.request,
            action='create',
            target_type='product',
            target_id=self.object.id,
            description=f"Tạo sản phẩm {self.object.name}",
            after_data=model_snapshot(
                self.object,
                ['category', 'name', 'brand', 'price', 'discount_price', 'stock', 'is_featured', 'is_active']
            ),
        )
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['cart_count'] = get_cart_count(self.request)
        context['title'] = 'Thêm sản phẩm mới'
        return context

class ProductUpdateView(StaffRequiredMixin, UpdateView):
    model = Product
    form_class = ProductForm
    template_name = 'app/manage/product_form.html'
    success_url = reverse_lazy('manage_product_list')

    def form_valid(self, form):
        old_data = model_snapshot(
            self.get_object(),
            ['category', 'name', 'brand', 'price', 'discount_price', 'stock', 'is_featured', 'is_active']
        )
        messages.success(self.request, "Cập nhật sản phẩm thành công!")
        response = super().form_valid(form)
        log_admin_action(
            self.request,
            action='update',
            target_type='product',
            target_id=self.object.id,
            description=f"Cập nhật sản phẩm {self.object.name}",
            before_data=old_data,
            after_data=model_snapshot(
                self.object,
                ['category', 'name', 'brand', 'price', 'discount_price', 'stock', 'is_featured', 'is_active']
            ),
        )
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['cart_count'] = get_cart_count(self.request)
        context['title'] = 'Chỉnh sửa sản phẩm'
        return context

class ProductDeleteView(StaffRequiredMixin, DeleteView):
    model = Product
    template_name = 'app/manage/product_confirm_delete.html'
    success_url = reverse_lazy('manage_product_list')

    def form_valid(self, form):
        obj = self.get_object()
        old_data = model_snapshot(
            obj,
            ['category', 'name', 'brand', 'price', 'discount_price', 'stock', 'is_featured', 'is_active']
        )
        log_admin_action(
            self.request,
            action='delete',
            target_type='product',
            target_id=obj.id,
            description=f"Xóa sản phẩm {obj.name}",
            before_data=old_data,
        )
        messages.success(self.request, "Xóa sản phẩm thành công!")
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['cart_count'] = get_cart_count(self.request)
        return context

class AdminDashboardView(StaffRequiredMixin, ListView):
    model = Product
    template_name = 'app/manage/dashboard.html'
    context_object_name = 'low_stock_products'
    paginate_by = 5

    def get_queryset(self):
        return Product.objects.filter(is_active=True, stock__lte=5).order_by('stock', 'name')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['cart_count'] = get_cart_count(self.request)
        context['product_count'] = Product.objects.count()
        context['category_count'] = Category.objects.count()
        context['user_count'] = User.objects.count()
        context['order_count'] = Order.objects.count()
        context['pending_orders'] = Order.objects.filter(status='pending').count()
        context['recent_orders'] = Order.objects.select_related('user').prefetch_related('items')[:5]
        context['order_status_stats'] = Order.objects.values('status').annotate(total=Count('id'))
        context['recent_logs'] = AdminActionLog.objects.select_related('admin_user')[:10]
        revenue_data = Order.objects.filter(payment_status='paid').aggregate(total=Sum('total_price'))        
        context['total_revenue'] = revenue_data['total'] or 0
        context['total_reviews'] = Review.objects.count()
        context['pending_returns'] = ReturnRequest.objects.filter(is_approved__isnull=True).count()
        return context

class CategoryListView(StaffRequiredMixin, ListView):
    model = Category
    template_name = 'app/manage/category_list.html'
    context_object_name = 'categories'
    paginate_by = 10

    def get_queryset(self):
        queryset = Category.objects.select_related('parent').annotate(product_total=Count('products')).order_by('name')
        q = self.request.GET.get('q', '').strip()
        kind = self.request.GET.get('kind', '').strip()
        if q:
            queryset = queryset.filter(Q(name__icontains=q) | Q(parent__name__icontains=q))
        if kind == 'parent':
            queryset = queryset.filter(parent__isnull=True)
        elif kind == 'child':
            queryset = queryset.filter(parent__isnull=False)
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['cart_count'] = get_cart_count(self.request)
        context['search_query'] = self.request.GET.get('q', '').strip()
        context['kind'] = self.request.GET.get('kind', '').strip()
        return context

class CategoryCreateView(StaffRequiredMixin, CreateView):
    model = Category
    form_class = CategoryForm
    template_name = 'app/manage/category_form.html'
    success_url = reverse_lazy('manage_category_list')

    def form_valid(self, form):
        messages.success(self.request, "Thêm danh mục thành công!")
        response = super().form_valid(form)
        log_admin_action(
            self.request,
            action='create',
            target_type='category',
            target_id=self.object.id,
            description=f"Tạo danh mục {self.object.name}",
            after_data=model_snapshot(self.object, ['name', 'parent', 'slug', 'icon']),
        )
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['cart_count'] = get_cart_count(self.request)
        context['title'] = 'Thêm danh mục mới'
        return context

class CategoryUpdateView(StaffRequiredMixin, UpdateView):
    model = Category
    form_class = CategoryForm
    template_name = 'app/manage/category_form.html'
    success_url = reverse_lazy('manage_category_list')

    def form_valid(self, form):
        old_data = model_snapshot(self.get_object(), ['name', 'parent', 'slug', 'icon'])
        messages.success(self.request, "Cập nhật danh mục thành công!")
        response = super().form_valid(form)
        log_admin_action(
            self.request,
            action='update',
            target_type='category',
            target_id=self.object.id,
            description=f"Cập nhật danh mục {self.object.name}",
            before_data=old_data,
            after_data=model_snapshot(self.object, ['name', 'parent', 'slug', 'icon']),
        )
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['cart_count'] = get_cart_count(self.request)
        context['title'] = 'Chỉnh sửa danh mục'
        return context

class CategoryDeleteView(StaffRequiredMixin, DeleteView):
    model = Category
    template_name = 'app/manage/category_confirm_delete.html'
    success_url = reverse_lazy('manage_category_list')

    def form_valid(self, form):
        obj = self.get_object()
        old_data = model_snapshot(obj, ['name', 'parent', 'slug', 'icon'])
        if obj.products.exists() or obj.subcategories.exists():
            messages.error(
                self.request,
                'Không thể xóa danh mục đang chứa sản phẩm hoặc danh mục phụ. Hãy di chuyển dữ liệu trước khi xóa.'
            )
            return redirect('manage_category_list')
        log_admin_action(
            self.request,
            action='delete',
            target_type='category',
            target_id=obj.id,
            description=f"Xóa danh mục {obj.name}",
            before_data=old_data,
        )
        messages.success(self.request, "Xóa danh mục thành công!")
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['cart_count'] = get_cart_count(self.request)
        return context

class AdminUserListView(StaffRequiredMixin, ListView):
    model = User
    template_name = 'app/manage/user_list.html'
    context_object_name = 'users'
    paginate_by = 10

    def get_queryset(self):
        queryset = User.objects.select_related('profile').all().order_by('-date_joined')
        q = self.request.GET.get('q', '').strip()
        if q:
            queryset = queryset.filter(
                Q(username__icontains=q) |
                Q(first_name__icontains=q) |
                Q(email__icontains=q) |
                Q(profile__phone__icontains=q)
            )
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['cart_count'] = get_cart_count(self.request)
        context['search_query'] = self.request.GET.get('q', '').strip()
        return context

class AdminUserCreateView(StaffRequiredMixin, CreateView):
    model = User
    form_class = AdminUserCreateForm
    template_name = 'app/manage/user_form.html'
    success_url = reverse_lazy('manage_user_list')

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f"Tạo tài khoản {self.object.username} thành công!")
        log_admin_action(
            self.request,
            action='create',
            target_type='user',
            target_id=self.object.id,
            description=f"Tạo mới tài khoản {self.object.username}",
            after_data=model_snapshot(self.object, ['username', 'email', 'is_staff'])
        )
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['cart_count'] = get_cart_count(self.request)
        context['title'] = "Thêm người dùng mới"
        return context

class AdminUserUpdateView(StaffRequiredMixin, UpdateView):
    model = User
    form_class = AdminUserForm
    template_name = 'app/manage/user_form.html'
    success_url = reverse_lazy('manage_user_list')

    def form_valid(self, form):
        old_data = model_snapshot(self.get_object(), ['first_name', 'email', 'is_active', 'is_staff'])
        messages.success(self.request, "Cập nhật tài khoản thành công!")
        response = super().form_valid(form)
        log_admin_action(
            self.request,
            action='update',
            target_type='user',
            target_id=self.object.id,
            description=f"Cập nhật tài khoản {self.object.username}",
            before_data=old_data,
            after_data=model_snapshot(self.object, ['first_name', 'email', 'is_active', 'is_staff']),
        )
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['cart_count'] = get_cart_count(self.request)
        context['title'] = f"Chỉnh sửa tài khoản: {self.object.username}"
        return context

class AdminUserDeleteView(StaffRequiredMixin, DeleteView):
    model = User
    template_name = 'app/manage/user_confirm_delete.html'
    success_url = reverse_lazy('manage_user_list')

    def form_valid(self, form):
        obj = self.get_object()
        old_data = model_snapshot(obj, ['username', 'first_name', 'email', 'is_active', 'is_staff'])
        if obj.id == self.request.user.id:
            messages.error(self.request, "Bạn không thể tự xóa chính mình.")
            return redirect('manage_user_list')
        log_admin_action(
            self.request,
            action='delete',
            target_type='user',
            target_id=obj.id,
            description=f"Xóa tài khoản {obj.username}",
            before_data=old_data,
        )
        messages.success(self.request, "Xóa tài khoản thành công!")
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['cart_count'] = get_cart_count(self.request)
        return context

class AdminOrderListView(StaffRequiredMixin, ListView):
    model = Order
    template_name = 'app/manage/order_list.html'
    context_object_name = 'orders'
    paginate_by = 10

    def get_queryset(self):
        queryset = Order.objects.select_related('user').all().order_by('-created_at')
        q = self.request.GET.get('q', '').strip()
        status = self.request.GET.get('status', '').strip()
        payment_status = self.request.GET.get('payment_status', '').strip()
        payment_method = self.request.GET.get('payment_method', '').strip()
        min_total = self.request.GET.get('min_total', '').strip()
        max_total = self.request.GET.get('max_total', '').strip()
        if q:
            queryset = queryset.filter(
                Q(id__icontains=q) |
                Q(user__username__icontains=q) |
                Q(fullname__icontains=q) |
                Q(phone__icontains=q)
            )
        if status:
            queryset = queryset.filter(status=status)
        if payment_status:
            queryset = queryset.filter(payment_status=payment_status)
        if payment_method:
            queryset = queryset.filter(payment_method=payment_method)
        if min_total:
            try:
                queryset = queryset.filter(total_price__gte=float(min_total))
            except ValueError:
                pass
        if max_total:
            try:
                queryset = queryset.filter(total_price__lte=float(max_total))
            except ValueError:
                pass
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['cart_count'] = get_cart_count(self.request)
        context['search_query'] = self.request.GET.get('q', '').strip()
        context['status_filter'] = self.request.GET.get('status', '').strip()
        context['payment_status_filter'] = self.request.GET.get('payment_status', '').strip()
        context['payment_method_filter'] = self.request.GET.get('payment_method', '').strip()
        context['min_total'] = self.request.GET.get('min_total', '').strip()
        context['max_total'] = self.request.GET.get('max_total', '').strip()
        context['status_choices'] = Order.STATUS_CHOICES
        context['payment_status_choices'] = Order.PAYMENT_STATUS_CHOICES
        context['payment_method_choices'] = Order.PAYMENT_CHOICES
        return context

class AdminOrderUpdateView(StaffRequiredMixin, UpdateView):
    model = Order
    form_class = OrderAdminForm
    template_name = 'app/manage/order_form.html'
    success_url = reverse_lazy('manage_order_list')

    def form_valid(self, form):
        old_data = model_snapshot(self.get_object(), ['status', 'payment_status', 'is_paid', 'note'])
        
        if old_data and old_data['status'] != 'cancelled' and form.cleaned_data['status'] == 'cancelled':
            for order_item in self.object.items.all():
                if order_item.product:
                    if self.object.is_paid:
                        # Nếu đơn ĐÃ THANH TOÁN: Lúc này `stock` thực tế đã bị trừ (qua IPN/Return) -> Cộng lại `stock`
                        order_item.product.stock += order_item.quantity
                    else:
                        # Nếu đơn CHƯA THANH TOÁN (COD, Pending): Mới chỉ bị giam `reserved_stock` -> Nhả `reserved_stock`
                        order_item.product.reserved_stock -= order_item.quantity
                    order_item.product.save()

        messages.success(self.request, f"Cập nhật đơn hàng #{self.object.id} thành công!")
        response = super().form_valid(form)
        log_admin_action(
            self.request,
            action='update',
            target_type='order',
            target_id=self.object.id,
            description=f"Cập nhật đơn hàng #{self.object.id}",
            before_data=old_data,
            after_data=model_snapshot(self.object, ['status', 'payment_status', 'is_paid', 'note']),
        )
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['cart_count'] = get_cart_count(self.request)
        context['title'] = f"Cập nhật đơn hàng #{self.object.id}"
        context['order_items'] = self.object.items.all()
        return context

class AdminActionLogListView(StaffRequiredMixin, ListView):
    model = AdminActionLog
    template_name = 'app/manage/log_list.html'
    context_object_name = 'logs'
    paginate_by = 15

    def get_queryset(self):
        queryset = AdminActionLog.objects.select_related('admin_user').all()
        q = self.request.GET.get('q', '').strip()
        action = self.request.GET.get('action', '').strip()
        if q:
            queryset = queryset.filter(
                Q(admin_user__username__icontains=q) |
                Q(description__icontains=q) |
                Q(target_type__icontains=q) |
                Q(target_id__icontains=q)
            )
        if action:
            queryset = queryset.filter(action=action)
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['search_query'] = self.request.GET.get('q', '').strip()
        context['action_filter'] = self.request.GET.get('action', '').strip()
        context['action_choices'] = [('create', 'Tạo'), ('update', 'Cập nhật'), ('delete', 'Xóa')]
        context['cart_count'] = get_cart_count(self.request)
        return context

class AdminReviewListView(StaffRequiredMixin, ListView):
    model = Review
    template_name = 'app/manage/review_list.html'
    context_object_name = 'reviews'
    paginate_by = 10

    def get_queryset(self):
        return Review.objects.select_related('user', 'product').all().order_by('-created_at')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['cart_count'] = get_cart_count(self.request)
        return context

class AdminReviewUpdateView(StaffRequiredMixin, UpdateView):
    model = Review
    form_class = AdminReviewForm
    template_name = 'app/manage/review_form.html'
    success_url = reverse_lazy('manage_review_list')

    def form_valid(self, form):
        messages.success(self.request, "Cập nhật đánh giá thành công!")
        # Bạn có thể gọi hàm log_admin_action ở đây giống như làm với Product/Order
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['cart_count'] = get_cart_count(self.request)
        context['title'] = "Kiểm duyệt & Phản hồi Đánh giá"
        return context

# --- QUẢN LÝ TRẢ HÀNG (RETURN REQUESTS) ---
class AdminReturnListView(StaffRequiredMixin, ListView):
    model = ReturnRequest
    template_name = 'app/manage/return_list.html'
    context_object_name = 'returns'
    paginate_by = 10

    def get_queryset(self):
        return ReturnRequest.objects.select_related('order__user').all().order_by('-created_at')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['cart_count'] = get_cart_count(self.request)
        return context

class AdminReturnUpdateView(StaffRequiredMixin, UpdateView):
    model = ReturnRequest
    form_class = AdminReturnRequestForm
    template_name = 'app/manage/return_form.html'
    success_url = reverse_lazy('manage_return_list')

    def form_valid(self, form):
        # Sử dụng transaction và select_for_update để khóa Order, tránh lỗi Race Condition
        with transaction.atomic():
            # Lưu trạng thái của form ReturnRequest trước
            response = super().form_valid(form)
            
            # Lấy Order và khóa dòng dữ liệu lại
            order = Order.objects.select_for_update().get(id=self.object.order.id)
            
            # --- TRƯỜNG HỢP 1: ADMIN ĐỒNG Ý TRẢ HÀNG & HOÀN TIỀN ---
            if self.object.is_approved is True:
                # 1. Cập nhật trạng thái vòng đời
                order.status = 'returned'
                
                # 2. Xử lý Dòng Tiền (Cập nhật Payment Status)
                if order.is_paid or order.payment_status in ['paid', 'refunding']:
                    order.payment_status = 'refunded' # Đóng luồng: Đã hoàn tiền
                    order.is_paid = False             # Đánh dấu hệ thống không còn giữ tiền của đơn này nữa
                
                # 3. Xử lý Dòng Hàng (Rollback Kho) - Rất quan trọng
                # Hàng trả về phải được cộng lại vào kho vật lý (stock)
                for item in order.items.all():
                    if item.product:
                        item.product.stock += item.quantity
                        item.product.save()

                order.note = f"{order.note}\n[{timezone.now().strftime('%Y-%m-%d %H:%M')}] [Hệ thống] Đã DUYỆT trả hàng. Hệ thống đã cập nhật trạng thái Hoàn tiền và Nhập lại kho."
                order.save()
                messages.success(self.request, "Đã duyệt trả hàng thành công! Đã hoàn tiền và cộng lại tồn kho.")
            
            # --- TRƯỜNG HỢP 2: ADMIN TỪ CHỐI TRẢ HÀNG ---
            elif self.object.is_approved is False:
                # 1. Trả lại trạng thái Đã giao
                order.status = 'delivered'
                
                # 2. Khôi phục lại trạng thái tiền (Vì khách vẫn giữ hàng)
                order.payment_status = 'paid'
                order.is_paid = True 
                
                order.note = f"{order.note}\n[{timezone.now().strftime('%Y-%m-%d %H:%M')}] [Hệ thống] Đã TỪ CHỐI yêu cầu trả hàng. Đơn hàng quay về trạng thái Đã giao."
                order.save()
                messages.warning(self.request, "Đã TỪ CHỐI yêu cầu trả hàng. Trạng thái đơn hàng và thanh toán đã được khôi phục.")
                
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['cart_count'] = get_cart_count(self.request)
        context['title'] = f"Xử lý Trả hàng - Đơn #{self.object.order.id}"
        return context

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['cart_count'] = get_cart_count(self.request)
        context['title'] = f"Xử lý Trả hàng - Đơn #{self.object.order.id}"
        return context
        
def policies_view(request):
    return render(request, 'app/policies.html', {
        'cart_count': get_cart_count(request)
    })