from .models import Category
from .views import get_cart_count

def app_context(request):
    return {
        'all_categories': Category.objects.filter(parent__isnull=True),
        'global_cart_count': get_cart_count(request)
    }
