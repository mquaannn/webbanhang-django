from django import forms
from django.contrib.auth.models import User
from django.contrib.auth.forms import UserCreationForm, AuthenticationForm
from .models import UserProfile, Order, Product, Category, ReturnRequest, Review


class LoginForm(AuthenticationForm):
    username = forms.CharField(
        label='Số điện thoại hoặc Email',
        widget=forms.TextInput(attrs={
            'class': 'form-control form-control-lg',
            'placeholder': 'Số điện thoại hoặc Email',
            'id': 'id_username',
            'autocomplete': 'username',
        })
    )
    password = forms.CharField(
        label='Mật khẩu',
        widget=forms.PasswordInput(attrs={
            'class': 'form-control form-control-lg',
            'placeholder': 'Mật khẩu',
            'id': 'id_password',
            'autocomplete': 'current-password',
        })
    )


import re
import uuid
from django.contrib.auth.password_validation import validate_password

class RegisterForm(forms.ModelForm):
    first_name = forms.CharField(
        max_length=100, label='Họ và tên',
        widget=forms.TextInput(attrs={'class': 'form-control form-control-lg', 'placeholder': 'Họ và tên'})
    )
    identifier = forms.CharField(
        label='Số điện thoại hoặc Email',
        widget=forms.TextInput(attrs={'class': 'form-control form-control-lg', 'placeholder': 'Số điện thoại hoặc Email'})
    )
    password1 = forms.CharField(
        label='Mật khẩu',
        widget=forms.PasswordInput(attrs={'class': 'form-control form-control-lg', 'placeholder': 'Mật khẩu (tối thiểu 8 ký tự)'})
    )
    password2 = forms.CharField(
        label='Xác nhận mật khẩu',
        widget=forms.PasswordInput(attrs={'class': 'form-control form-control-lg', 'placeholder': 'Nhập lại mật khẩu'})
    )

    class Meta:
        model = User
        fields = ['first_name']

    def clean_identifier(self):
        identifier = self.cleaned_data.get('identifier', '').strip()
        if '@' in identifier:
            if User.objects.filter(email=identifier).exists():
                raise forms.ValidationError("Email này đã được sử dụng.")
            return identifier
        else:
            if not re.match(r'^\+?[\d\s\-]{9,15}$', identifier):
                raise forms.ValidationError("Vui lòng nhập Email hoặc Số điện thoại hợp lệ.")
            from .models import UserProfile
            if UserProfile.objects.filter(phone=identifier).exists():
                raise forms.ValidationError("Số điện thoại này đã được sử dụng.")
            return identifier

    def clean_password2(self):
        p1 = self.cleaned_data.get('password1')
        p2 = self.cleaned_data.get('password2')
        if p1 and p2 and p1 != p2:
            raise forms.ValidationError("Xác nhận mật khẩu không khớp.")
        if p2:
            validate_password(p2)
        return p2

    def save(self, commit=True):
        user = super().save(commit=False)
        identifier = self.cleaned_data.get('identifier')
        user.username = f"user_{uuid.uuid4().hex[:10]}"
        if '@' in identifier:
            user.email = identifier
        user.set_password(self.cleaned_data['password1'])
        if commit:
            user.save()
        return user


class ProfileForm(forms.ModelForm):
    first_name = forms.CharField(
        max_length=100, required=False, label='Họ và tên',
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Họ và tên'})
    )
    email = forms.EmailField(
        required=False, label='Email',
        widget=forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'Email'})
    )
    phone = forms.CharField(
        max_length=20, required=False, label='Số điện thoại',
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Số điện thoại'})
    )
    address = forms.CharField(
        required=False, label='Địa chỉ',
        widget=forms.Textarea(attrs={'class': 'form-control', 'placeholder': 'Địa chỉ', 'rows': 3})
    )
    city = forms.CharField(
        max_length=100, required=False, label='Thành phố',
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Thành phố'})
    )
    avatar = forms.ImageField(
        required=False, label='Ảnh đại diện',
        widget=forms.FileInput(attrs={'class': 'form-control'})
    )

    class Meta:
        model = UserProfile
        fields = ['phone', 'address', 'city', 'avatar']


