from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _
import re



class CustomPasswordValidator:
    
   
    def validate(self, password, user=None):
        errors = []
       
        # قانون 1: حداقل 8 کاراکتر
        if len(password) < 8:
            errors.append(_("Password must be at least 8 characters long."))
       
        # قانون 2: حداقل یک حرف بزرگ
        if not re.search(r'[A-Z]', password):
            errors.append(_("Password must contain at least one uppercase letter."))
       
        # قانون 3: حداقل یک حرف کوچک
        if not re.search(r'[a-z]', password):
            errors.append(_("Password must contain at least one lowercase letter."))
       
        # قانون 4: حداقل یک عدد
        if not re.search(r'\d', password):
            errors.append(_("Password must contain at least one number."))
       
        # قانون 5: حداقل یک کاراکتر ویژه
        if not re.search(r'[!@#$%^&*(),.?":{}|<>]', password):
            errors.append(_("Password must contain at least one special character (!@#$%^&* etc.)."))
       
        # قانون 6: نباید شامل کلمه password باشه
        if 'password' in password.lower():
            errors.append(_("Password cannot contain the word 'password'."))
       
        # قانون 7: نباید شامل ایمیل کاربر باشه
        if user and user.email and user.email.split('@')[0].lower() in password.lower():
            errors.append(_("Password cannot contain your email username."))
       
        if errors:
            raise ValidationError(errors)
   
    @classmethod
    def get_help_text(self):
        return _("""
            Your password must:
            • Be at least 8 characters long
            • Contain at least one uppercase letter (A-Z)
            • Contain at least one lowercase letter (a-z)
            • Contain at least one number (0-9)
            • Contain at least one special character (!@#$%^&* etc.)
            • Not contain the word 'password'
        """)