from django import forms
from django.contrib.auth.forms import AuthenticationForm

from .lockout import is_locked_out


class LockoutAuthenticationForm(AuthenticationForm):
    def clean(self):
        username = self.data.get("username") or self.cleaned_data.get("username")
        if username and is_locked_out(username):
            raise forms.ValidationError(
                "Too many failed login attempts. Try again in 5 minutes."
            )
        return super().clean()
