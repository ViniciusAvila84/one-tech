from django import forms
from django.contrib.auth.forms import SetPasswordForm


class PasswordRecoveryRequestForm(forms.Form):
    identifier = forms.CharField(
        max_length=254,
        label="Usuário ou e-mail",
        widget=forms.TextInput(
            attrs={
                "autocomplete": "username",
                "placeholder": "Digite seu usuário ou e-mail",
            }
        ),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["identifier"].widget.attrs["class"] = "form-control"


class ResetPasswordForm(SetPasswordForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["new_password1"].label = "Nova senha"
        self.fields["new_password2"].label = "Confirme a nova senha"
        for field in self.fields.values():
            field.widget.attrs.update(
                {
                    "class": "form-control",
                    "autocomplete": "new-password",
                }
            )


class FirstLoginPasswordForm(SetPasswordForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["new_password1"].label = "Nova senha"
        self.fields["new_password2"].label = "Confirme a nova senha"
        for field in self.fields.values():
            field.widget.attrs.update(
                {
                    "class": "form-control",
                    "autocomplete": "new-password",
                }
            )
