from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.models import User
from django.db.models import Q
from app.models import UserProfile

class EmailOrPhoneBackend(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        if username is None:
            username = kwargs.get('username')
            
        user = User.objects.filter(email=username).first()
        
        # Check if username is a phone number in UserProfile
        if not user:
            profile = UserProfile.objects.filter(phone=username).first()
            if profile:
                user = profile.user
                
        # Fallback to standard username just in case (e.g. for admin)
        if not user:
            user = User.objects.filter(username=username).first()
            
        if not user:
            return None

        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None
