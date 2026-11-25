from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _
import re



class CustomPasswordValidator:
    
   
    def validate(self, password, user=None):
        errors = []
       
        # Rule 1: at least 8 characters
        if len(password) < 8:
            errors.append(_("Password must be at least 8 characters long."))
       
        # Rule 2: at least one uppercase letter
        if not re.search(r'[A-Z]', password):
            errors.append(_("Password must contain at least one uppercase letter."))
       
        # Rule 3: at least one lowercase letter
        if not re.search(r'[a-z]', password):
            errors.append(_("Password must contain at least one lowercase letter."))
       
        # Rule 4: at least one number
        if not re.search(r'\d', password):
            errors.append(_("Password must contain at least one number."))
       
        # Rule 5: at least one special character
        if not re.search(r'[!@#$%^&*(),.?":{}|<>]', password):
            errors.append(_("Password must contain at least one special character (!@#$%^&* etc.)."))
       
        # Rule 6: must not contain the word 'password'
        if 'password' in password.lower():
            errors.append(_("Password cannot contain the word 'password'."))
       
        # Rule 7: must not contain the user's email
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