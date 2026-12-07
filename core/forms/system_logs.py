from django import forms


class SystemLogFilterForm(forms.Form):
    actor_id = forms.CharField(
        required=False,
        label="Usuário",
        widget=forms.TextInput(attrs={"placeholder": "Nome ou ID do usuário"}),
    )
    system_log = forms.CharField(
        required=False,
        label="Log do sistema",
        widget=forms.TextInput(attrs={"placeholder": "Buscar ação"}),
    )
    user_log = forms.CharField(
        required=False,
        label="Log do usuário",
        widget=forms.TextInput(attrs={"placeholder": "Buscar observação"}),
    )
    created_from = forms.DateField(
        required=False,
        label="Data inicial",
        widget=forms.DateInput(attrs={"type": "date"}),
    )
    created_to = forms.DateField(
        required=False,
        label="Data final",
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
