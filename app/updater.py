# app/updater.py
from apscheduler.schedulers.background import BackgroundScheduler
from django.utils import timezone
from datetime import timedelta
from django.db import transaction
import logging

logger = logging.getLogger(__name__)

def cancel_abandoned_orders():
    from .models import Order
    
    cutoff_time = timezone.now() - timedelta(minutes=15)
    stale_orders = Order.objects.filter(
        status='pending',
        payment_status='pending',
        payment_method__in=['vnpay', 'paypal'],
        created_at__lt=cutoff_time
    )

    if not stale_orders.exists():
        return

    for order in stale_orders:
        try:
            with transaction.atomic():
                locked_order = Order.objects.select_for_update(nowait=True).get(id=order.id)
                if locked_order.payment_status == 'pending':
                    locked_order.status = 'cancelled'
                    locked_order.payment_status = 'failed'
                    locked_order.note += "\n[Hệ thống] Hủy do quá hạn thanh toán."
                    locked_order.save()

                    for item in locked_order.items.all():
                        if item.product:
                            item.product.reserved_stock -= item.quantity
                            item.product.save()
                    logger.info(f"Đã hủy đơn #{locked_order.id}")
        except Exception:
            pass

def start():
    scheduler = BackgroundScheduler()
    # Lên lịch chạy hàm cancel_abandoned_orders mỗi 5 phút
    scheduler.add_job(cancel_abandoned_orders, 'interval', minutes=5)
    scheduler.start()