from django import forms
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth.password_validation import validate_password

from ..models import Company, Office, User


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
        fixed_office = kwargs.pop("fixed_office", None)
        can_promote_analyst = kwargs.pop("can_promote_analyst", False)
        can_manage_consultants = kwargs.pop("can_manage_consultants", False)
        super().__init__(*args, **kwargs)
        self.original_role = None if self.instance._state.adding else self.instance.role
        self.fields["office"].required = not can_manage_consultants
        self.fields["company"].queryset = Company.objects.select_related("office")
        self.fields["company"].help_text = (
            "Obrigatória somente para contato; deve pertencer ao escritório selecionado."
        )
        if fixed_office:
            self.fields["office"].queryset = Office.objects.filter(
                pk=fixed_office.pk
            )
            self.fields["office"].initial = fixed_office
            self.fields["office"].disabled = True
            self.fields["company"].queryset = self.fields["company"].queryset.filter(
                office=fixed_office
            )
        role_choices = [
            (User.Role.ANALYST, User.Role.ANALYST.label),
            (User.Role.MANAGER, User.Role.MANAGER.label),
            (User.Role.CONTACT, User.Role.CONTACT.label),
        ]
        if (
            self.instance._state.adding
            or can_promote_analyst
            or self.instance.role == User.Role.ADMIN
        ):
            role_choices.insert(0, (User.Role.ADMIN, User.Role.ADMIN.label))
        if can_manage_consultants:
            role_choices.append(
                (User.Role.CONSULTANT, User.Role.CONSULTANT.label)
            )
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
        user.is_staff = user.role == User.Role.CONSULTANT
        user.is_superuser = False

    def clean(self):
        cleaned_data = super().clean()
        role = cleaned_data.get("role")
        office = cleaned_data.get("office")
        company = cleaned_data.get("company")
        if (
            self.instance.pk
            and self.instance.team_memberships.exists()
            and (
                office != self.instance.office
                or role not in {User.Role.MANAGER, User.Role.ANALYST}
            )
        ):
            self.add_error(
                "role",
                "Remova o usuário das equipes antes de alterar seu escritório ou perfil.",
            )
        if role == User.Role.CONSULTANT and office:
            self.add_error(
                "office",
                "Consultores não podem ser vinculados a um escritório.",
            )
        elif role not in {User.Role.SUPER_ADMIN, User.Role.CONSULTANT} and not office:
            self.add_error("office", "Vincule o usuário a um escritório.")
        if role == User.Role.CONTACT:
            if not company:
                self.add_error("company", "Selecione a empresa do contato.")
            elif office and company.office_id != office.pk:
                self.add_error("company", "A empresa deve pertencer ao escritório do usuário.")
        elif role and company:
            self.add_error("company", "Somente contatos podem ser vinculados a uma empresa.")
        return cleaned_data


class ContactCompanyChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, company):
        return f"{company.name} — {company.office.name}"


class UserCreateForm(UserManagementFormMixin, forms.ModelForm):
    company = ContactCompanyChoiceField(
        queryset=Company.objects.none(), required=False, label="Empresa do contato"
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
    password1 = forms.CharField(
        label="Senha inicial",
        required=False,
        widget=forms.PasswordInput(
            attrs={"autocomplete": "new-password"},
        ),
    )
    password2 = forms.CharField(
        label="Confirme a senha inicial",
        required=False,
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
            "office",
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
            "office": "Escritório",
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
        if cleaned_data.get("role") == User.Role.CONTACT:
            if password1 or password2:
                self.add_error("password1", "Contatos ainda não podem ter senha de acesso.")
            return cleaned_data
        if not password1:
            self.add_error("password1", "Informe a senha inicial.")
        if not password2:
            self.add_error("password2", "Confirme a senha inicial.")
        if password1 and password2 and password1 != password2:
            self.add_error("password2", "As senhas informadas não coincidem.")
        if password1:
            self._validate_new_password(password1)
        return cleaned_data

    def save(self, commit=True):
        user = super().save(commit=False)
        if user.role == User.Role.CONTACT:
            user.set_unusable_password()
            user.must_change_password = False
        else:
            user.set_password(self.cleaned_data["password1"])
            user.must_change_password = True
        self._apply_access_defaults(user)
        if commit:
            user.save()
            self.save_m2m()
        return user


class UserUpdateForm(UserManagementFormMixin, forms.ModelForm):
    company = ContactCompanyChoiceField(
        queryset=Company.objects.none(), required=False, label="Empresa do contato"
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
        if cleaned_data.get("role") == User.Role.CONTACT:
            if password1 or password2:
                self.add_error("password1", "Contatos ainda não podem ter senha de acesso.")
            return cleaned_data
        if self.original_role == User.Role.CONTACT and not password1 and not password2:
            self.add_error("password1", "Informe uma senha temporária para liberar o acesso.")
            self.add_error("password2", "Confirme a nova senha temporária.")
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
        if user.role == User.Role.CONTACT:
            user.set_unusable_password()
            user.must_change_password = False
        elif self.cleaned_data.get("password1"):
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
    office = forms.ModelChoiceField(
        required=False,
        label="Escritório",
        queryset=Office.objects.order_by("name"),
    )
    role = forms.ChoiceField(
        required=False,
        label="Nível de acesso",
        choices=(
            ("", "Todos os níveis"),
            (User.Role.ADMIN, User.Role.ADMIN.label),
            (User.Role.ANALYST, User.Role.ANALYST.label),
            (User.Role.MANAGER, User.Role.MANAGER.label),
            (User.Role.CONTACT, User.Role.CONTACT.label),
        ),
    )

    def __init__(
        self,
        *args,
        restrict_office=False,
        allow_consultants=False,
        **kwargs,
    ):
        super().__init__(*args, **kwargs)
        if restrict_office:
            self.fields.pop("office")
        if allow_consultants:
            self.fields["role"].choices += (
                (User.Role.CONSULTANT, User.Role.CONSULTANT.label),
            )
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"
