from django import forms
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth.password_validation import validate_password

from ..models import Company, User


class ProfileForm(forms.ModelForm):
    role = forms.ChoiceField(
        required=True,
        label="Nível de acesso",
    )
    user_log = forms.CharField(
        required=False,
        max_length=1000,
        label="Motivo / observação do usuário",
        widget=forms.Textarea(
            attrs={
                "rows": 3,
                "placeholder": "Opcional: explique o motivo desta alteração.",
            }
        ),
    )

    class Meta:
        model = User
        fields = (
            "username",
            "first_name",
            "last_name",
            "email",
            "profile_photo",
            "role",
        )
        labels = {
            "username": "Nome de usuário",
            "first_name": "Nome",
            "last_name": "Sobrenome",
            "email": "E-mail",
            "profile_photo": "Foto de perfil",
        }
        help_texts = {
            "username": "",
            "profile_photo": "JPG, PNG ou WebP; até 5 MB e 4096 × 4096 pixels.",
        }
        widgets = {
            "username": forms.TextInput(attrs={"autocomplete": "username"}),
            "first_name": forms.TextInput(attrs={"autocomplete": "given-name"}),
            "last_name": forms.TextInput(attrs={"autocomplete": "family-name"}),
            "email": forms.EmailInput(attrs={"autocomplete": "email"}),
            "profile_photo": forms.ClearableFileInput(
                attrs={"accept": "image/jpeg,image/png,image/webp"}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"
        if self.instance.role == User.Role.ADMIN:
            self.fields["role"].choices = (
                (User.Role.ADMIN, User.Role.ADMIN.label),
                (User.Role.ANALYST, User.Role.ANALYST.label),
            )
            self.fields["role"].initial = self.instance.role
            self.fields["role"].help_text = (
                "Você pode manter ou rebaixar seu nível para Analista."
            )
        else:
            self.fields.pop("role")


class UserPasswordChangeForm(PasswordChangeForm):
    user_log = forms.CharField(
        required=False,
        max_length=1000,
        label="Motivo / observação do usuário",
        widget=forms.Textarea(
            attrs={
                "rows": 3,
                "placeholder": "Opcional: explique o motivo desta alteração.",
            }
        ),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["old_password"].widget.attrs.pop("autofocus", None)
        self.fields["old_password"].label = "Senha atual"
        self.fields["new_password1"].label = "Nova senha"
        self.fields["new_password2"].label = "Confirme a nova senha"
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"


class UserManagementFormMixin:
    def __init__(self, *args, **kwargs):
        fixed_company = kwargs.pop("fixed_company", None)
        can_promote_analyst = kwargs.pop("can_promote_analyst", False)
        super().__init__(*args, **kwargs)
        self.fields["company"].required = True
        if fixed_company:
            self.fields["company"].queryset = Company.objects.filter(
                pk=fixed_company.pk
            )
            self.fields["company"].initial = fixed_company
            self.fields["company"].disabled = True
        role_choices = [(User.Role.ANALYST, User.Role.ANALYST.label)]
        if (
            self.instance._state.adding
            or can_promote_analyst
            or self.instance.role == User.Role.ADMIN
        ):
            role_choices.insert(0, (User.Role.ADMIN, User.Role.ADMIN.label))
        self.fields["role"].choices = role_choices
        self.fields["role"].initial = self.instance.role or User.Role.ANALYST
        self.fields["profile_photo"].help_text = (
            "JPG, PNG ou WebP; até 5 MB e 4096 × 4096 pixels."
        )
        self.fields["profile_photo"].widget.attrs.update(
            {"accept": "image/jpeg,image/png,image/webp"}
        )
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"

    def _validate_new_password(self, password):
        for field_name in ("username", "first_name", "last_name", "email"):
            if field_name in self.cleaned_data:
                setattr(self.instance, field_name, self.cleaned_data[field_name])
        try:
            validate_password(password, user=self.instance)
        except forms.ValidationError as error:
            self.add_error("password1", error)

    def _apply_access_defaults(self, user):
        user.is_staff = False
        user.is_superuser = False


class UserCreateForm(UserManagementFormMixin, forms.ModelForm):
    user_log = forms.CharField(
        required=False,
        max_length=1000,
        label="Motivo / observação do usuário",
        widget=forms.Textarea(
            attrs={
                "rows": 3,
                "placeholder": "Opcional: explique o motivo desta alteração.",
            }
        ),
    )
    password1 = forms.CharField(
        label="Senha inicial",
        widget=forms.PasswordInput(
            attrs={"autocomplete": "new-password"},
        ),
    )
    password2 = forms.CharField(
        label="Confirme a senha inicial",
        widget=forms.PasswordInput(
            attrs={"autocomplete": "new-password"},
        ),
    )

    class Meta:
        model = User
        fields = (
            "username",
            "first_name",
            "last_name",
            "email",
            "company",
            "role",
            "status",
            "profile_photo",
        )
        labels = {
            "username": "Nome de usuário",
            "first_name": "Nome",
            "last_name": "Sobrenome",
            "email": "E-mail",
            "company": "Empresa",
            "role": "Nível de acesso",
            "status": "Status",
            "profile_photo": "Foto de perfil",
        }
        widgets = {
            "username": forms.TextInput(attrs={"autocomplete": "username"}),
            "first_name": forms.TextInput(attrs={"autocomplete": "given-name"}),
            "last_name": forms.TextInput(attrs={"autocomplete": "family-name"}),
            "email": forms.EmailInput(attrs={"autocomplete": "email"}),
            "profile_photo": forms.ClearableFileInput(),
        }

    def clean(self):
        cleaned_data = super().clean()
        password1 = cleaned_data.get("password1")
        password2 = cleaned_data.get("password2")
        if password1 and password2 and password1 != password2:
            self.add_error("password2", "As senhas informadas não coincidem.")
        if password1:
            self._validate_new_password(password1)
        return cleaned_data

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password1"])
        user.must_change_password = True
        self._apply_access_defaults(user)
        if commit:
            user.save()
            self.save_m2m()
        return user


class UserUpdateForm(UserManagementFormMixin, forms.ModelForm):
    user_log = forms.CharField(
        required=False,
        max_length=1000,
        label="Motivo / observação do usuário",
        widget=forms.Textarea(
            attrs={
                "rows": 3,
                "placeholder": "Opcional: explique o motivo desta alteração.",
            }
        ),
    )
    password1 = forms.CharField(
        label="Nova senha temporária",
        required=False,
        widget=forms.PasswordInput(
            attrs={"autocomplete": "new-password"},
        ),
    )
    password2 = forms.CharField(
        label="Confirme a nova senha",
        required=False,
        widget=forms.PasswordInput(
            attrs={"autocomplete": "new-password"},
        ),
    )

    class Meta(UserCreateForm.Meta):
        model = User
        fields = UserCreateForm.Meta.fields

    def clean(self):
        cleaned_data = super().clean()
        password1 = cleaned_data.get("password1")
        password2 = cleaned_data.get("password2")
        if password1 or password2:
            if not password1:
                self.add_error("password1", "Informe a nova senha temporária.")
            if not password2:
                self.add_error("password2", "Confirme a nova senha temporária.")
            elif password1 != password2:
                self.add_error("password2", "As senhas informadas não coincidem.")
            if password1:
                self._validate_new_password(password1)
        return cleaned_data

    def save(self, commit=True):
        user = super().save(commit=False)
        if self.cleaned_data.get("password1"):
            user.set_password(self.cleaned_data["password1"])
            user.must_change_password = True
        self._apply_access_defaults(user)
        if commit:
            user.save()
            self.save_m2m()
        return user


class UserFilterForm(forms.Form):
    query = forms.CharField(
        required=False,
        label="Usuário ou nome",
        widget=forms.TextInput(attrs={"placeholder": "Buscar usuário"}),
    )
    company = forms.ModelChoiceField(
        required=False,
        label="Empresa",
        queryset=Company.objects.order_by("name"),
    )
    role = forms.ChoiceField(
        required=False,
        label="Nível de acesso",
        choices=(
            ("", "Todos os níveis"),
            (User.Role.ADMIN, User.Role.ADMIN.label),
            (User.Role.ANALYST, User.Role.ANALYST.label),
        ),
    )

    def __init__(self, *args, restrict_company=False, **kwargs):
        super().__init__(*args, **kwargs)
        if restrict_company:
            self.fields.pop("company")
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"
