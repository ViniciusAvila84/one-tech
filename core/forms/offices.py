from django import forms

from ..models import Office, Status, get_active_status_id


class OfficeForm(forms.ModelForm):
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
        model = Office
        fields = (
            "name",
            "status",
            "trade_name",
            "cnpj",
            "email",
            "phone",
            "postal_code",
            "street",
            "number",
            "complement",
            "neighborhood",
            "city",
            "state",
            "logo",
            "fiscal_enabled",
            "accounting_enabled",
            "personnel_enabled",
        )
        help_texts = {
            "logo": "JPG, PNG ou WebP; até 5 MB e 4096 × 4096 pixels.",
        }
        widgets = {
            "name": forms.TextInput(attrs={"autocomplete": "organization"}),
            "trade_name": forms.TextInput(attrs={"autocomplete": "organization"}),
            "cnpj": forms.TextInput(attrs={"inputmode": "numeric"}),
            "email": forms.EmailInput(attrs={"autocomplete": "email"}),
            "phone": forms.TextInput(attrs={"autocomplete": "tel"}),
            "postal_code": forms.TextInput(
                attrs={
                    "autocomplete": "postal-code",
                    "inputmode": "numeric",
                    "maxlength": "9",
                    "placeholder": "00000-000",
                }
            ),
            "street": forms.TextInput(attrs={"autocomplete": "address-line1"}),
            "number": forms.TextInput(),
            "complement": forms.TextInput(attrs={"autocomplete": "address-line2"}),
            "neighborhood": forms.TextInput(),
            "city": forms.TextInput(attrs={"autocomplete": "address-level2"}),
            "state": forms.TextInput(
                attrs={"autocomplete": "address-level1", "maxlength": "2"}
            ),
            "logo": forms.ClearableFileInput(
                attrs={"accept": "image/jpeg,image/png,image/webp"}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["name"].label = "Nome cadastrado"
        self.fields["status"].required = False
        self.fields["trade_name"].label = "Nome fantasia"
        self.fields["street"].label = "Logradouro"
        for field in self.fields.values():
            if not isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs["class"] = "form-control"
        self.fields["user_log"].widget.attrs["class"] = "form-control"

    def clean_status(self):
        return self.cleaned_data.get("status") or Status.objects.get(
            pk=get_active_status_id()
        )


class OfficeFilterForm(forms.Form):
    name = forms.CharField(
        required=False,
        label="Escritório",
        widget=forms.TextInput(attrs={"placeholder": "Buscar por nome"}),
    )
    city = forms.ChoiceField(required=False, label="Cidade")
    state = forms.ChoiceField(required=False, label="Estado")
    created_from = forms.DateField(
        required=False,
        label="Cadastrado a partir de",
        widget=forms.DateInput(attrs={"type": "date"}),
    )
    created_to = forms.DateField(
        required=False,
        label="Cadastrado até",
        widget=forms.DateInput(attrs={"type": "date"}),
    )
    ordering = forms.ChoiceField(
        required=False,
        label="Ordenar por",
        choices=(
            ("name", "Nome (A–Z)"),
            ("-name", "Nome (Z–A)"),
            ("city", "Cidade (A–Z)"),
            ("state", "Estado (A–Z)"),
            ("-created_at", "Mais recentes"),
            ("created_at", "Mais antigas"),
        ),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        cities = Office.objects.exclude(city="").order_by("city").values_list(
            "city", flat=True
        ).distinct()
        states = Office.objects.exclude(state="").order_by("state").values_list(
            "state", flat=True
        ).distinct()
        self.fields["city"].choices = [("", "Todas as cidades")] + [
            (city, city) for city in cities
        ]
        self.fields["state"].choices = [("", "Todos os estados")] + [
            (state, state) for state in states
        ]
        self.fields["ordering"].initial = "name"
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"

    def clean(self):
        cleaned_data = super().clean()
        created_from = cleaned_data.get("created_from")
        created_to = cleaned_data.get("created_to")
        if created_from and created_to and created_from > created_to:
            self.add_error(
                "created_to",
                "A data final deve ser igual ou posterior à data inicial.",
            )
        return cleaned_data
