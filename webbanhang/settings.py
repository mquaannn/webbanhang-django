import os
from dotenv import load_dotenv

load_dotenv()

DJANGO_ENV = os.getenv('DJANGO_ENV', 'development').lower()
ALLOWED_HOSTS = ['192.168.1.174', 'localhost', '127.0.0.1']

if DJANGO_ENV in ('prod', 'production'):
    from .prod_settings import *  # noqa
else:
    from .dev_settings import *  # noqa

AUTHENTICATION_BACKENDS = [
    'app.backends.EmailOrPhoneBackend',          
    'django.contrib.auth.backends.ModelBackend',
]
