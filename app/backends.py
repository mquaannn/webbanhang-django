from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.models import User
from app.models import UserProfile

class EmailOrPhoneBackend(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        login_id = username or kwargs.get('username')
        if not login_id:
            return None
            
        user = None

        # 1. Kiểm tra Email
        if '@' in login_id:
            user = User.objects.filter(email=login_id).first()
        
        # 2. Kiểm tra Số điện thoại
        if not user:
            profile = UserProfile.objects.filter(phone=login_id).first()
            if profile:
                user = profile.user
                
        # Trả về None nếu không tìm thấy
        if not user:
            return None

        # Kiểm tra mật khẩu
        if user.check_password(password) and self.user_can_authenticate(user):
            return user
            
        return None