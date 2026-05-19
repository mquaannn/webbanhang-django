"""
Compatibility settings module.
Use DJANGO_ENV=production for prod settings, default is development.
"""
import os


DJANGO_ENV = os.getenv('DJANGO_ENV', 'development').lower()

if DJANGO_ENV in ('prod', 'production'):
    from .prod_settings import *  # noqa
else:
    from .dev_settings import *  # noqa

