from django import forms
from django.utils.text import slugify

from ..models import Status


def status_code_from_name(name):
    return slugify(name)[:30].rstrip("-")


class StatusForm(forms.ModelForm):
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
        model = Status
        fields = ("name",)
        widgets = {
            "name": forms.TextInput(
                attrs={"autocomplete": "off", "placeholder": "Ex.: Em análise"}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["name"].label = "Nome do status"
        self.fields["name"].widget.attrs["class"] = "form-control"
        self.fields["user_log"].widget.attrs["class"] = "form-control"

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        is_new = self.instance._state.adding
        duplicates = Status.objects.filter(name__iexact=name)
        if not is_new:
            duplicates = duplicates.exclude(pk=self.instance.pk)
        if duplicates.exists():
            raise forms.ValidationError("Já existe um status com esse nome.")

        if is_new:
            code = status_code_from_name(name)
            if not code:
                raise forms.ValidationError(
                    "Informe um nome que possa gerar um código para o status."
                )
            if Status.objects.filter(code=code).exists():
                raise forms.ValidationError(
                    "Já existe um status com o código gerado para esse nome."
                )
        return name

    def save(self, commit=True):
        status = super().save(commit=False)
        if status._state.adding:
            status.code = status_code_from_name(self.cleaned_data["name"])
        if commit:
            status.save()
        return status


class StatusFilterForm(forms.Form):
    query = forms.CharField(
        required=False,
        label="Nome ou código",
        widget=forms.TextInput(attrs={"placeholder": "Buscar status"}),
    )
    created_from = forms.DateField(
        required=False,
        label="Criado a partir de",
        widget=forms.DateInput(attrs={"type": "date"}),
    )
    created_to = forms.DateField(
        required=False,
        label="Criado até",
        widget=forms.DateInput(attrs={"type": "date"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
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