class CheckoutForm(forms.ModelForm):
    fullname = forms.CharField(
        max_length=200, label='Họ và tên',
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Họ và tên đầy đủ'})
    )
    phone = forms.CharField(
        max_length=20, label='Số điện thoại',
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Số điện thoại'})
    )
    address = forms.CharField(
        label='Địa chỉ giao hàng',
        widget=forms.Textarea(attrs={'class': 'form-control', 'placeholder': 'Số nhà, tên đường, phường/xã', 'rows': 3})
    )
    city = forms.CharField(
        max_length=100, label='Thành phố',
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Hà Nội / TP. Hồ Chí Minh...'})
    )
    note = forms.CharField(
        required=False, label='Ghi chú',
        widget=forms.Textarea(attrs={'class': 'form-control', 'placeholder': 'Ghi chú thêm (tùy chọn)', 'rows': 3})
    )
    payment_method = forms.ChoiceField(
        choices=Order.PAYMENT_CHOICES,
        label='Phương thức thanh toán',
        widget=forms.RadioSelect(),
        initial='cod',
    )

    class Meta:
        model = Order
        fields = ['fullname', 'phone', 'address', 'city', 'note', 'payment_method']


class PasswordChangeForm(forms.Form):
    old_password = forms.CharField(
        label='Mật khẩu hiện tại',
        widget=forms.PasswordInput(attrs={'class': 'form-control', 'placeholder': 'Mật khẩu hiện tại'})
    )
    new_password1 = forms.CharField(
        label='Mật khẩu mới',
        widget=forms.PasswordInput(attrs={'class': 'form-control', 'placeholder': 'Mật khẩu mới'})
    )
    new_password2 = forms.CharField(
        label='Xác nhận mật khẩu mới',
        widget=forms.PasswordInput(attrs={'class': 'form-control', 'placeholder': 'Nhập lại mật khẩu mới'})
    )


class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = ['category', 'name', 'brand', 'image', 'image2', 'image3', 
                  'description', 'specs', 'price', 'discount_price', 
                  'stock', 'warranty', 'is_featured', 'is_active']
        widgets = {
            'category': forms.Select(attrs={'class': 'form-select'}),
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'brand': forms.TextInput(attrs={'class': 'form-control'}),
            'image': forms.FileInput(attrs={'class': 'form-control'}),
            'image2': forms.FileInput(attrs={'class': 'form-control'}),
            'image3': forms.FileInput(attrs={'class': 'form-control'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 4}),
            'specs': forms.Textarea(attrs={'class': 'form-control', 'rows': 4}),
            'price': forms.NumberInput(attrs={'class': 'form-control'}),
            'discount_price': forms.NumberInput(attrs={'class': 'form-control'}),
            'stock': forms.NumberInput(attrs={'class': 'form-control'}),
            'warranty': forms.TextInput(attrs={'class': 'form-control'}),
            'is_featured': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def clean(self):
        cleaned_data = super().clean()
        price = cleaned_data.get('price')
        discount_price = cleaned_data.get('discount_price')
        stock = cleaned_data.get('stock')

        if price is not None and price < 0:
            self.add_error('price', 'Giá sản phẩm phải lớn hơn hoặc bằng 0.')
        if discount_price is not None:
            if discount_price < 0:
                self.add_error('discount_price', 'Giá khuyến mãi phải lớn hơn hoặc bằng 0.')
            if price is not None and discount_price >= price:
                self.add_error('discount_price', 'Giá khuyến mãi phải nhỏ hơn giá gốc.')
        if stock is not None and stock < 0:
            self.add_error('stock', 'Tồn kho không được âm.')
        return cleaned_data


class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ['name', 'parent', 'image', 'description', 'icon']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'parent': forms.Select(attrs={'class': 'form-select'}),
            'image': forms.FileInput(attrs={'class': 'form-control'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 4}),
            'icon': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'bi-laptop'}),
        }

    def clean_parent(self):
        parent = self.cleaned_data.get('parent')
        if self.instance and self.instance.pk and parent and parent.pk == self.instance.pk:
            raise forms.ValidationError('Danh mục không thể là danh mục cha của chính nó.')
        return parent

    def clean(self):
        cleaned_data = super().clean()
        parent = cleaned_data.get('parent')
        instance = self.instance

        # Prevent circular parent chain.
        if instance and instance.pk and parent:
            cursor = parent
            while cursor:
                if cursor.pk == instance.pk:
                    self.add_error('parent', 'Cấu trúc danh mục bị lặp vòng.')
                    break
                cursor = cursor.parent
        return cleaned_data


class AdminUserForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ['first_name', 'email', 'is_active', 'is_staff']
        widgets = {
            'first_name': forms.TextInput(attrs={'class': 'form-control'}),
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'is_staff': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }


class AdminUserCreateForm(forms.ModelForm):
    phone = forms.CharField(
        max_length=20, label='Số điện thoại',
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Số điện thoại'})
    )
    password = forms.CharField(
        label='Mật khẩu',
        widget=forms.PasswordInput(attrs={'class': 'form-control', 'placeholder': 'Mật khẩu'})
    )

    class Meta:
        model = User
        fields = ['username', 'first_name', 'email', 'is_staff', 'is_active']
        widgets = {
            'username': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Tên đăng nhập'}),
            'first_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Họ và tên'}),
            'email': forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'Email'}),
            'is_staff': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password"])
        if commit:
            user.save()
            UserProfile.objects.create(user=user, phone=self.cleaned_data['phone'])
        return user


class OrderAdminForm(forms.ModelForm):
    class Meta:
        model = Order
        fields = ['status', 'payment_status', 'is_paid', 'note']
        widgets = {
            'status': forms.Select(attrs={'class': 'form-select'}),
            'payment_status': forms.Select(attrs={'class': 'form-select'}),
            'is_paid': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'note': forms.Textarea(attrs={'class': 'form-control', 'rows': 4}),
        }

    def clean(self):
        cleaned_data = super().clean()
        payment_status = cleaned_data.get('payment_status')
        is_paid = cleaned_data.get('is_paid')

        if is_paid and payment_status != 'paid':
            cleaned_data['payment_status'] = 'paid'
        elif not is_paid and payment_status == 'paid':
            cleaned_data['is_paid'] = True
        return cleaned_data

class AdminReviewForm(forms.ModelForm):
    class Meta:
        model = Review
        fields = ['is_visible', 'hidden_reason', 'admin_reply']
        widgets = {
            'hidden_reason': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'BẮT BUỘC: Nhập lý do nếu bạn ẩn đánh giá này'}),
            'admin_reply': forms.Textarea(attrs={'class': 'form-control', 'rows': 4, 'placeholder': 'Nhập phản hồi của cửa hàng...'}),
        }

    def clean(self):
        cleaned_data = super().clean()
        is_visible = cleaned_data.get('is_visible')
        hidden_reason = cleaned_data.get('hidden_reason')

        if is_visible is False and not hidden_reason:
            self.add_error(
                'hidden_reason', 
                'BẮT BUỘC: Bạn phải nhập lý do giải thích cho khách hàng khi quyết định ẩn đánh giá này!'
            )

        if is_visible is True and hidden_reason:
            cleaned_data['hidden_reason'] = ''

        return cleaned_data
class AdminReturnRequestForm(forms.ModelForm):
    is_approved = forms.ChoiceField(
        choices=[('', '--- Chờ xử lý ---'), ('True', 'Đồng ý hoàn trả'), ('False', 'Từ chối')],
        required=False,
        widget=forms.Select(attrs={'class': 'form-select'})
    )

    class Meta:
        model = ReturnRequest
        fields = ['is_approved']

    def clean_is_approved(self):
        val = self.cleaned_data.get('is_approved')
        if val == 'True': return True
        if val == 'False': return False
        return None

