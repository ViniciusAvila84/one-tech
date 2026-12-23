import uuid

from django.core.exceptions import ValidationError
from django.db import models


class ServiceTeam(models.Model):
    class Segment(models.TextChoices):
        FISCAL = "fiscal", "Fiscal"
        ACCOUNTING = "accounting", "Contábil"
        PERSONNEL = "personnel", "Pessoal"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    office = models.ForeignKey(
        "Office",
        on_delete=models.PROTECT,
        related_name="service_teams",
        verbose_name="escritório",
    )
    name = models.CharField("nome da equipe", max_length=100)
    segment = models.CharField(
        "segmento", max_length=20, choices=Segment.choices
    )
    members = models.ManyToManyField(
        "User",
        through="ServiceTeamMembership",
        related_name="service_teams",
        verbose_name="integrantes",
    )
    companies = models.ManyToManyField(
        "Company",
        through="ServiceTeamCompany",
        related_name="service_teams",
        verbose_name="empresas clientes",
    )
    created_at = models.DateTimeField("criada em", auto_now_add=True)
    updated_at = models.DateTimeField("atualizada em", auto_now=True)

    class Meta:
        ordering = ("office__name", "segment", "name", "id")
        constraints = (
            models.UniqueConstraint(
                fields=("office", "segment", "name"),
                name="service_team_unique_name_per_segment",
            ),
        )
        verbose_name = "equipe de atendimento"
        verbose_name_plural = "equipes de atendimento"

    def __str__(self):
        return f"{self.name} — {self.get_segment_display()}"


class ServiceTeamMembership(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    team = models.ForeignKey(
        ServiceTeam,
        on_delete=models.CASCADE,
        related_name="memberships",
        verbose_name="equipe",
    )
    user = models.ForeignKey(
        "User",
        on_delete=models.CASCADE,
        related_name="team_memberships",
        verbose_name="usuário",
    )

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("team", "user"),
                name="service_team_unique_member",
            ),
        )
        verbose_name = "integrante de equipe"
        verbose_name_plural = "integrantes de equipe"

    def clean(self):
        super().clean()
        if self.team_id and self.user_id:
            if self.team.office_id != self.user.office_id:
                raise ValidationError(
                    {"user": "O integrante deve pertencer ao escritório da equipe."}
                )
            if self.user.role not in {"manager", "analyst"}:
                raise ValidationError(
                    {"user": "Somente Gestores e Analistas podem integrar equipes."}
                )


class ServiceTeamCompany(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    team = models.ForeignKey(
        ServiceTeam,
        on_delete=models.CASCADE,
        related_name="company_assignments",
        verbose_name="equipe",
    )
    company = models.ForeignKey(
        "Company",
        on_delete=models.CASCADE,
        related_name="team_assignments",
        verbose_name="empresa cliente",
    )

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("team", "company"),
                name="service_team_unique_company",
            ),
        )
        verbose_name = "empresa da equipe"
        verbose_name_plural = "empresas da equipe"

    def clean(self):
        super().clean()
        if self.team_id and self.company_id:
            if self.team.office_id != self.company.office_id:
                raise ValidationError(
                    {"company": "A empresa deve pertencer ao escritório da equipe."}
                )
