from django import forms

from ..access import manageable_segments, visible_companies
from ..models import Company, Office, ServiceTeam, User


class ServiceTeamForm(forms.ModelForm):
    office = forms.ModelChoiceField(
        queryset=Office.objects.order_by("name"),
        label="Escritório",
    )
    members = forms.ModelMultipleChoiceField(
        queryset=User.objects.none(),
        required=False,
        label="Gestores e Analistas",
        widget=forms.CheckboxSelectMultiple,
    )
    companies = forms.ModelMultipleChoiceField(
        queryset=Company.objects.none(),
        required=False,
        label="Empresas atendidas",
        widget=forms.CheckboxSelectMultiple,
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
        model = ServiceTeam
        fields = ("office", "name", "segment")
        labels = {
            "name": "Nome da equipe",
            "segment": "Segmento",
        }
        widgets = {"name": forms.TextInput()}

    def __init__(self, *args, actor, fixed_office=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.actor = actor
        self.fixed_office = fixed_office
        allowed_segments = set(manageable_segments(actor))
        if actor.role == User.Role.MANAGER:
            self.fields["segment"].choices = [
                choice
                for choice in ServiceTeam.Segment.choices
                if choice[0] in allowed_segments
            ]
        if fixed_office is not None:
            self.fields["office"].queryset = Office.objects.filter(pk=fixed_office.pk)
            self.fields["office"].initial = fixed_office
            self.fields["office"].disabled = True

        selected_office = fixed_office
        if not self.instance._state.adding:
            selected_office = self.instance.office
            self.fields["office"].queryset = Office.objects.filter(
                pk=self.instance.office_id
            )
            self.fields["office"].initial = self.instance.office
            self.fields["office"].disabled = True
        elif self.is_bound and "office" in self.data:
            selected_office = self.fields["office"].queryset.filter(
                pk=self.data.get("office")
            ).first()
        self.fields["members"].queryset = User.objects.filter(
            role__in=(User.Role.MANAGER, User.Role.ANALYST)
        ).select_related("office").order_by("first_name", "last_name", "username")
        self.fields["companies"].queryset = Company.objects.order_by("name")
        if actor.role == User.Role.MANAGER:
            self.fields["companies"].queryset = visible_companies(actor).order_by(
                "name"
            )
        if selected_office is not None:
            self.fields["members"].queryset = self.fields["members"].queryset.filter(
                office=selected_office
            )
            self.fields["companies"].queryset = self.fields["companies"].queryset.filter(
                office=selected_office
            )
            if not self.instance._state.adding:
                self.fields["members"].initial = self.instance.members.all()
                self.fields["companies"].initial = self.instance.companies.all()
            elif actor.role == User.Role.MANAGER:
                self.fields["members"].initial = [actor.pk]

        for field in self.fields.values():
            if not isinstance(field.widget, forms.CheckboxSelectMultiple):
                field.widget.attrs["class"] = "form-control"

    def clean(self):
        cleaned_data = super().clean()
        office = cleaned_data.get("office")
        segment = cleaned_data.get("segment")
        members = cleaned_data.get("members")
        companies = cleaned_data.get("companies")

        if office:
            if members and members.exclude(office=office).exists():
                self.add_error("members", "Todos os integrantes devem pertencer ao escritório.")
            if companies and companies.exclude(office=office).exists():
                self.add_error("companies", "Todas as empresas devem pertencer ao escritório.")
        if self.actor.role == User.Role.MANAGER:
            allowed_segments = set(manageable_segments(self.actor))
            if segment not in allowed_segments:
                self.add_error("segment", "Você só pode gerenciar equipes dos seus segmentos.")
            if members is not None and not members.filter(pk=self.actor.pk).exists():
                self.add_error(
                    "members",
                    "O Gestor deve permanecer integrante das equipes que administra.",
                )
        return cleaned_data

    def save(self, commit=True):
        team = super().save(commit=False)
        if self.fixed_office is not None:
            team.office = self.fixed_office
        if commit:
            team.save()
            team.members.set(self.cleaned_data["members"])
            team.companies.set(self.cleaned_data["companies"])
            self.save_m2m()
        return team
