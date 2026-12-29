import csv
import os
from datetime import timedelta
from io import BytesIO, StringIO
from itertools import product
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.contrib.auth.tokens import default_token_generator
from django.contrib.staticfiles import finders
from django.core import mail
from django.core.exceptions import ValidationError
from django.http import HttpResponseRedirect
from django.core.management import call_command
from django.core.management.base import CommandError
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.files.storage import default_storage
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import RequestFactory, TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.templatetags.static import static
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from PIL import Image

from .middleware import SystemAuditMiddleware
from .models import (
    Company,
    Office,
    ServiceTeam,
    ServiceTeamCompany,
    ServiceTeamMembership,
    Status,
    SystemLog,
)
from .views.system_logs import system_log_export


User = get_user_model()


def setUpModule():
    global test_media_directory, test_media_settings
    test_media_directory = TemporaryDirectory()
    test_media_settings = override_settings(MEDIA_ROOT=test_media_directory.name)
    test_media_settings.enable()


def tearDownModule():
    test_media_settings.disable()
    test_media_directory.cleanup()


def create_test_user(**kwargs):
    if kwargs.get("role", User.Role.ANALYST) not in {
        User.Role.SUPER_ADMIN,
        User.Role.CONSULTANT,
    }:
        kwargs.setdefault(
            "office",
            Office.objects.create(name="Escritório de teste"),
        )
    return User.objects.create_user(**kwargs)


class AuthenticationTests(TestCase):
    def test_brand_logos_are_available_on_access_screens_and_sidebar(self):
        logo = "core/images/conecta-logo.png"
        favicon = "core/images/conecta-favicon-round.png"
        self.assertIsNotNone(finders.find(logo))
        self.assertIsNotNone(finders.find(favicon))
        favicon_url = f"{static(favicon)}?v=2"

        access_urls = [
            reverse("login"),
            reverse("password_recovery"),
            reverse("password_recovery_done"),
            reverse("password_reset_complete"),
            reverse(
                "password_reset_confirm",
                kwargs={"uidb64": "invalid", "token": "invalid"},
            ),
        ]
        for url in access_urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertContains(response, f'src="{static(logo)}"')
                self.assertContains(response, f'href="{favicon_url}"')
                self.assertContains(response, 'alt="Conecta"')
                if url == reverse("login"):
                    self.assertContains(response, "Product by <strong>OneTech</strong>")
                else:
                    self.assertNotContains(response, "OneTech")

        user = create_test_user(
            username="brand-user",
            password="safe-password-2026",
            must_change_password=True,
        )
        self.client.force_login(user)
        response = self.client.get(reverse("first_login_password_change"))
        self.assertContains(response, f'src="{static(logo)}"')

        user.must_change_password = False
        user.save(update_fields=["must_change_password"])
        response = self.client.get(reverse("home"))
        self.assertContains(response, f'src="{static(logo)}"')
        self.assertContains(response, f'href="{favicon_url}"')
        self.assertContains(response, 'alt="Conecta"')
        self.assertNotContains(response, "OneTech")

    def test_favicon_has_a_round_transparent_background(self):
        path = finders.find("core/images/conecta-favicon-round.png")
        self.assertIsNotNone(path)
        with Image.open(path) as favicon:
            self.assertEqual(favicon.width, favicon.height)
            alpha = favicon.convert("RGBA").getchannel("A")
            width, height = favicon.size
            for point in (
                (0, 0),
                (width - 1, 0),
                (0, height - 1),
                (width - 1, height - 1),
                (width // 10, height // 10),
            ):
                self.assertEqual(alpha.getpixel(point), 0)
            self.assertEqual(alpha.getpixel((width // 2, height // 2)), 255)
            self.assertGreater(alpha.getpixel((width // 2, 1)), 0)

    def test_django_superuser_creation_defaults_to_super_admin_role(self):
        user = User.objects.create_superuser(
            username="django-superadmin",
            password="safe-password-2026",
        )

        self.assertEqual(user.role, User.Role.SUPER_ADMIN)
        self.assertTrue(user.is_staff)
        self.assertTrue(user.is_superuser)

    def test_bootstrap_command_creates_super_admin_and_is_idempotent(self):
        call_command(
            "bootstrap_user",
            username="vinicius",
            name="Vinicius",
            role="super_admin",
            password="12345",
            stdout=StringIO(),
        )
        user = User.objects.get(username="vinicius")
        self.assertTrue(user.check_password("12345"))
        self.assertTrue(user.is_staff)
        self.assertTrue(user.is_superuser)
        self.assertEqual(user.status.code, "active")
        self.assertTrue(
            SystemLog.objects.filter(
                actor_id="System",
                system_log=f"Create user + {user.pk}",
            ).exists()
        )

        output = StringIO()
        call_command(
            "bootstrap_user",
            username="vinicius",
            name="Outro nome",
            role="analyst",
            password="outra-senha",
            stdout=output,
        )

        user.refresh_from_db()
        self.assertEqual(user.first_name, "Vinicius")
        self.assertTrue(user.check_password("12345"))
        self.assertIn("já existe", output.getvalue())
        self.assertEqual(
            SystemLog.objects.filter(
                actor_id="System",
                system_log=f"Create user + {user.pk}",
            ).count(),
            1,
        )

    def test_initial_data_seeder_creates_statuses_and_super_admin(self):
        Status.objects.filter(code="active").update(name="Status ativo customizado")

        call_command(
            "seed_initial_data",
            superuser_password="safe-password-2026",
            stdout=StringIO(),
        )
        call_command(
            "seed_initial_data",
            superuser_password="another-password",
            stdout=StringIO(),
        )

        user = User.objects.get(username="vinicius")
        self.assertEqual(user.role, User.Role.SUPER_ADMIN)
        self.assertTrue(user.check_password("safe-password-2026"))
        self.assertEqual(
            Status.objects.get(code="active").name,
            "Status ativo customizado",
        )
        self.assertEqual(
            set(Status.objects.values_list("code", flat=True)),
            {"active", "production", "pending", "waiting", "disabled", "canceled"},
        )

    @patch(
        "core.management.commands.seed_initial_data.getpass",
        side_effect=("safe-password-2026", "safe-password-2026"),
    )
    def test_initial_data_seeder_prompts_for_super_admin_password(self, _getpass):
        call_command("seed_initial_data", stdout=StringIO())

        user = User.objects.get(username="vinicius")
        self.assertTrue(user.check_password("safe-password-2026"))

    def test_anonymous_user_is_redirected_to_login(self):
        response = self.client.get(reverse("home"))

        self.assertRedirects(response, f"{reverse('login')}?next={reverse('home')}")

    def test_login_shows_welcome_with_user_name_and_role(self):
        user = User.objects.create_user(
            username="vinicius",
            password="12345",
            first_name="Vinicius",
            role=User.Role.SUPER_ADMIN,
        )

        response = self.client.post(
            reverse("login"),
            {"username": "vinicius", "password": "12345"},
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Bem-vindo, Vinicius!")
        self.assertContains(response, "Super Admin")
        self.assertContains(response, "Editar")
        self.assertContains(response, reverse("profile"))
        self.assertNotContains(response, "Meu perfil")
        self.assertContains(response, "Configurações")
        self.assertContains(response, reverse("company_list"))
        self.assertContains(response, reverse("office_list"))
        self.assertContains(response, "Escritórios")
        self.assertContains(response, "Status geral")
        self.assertContains(response, "Log do sistema")
        self.assertContains(response, "Painel")
        self.assertContains(response, "Módulos por atividade")
        self.assertContains(response, "Nenhuma obrigação cadastrada")
        self.assertNotContains(response, "Vértice Tecnologia")
        sidebar_nav = (
            response.content.decode()
            .split('<nav class="sidebar-nav"', 1)[1]
            .split("</nav>", 1)[0]
        )
        configuration_menu = (
            sidebar_nav.split("<span>Configurações</span>", 1)[1]
            .split('<div class="nav-submenu">', 1)[1]
            .split("</div>", 1)[0]
        )
        self.assertIn(f'href="{reverse("user_list")}"', configuration_menu)
        for removed_item in (
            "ESCRITÓRIO",
            "ROTINAS",
            "ADMINISTRAÇÃO",
            "Agenda de prazos",
            "Fluxo DAS",
            "Segurança e LGPD",
            "Conectores",
            "<span>Módulos</span>",
        ):
            with self.subTest(removed_item=removed_item):
                self.assertNotIn(removed_item, sidebar_nav)
        self.assertTrue(
            SystemLog.objects.filter(
                actor_id=str(user.pk),
                system_log="Login",
            ).exists()
        )

    def test_sidebar_displays_planned_menus_without_links(self):
        user = create_test_user(username="menu-user", password="safe-password-2026")
        for segment, _ in ServiceTeam.Segment.choices:
            team = ServiceTeam.objects.create(
                office=user.office,
                name=f"Equipe {segment}",
                segment=segment,
            )
            team.members.add(user)
        self.client.force_login(user)

        response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 200)
        sidebar_nav = (
            response.content.decode()
            .split('<nav class="sidebar-nav"', 1)[1]
            .split("</nav>", 1)[0]
        )
        for title in ("Fiscal", "Contábil", "Pessoal"):
            with self.subTest(menu=title):
                group = sidebar_nav.split(f"<span>{title}</span>", 1)[1].split(
                    "</details>", 1
                )[0]
                self.assertNotIn("<a ", group)
                self.assertIn('<span class="nav-subitem">Em breve</span>', group)
        for title in ("Fiscal e Contábil", "Folha de pagamento", "Portal do Cliente (Onvio)"):
            self.assertNotIn(f"<span>{title}</span>", sidebar_nav)

    def test_sidebar_uses_office_departments_for_each_office_role(self):
        office = Office.objects.create(name="Escritório com perfil")
        users = [
            User.objects.create_user(
                username=f"department-{role}",
                password="safe-password-2026",
                role=role,
                office=office,
            )
            for role in (User.Role.ADMIN, User.Role.ANALYST)
        ]
        for segment, _ in ServiceTeam.Segment.choices:
            team = ServiceTeam.objects.create(
                office=office,
                name=f"Equipe {segment}",
                segment=segment,
            )
            team.members.add(users[1])
        departments = (
            ("fiscal_enabled", "Fiscal"),
            ("accounting_enabled", "Contábil"),
            ("personnel_enabled", "Pessoal"),
        )
        for enabled in product((False, True), repeat=3):
            for (field, _), value in zip(departments, enabled):
                setattr(office, field, value)
            office.save()
            for user in users:
                with self.subTest(enabled=enabled, role=user.role):
                    self.client.force_login(user)
                    sidebar = (
                        self.client.get(reverse("home")).content.decode()
                        .split('<nav class="sidebar-nav"', 1)[1]
                        .split("</nav>", 1)[0]
                    )
                    for (_, title), value in zip(departments, enabled):
                        self.assertEqual(f"<span>{title}</span>" in sidebar, value)

    def test_global_users_see_all_departments(self):
        office = Office.objects.create(
            name="Escritório sem departamentos",
            fiscal_enabled=False,
            accounting_enabled=False,
            personnel_enabled=False,
        )
        users = (
            User.objects.create_user(
                username="global-super-admin",
                password="safe-password-2026",
                role=User.Role.SUPER_ADMIN,
                office=office,
            ),
            User.objects.create_user(
                username="global-consultant",
                password="safe-password-2026",
                role=User.Role.CONSULTANT,
            ),
        )
        for user in users:
            with self.subTest(role=user.role):
                self.client.force_login(user)
                response = self.client.get(reverse("home"))
                for title in ("Fiscal", "Contábil", "Pessoal"):
                    self.assertContains(response, f"<span>{title}</span>")

    def test_invalid_credentials_do_not_authenticate(self):
        create_test_user(username="vinicius", password="12345")

        response = self.client.post(
            reverse("login"),
            {"username": "vinicius", "password": "incorreta"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Usuário ou senha inválidos.")
        self.assertTrue(
            SystemLog.objects.filter(
                actor_id="System",
                system_log="Login failed",
            ).exists()
        )

    def test_disabled_status_prevents_login_and_active_status_restores_it(self):
        user = create_test_user(
            username="status-user",
            password="safe-password-2026",
        )
        user.status = Status.objects.get(code="disabled")
        user.save()
        user.refresh_from_db()
        self.assertFalse(user.is_active)

        response = self.client.post(
            reverse("login"),
            {"username": user.username, "password": "safe-password-2026"},
        )
        self.assertContains(response, "Usuário ou senha inválidos.")

        user.status = Status.objects.get(code="active")
        user.save()
        user.refresh_from_db()
        self.assertTrue(user.is_active)

    def test_logout_requires_post_and_returns_to_login(self):
        user = create_test_user(username="vinicius", password="12345")
        self.client.force_login(user)

        response = self.client.post(reverse("logout"), follow=True)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Entre com seu usuário e senha para continuar.")
        self.assertTrue(
            SystemLog.objects.filter(
                actor_id=str(user.pk),
                system_log="Logout",
            ).exists()
        )

    def test_password_recovery_screens_make_email_status_explicit(self):
        login_response = self.client.get(reverse("login"))
        self.assertContains(login_response, "Esqueceu sua senha?")

        form_response = self.client.get(reverse("password_recovery"))
        self.assertEqual(form_response.status_code, 200)
        self.assertContains(form_response, "Usuário ou e-mail")

        confirmation_response = self.client.post(
            reverse("password_recovery"),
            {"identifier": "vinicius"},
            follow=True,
        )
        self.assertContains(
            confirmation_response,
            "Nenhum e-mail foi enviado e sua senha não foi alterada.",
        )
        self.assertEqual(len(mail.outbox), 0)
        self.assertTrue(
            SystemLog.objects.filter(
                actor_id="System",
                system_log="Password recovery requested",
            ).exists()
        )

    def test_password_recovery_requires_an_identifier(self):
        response = self.client.post(
            reverse("password_recovery"),
            {"identifier": ""},
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors)

    def test_valid_reset_token_allows_password_update(self):
        user = create_test_user(
            username="reset-user",
            password="initial-safe-password-2026",
        )
        uidb64 = urlsafe_base64_encode(force_bytes(user.pk))
        token = default_token_generator.make_token(user)
        reset_url = reverse(
            "password_reset_confirm",
            kwargs={"uidb64": uidb64, "token": token},
        )

        response = self.client.get(reset_url, follow=True)
        self.assertContains(response, "Defina sua senha")

        response = self.client.post(
            response.request["PATH_INFO"],
            {
                "new_password1": "reset-safe-password-2026!",
                "new_password2": "reset-safe-password-2026!",
            },
            follow=True,
        )

        self.assertContains(response, "Sua senha foi alterada.")
        user.refresh_from_db()
        self.assertTrue(user.check_password("reset-safe-password-2026!"))
        self.assertTrue(
            SystemLog.objects.filter(
                actor_id="System",
                system_log=f"Reset password + {user.pk}",
            ).exists()
        )

    def test_invalid_reset_token_cannot_change_password(self):
        user = create_test_user(
            username="reset-user",
            password="initial-safe-password-2026",
        )
        uidb64 = urlsafe_base64_encode(force_bytes(user.pk))
        response = self.client.get(
            reverse(
                "password_reset_confirm",
                kwargs={"uidb64": uidb64, "token": "invalid-token"},
            )
        )

        self.assertContains(response, "Link inválido ou expirado")
        user.refresh_from_db()
        self.assertTrue(user.check_password("initial-safe-password-2026"))


class ProfileTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="vinicius",
            password="initial-safe-password-2026",
            first_name="Vinicius",
            role=User.Role.SUPER_ADMIN,
        )
        self.client.force_login(self.user)

    def test_profile_requires_authentication(self):
        self.client.logout()

        response = self.client.get(reverse("profile"))

        self.assertRedirects(
            response,
            f"{reverse('login')}?next={reverse('profile')}",
        )

    def test_profile_does_not_autofocus_password_section(self):
        response = self.client.get(reverse("profile"))

        self.assertNotContains(response, "autofocus")

    def test_account_name_keeps_full_text_available_when_truncated(self):
        self.user.first_name = "Nome" * 25
        self.user.save(update_fields=["first_name"])

        response = self.client.get(reverse("home"))

        self.assertContains(response, f'title="{self.user.first_name}"')

    def test_profile_updates_user_details_and_photo(self):
        image_buffer = BytesIO()
        Image.new("RGB", (32, 32), color="navy").save(image_buffer, format="PNG")
        image = SimpleUploadedFile(
            "profile.png",
            image_buffer.getvalue(),
            content_type="image/png",
        )

        with TemporaryDirectory() as media_root:
            with self.settings(MEDIA_ROOT=media_root):
                response = self.client.post(
                    reverse("profile"),
                    {
                        "form_type": "profile",
                        "username": "vinicius.silva",
                        "first_name": "Vinicius",
                        "last_name": "Silva",
                        "email": "vinicius@example.com",
                        "role": User.Role.ANALYST,
                        "profile_photo": image,
                    },
                    follow=True,
                )

                self.assertEqual(response.status_code, 200)
                self.assertContains(response, "Perfil atualizado com sucesso.")
                self.assertTrue(
                    SystemLog.objects.filter(
                        actor_id=str(self.user.pk),
                        system_log=f"Edit user profile + {self.user.pk}",
                    ).exists()
                )

                self.user.refresh_from_db()
                self.assertEqual(self.user.username, "vinicius.silva")
                self.assertEqual(self.user.last_name, "Silva")
                self.assertEqual(self.user.email, "vinicius@example.com")
                self.assertEqual(self.user.role, User.Role.SUPER_ADMIN)
                self.assertTrue(os.path.isfile(self.user.profile_photo.path))
                self.assertTrue(
                    self.user.profile_photo.name.startswith(
                        f"system/users/{self.user.pk}/profile/"
                    )
                )

    def test_invalid_profile_photo_is_rejected(self):
        invalid_image = SimpleUploadedFile(
            "not-an-image.png",
            b"not an image",
            content_type="image/png",
        )

        response = self.client.post(
            reverse("profile"),
            {
                "form_type": "profile",
                "username": self.user.username,
                "first_name": self.user.first_name,
                "last_name": "",
                "email": "",
                "profile_photo": invalid_image,
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["profile_form"].errors)
        self.user.refresh_from_db()
        self.assertFalse(self.user.profile_photo)

    def test_password_change_keeps_user_authenticated(self):
        response = self.client.post(
            reverse("profile"),
            {
                "form_type": "password",
                "old_password": "initial-safe-password-2026",
                "new_password1": "new-safe-password-2026!",
                "new_password2": "new-safe-password-2026!",
            },
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Senha atualizada com sucesso.")
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("new-safe-password-2026!"))
        self.assertTrue(response.context["user"].is_authenticated)
        self.assertTrue(
            SystemLog.objects.filter(
                actor_id=str(self.user.pk),
                system_log=f"Change password + {self.user.pk}",
            ).exists()
        )

    def test_company_admin_can_demote_own_role_from_profile(self):
        admin = create_test_user(
            username="self-demoting-admin",
            password="safe-password-2026",
            role=User.Role.ADMIN,
        )
        self.client.force_login(admin)

        response = self.client.get(reverse("profile"))
        role_field = response.context["profile_form"].fields["role"]
        self.assertEqual(
            [value for value, _label in role_field.choices],
            [User.Role.ADMIN, User.Role.ANALYST],
        )

        response = self.client.post(
            reverse("profile"),
            {
                "form_type": "profile",
                "username": admin.username,
                "first_name": admin.first_name,
                "last_name": admin.last_name,
                "email": admin.email,
                "role": User.Role.SUPER_ADMIN,
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("role", response.context["profile_form"].errors)
        admin.refresh_from_db()
        self.assertEqual(admin.role, User.Role.ADMIN)

        response = self.client.post(
            reverse("profile"),
            {
                "form_type": "profile",
                "username": admin.username,
                "first_name": admin.first_name,
                "last_name": admin.last_name,
                "email": admin.email,
                "role": User.Role.ANALYST,
            },
        )

        self.assertRedirects(
            response,
            reverse("profile"),
            fetch_redirect_response=False,
        )
        admin.refresh_from_db()
        self.assertEqual(admin.role, User.Role.ANALYST)
        self.assertFalse(admin.is_staff)
        self.assertTrue(
            SystemLog.objects.filter(
                actor_id=str(admin.pk),
                system_log=f"Edit user profile + {admin.pk}",
            ).exists()
        )

    def test_analyst_cannot_promote_self_from_profile(self):
        analyst = create_test_user(
            username="self-promoting-analyst",
            password="safe-password-2026",
            role=User.Role.ANALYST,
        )
        self.client.force_login(analyst)
        response = self.client.get(reverse("profile"))
        self.assertNotIn("role", response.context["profile_form"].fields)

        response = self.client.post(
            reverse("profile"),
            {
                "form_type": "profile",
                "username": analyst.username,
                "role": User.Role.SUPER_ADMIN,
            },
        )

        self.assertRedirects(
            response,
            reverse("profile"),
            fetch_redirect_response=False,
        )
        analyst.refresh_from_db()
        self.assertEqual(analyst.role, User.Role.ANALYST)

    def test_password_change_requires_the_current_password(self):
        response = self.client.post(
            reverse("profile"),
            {
                "form_type": "password",
                "old_password": "incorrect-current-password",
                "new_password1": "new-safe-password-2026!",
                "new_password2": "new-safe-password-2026!",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["password_form"].errors)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("initial-safe-password-2026"))


class OfficeRegistrationTests(TestCase):
    def setUp(self):
        self.user = create_test_user(
            username="company-admin",
            password="safe-password-2026",
            role=User.Role.SUPER_ADMIN,
            is_staff=True,
            is_superuser=True,
        )
        self.client.force_login(self.user)

    def test_company_pages_require_authentication(self):
        self.client.logout()

        for route_name in ("office_list", "office_create"):
            with self.subTest(route_name=route_name):
                response = self.client.get(reverse(route_name))
                self.assertRedirects(
                    response,
                    f"{reverse('login')}?next={reverse(route_name)}",
                )

    def test_company_edit_page_requires_authentication(self):
        office = Office.objects.create(name="Escritório de Teste")
        self.client.logout()

        response = self.client.get(
            reverse("office_update", kwargs={"pk": office.pk})
        )

        self.assertRedirects(
            response,
            f"{reverse('login')}?next={reverse('office_update', kwargs={'pk': office.pk})}",
        )

    def test_only_registered_name_is_required(self):
        response = self.client.get(reverse("office_create"))

        self.assertEqual(response.status_code, 200)
        form = response.context["form"]
        required_fields = [
            field_name
            for field_name, field in form.fields.items()
            if field.required
        ]
        self.assertEqual(required_fields, ["name"])

    def test_company_can_be_created_with_only_its_name(self):
        response = self.client.post(
            reverse("office_create"),
            {
                "name": "Escritório de Teste",
                "user_log": "Cadastro inicial para validar o fluxo.",
            },
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Escritório de Teste")
        office = Office.objects.get(name="Escritório de Teste")
        self.assertEqual(office.postal_code, "")
        self.assertFalse(office.logo)
        self.assertEqual(office.status.code, "active")
        log = SystemLog.objects.get(
            actor_id=str(self.user.pk),
            system_log=f"Create escritório + {office.pk}",
        )
        self.assertEqual(log.user_log, "Cadastro inicial para validar o fluxo.")

    def test_office_department_profile_can_be_created_and_edited(self):
        response = self.client.get(reverse("office_create"))
        for field in ("fiscal_enabled", "accounting_enabled", "personnel_enabled"):
            self.assertTrue(response.context["form"][field].value())

        response = self.client.post(
            reverse("office_create"),
            {
                "name": "Escritório fiscal e pessoal",
                "fiscal_enabled": "on",
                "personnel_enabled": "on",
            },
        )
        self.assertRedirects(response, reverse("office_list"))
        office = Office.objects.get(name="Escritório fiscal e pessoal")
        self.assertEqual(
            (office.fiscal_enabled, office.accounting_enabled, office.personnel_enabled),
            (True, False, True),
        )

        response = self.client.get(reverse("office_update", kwargs={"pk": office.pk}))
        self.assertTrue(response.context["form"]["fiscal_enabled"].value())
        self.assertFalse(response.context["form"]["accounting_enabled"].value())
        self.assertTrue(response.context["form"]["personnel_enabled"].value())

        response = self.client.post(
            reverse("office_update", kwargs={"pk": office.pk}),
            {
                "name": office.name,
                "accounting_enabled": "on",
                "user_log": "Alteração dos departamentos contratados",
            },
        )
        self.assertRedirects(response, reverse("office_list"))
        office.refresh_from_db()
        self.assertEqual(
            (office.fiscal_enabled, office.accounting_enabled, office.personnel_enabled),
            (False, True, False),
        )
        self.assertTrue(
            SystemLog.objects.filter(
                actor_id=str(self.user.pk),
                system_log=f"Edit escritório + {office.pk}",
                user_log="Alteração dos departamentos contratados",
            ).exists()
        )

    def test_company_can_be_edited(self):
        office = Office.objects.create(
            name="Nome anterior",
            city="Curitiba",
            state="PR",
        )

        response = self.client.post(
            reverse("office_update", kwargs={"pk": office.pk}),
            {
                "name": "Nome atualizado",
                "status": Status.objects.get(code="pending").pk,
                "city": "Florianópolis",
                "state": "SC",
                "trade_name": "",
                "cnpj": "",
                "email": "",
                "phone": "",
                "postal_code": "",
                "street": "",
                "number": "",
                "complement": "",
                "neighborhood": "",
            },
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "foi atualizado com sucesso")
        office.refresh_from_db()
        self.assertEqual(office.name, "Nome atualizado")
        self.assertEqual(office.city, "Florianópolis")
        self.assertEqual(office.state, "SC")
        self.assertEqual(office.status.code, "pending")

    def test_status_catalog_includes_initial_statuses_with_uuid_ids(self):
        expected_codes = {
            "active",
            "production",
            "disabled",
            "pending",
            "canceled",
            "waiting",
        }

        actual_codes = set(Status.objects.values_list("code", flat=True))
        self.assertTrue(expected_codes.issubset(actual_codes))
        self.assertEqual(Status._meta.pk.get_internal_type(), "UUIDField")

    def test_office_list_can_filter_and_sort_offices(self):
        old_office = Office.objects.create(
            name="Alfa Contábil",
            city="Porto Alegre",
            state="RS",
        )
        matching_office = Office.objects.create(
            name="Beta Contábil",
            city="Porto Alegre",
            state="RS",
        )
        Office.objects.create(
            name="Zeta Contábil",
            city="Curitiba",
            state="PR",
        )
        Office.objects.filter(pk=old_office.pk).update(
            created_at=timezone.now() - timedelta(days=5)
        )

        response = self.client.get(
            reverse("office_list"),
            {
                "name": "contábil",
                "city": "Porto Alegre",
                "state": "RS",
                "created_from": timezone.localdate().isoformat(),
                "ordering": "name",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            list(response.context["offices"].values_list("name", flat=True)),
            [matching_office.name],
        )

        ordered_response = self.client.get(reverse("office_list"))
        self.assertEqual(
            list(ordered_response.context["offices"].values_list("name", flat=True)),
            [
                "Alfa Contábil",
                "Beta Contábil",
                "Zeta Contábil",
            ],
        )

    def test_office_logo_is_saved(self):
        image_buffer = BytesIO()
        Image.new("RGB", (32, 32), color="blue").save(image_buffer, format="PNG")
        logo = SimpleUploadedFile(
            "logo.png",
            image_buffer.getvalue(),
            content_type="image/png",
        )

        with TemporaryDirectory() as media_root:
            with self.settings(MEDIA_ROOT=media_root):
                response = self.client.post(
                    reverse("office_create"),
                    {"name": "Escritório com Logo", "logo": logo},
                    follow=True,
                )

                self.assertEqual(response.status_code, 200)
                office = Office.objects.get(name="Escritório com Logo")
                self.assertTrue(os.path.isfile(office.logo.path))
                self.assertTrue(
                    office.logo.name.startswith(
                        f"{office.storage_path}/logos/"
                    )
                )


class ClientCompanyManagementTests(TestCase):
    def setUp(self):
        self.office = Office.objects.create(name="Escritório principal")
        self.other_office = Office.objects.create(name="Outro escritório")
        self.admin = create_test_user(
            username="client-company-admin",
            password="safe-password-2026",
            role=User.Role.ADMIN,
            office=self.office,
        )
        self.client.force_login(self.admin)

    def test_office_admin_only_sees_and_manages_its_client_companies(self):
        own_company = Company.objects.create(
            office=self.office,
            name="Cliente do escritório",
        )
        other_company = Company.objects.create(
            office=self.other_office,
            name="Cliente de outro escritório",
        )

        response = self.client.get(reverse("company_list"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, own_company.name)
        self.assertNotContains(response, other_company.name)
        self.assertNotContains(response, 'name="office"')
        self.assertEqual(
            self.client.get(
                reverse("company_update", kwargs={"pk": other_company.pk})
            ).status_code,
            404,
        )

    def test_office_admin_creates_client_company_with_fixed_office(self):
        form_response = self.client.get(reverse("company_create"))
        self.assertEqual(form_response.status_code, 200)
        office_field = form_response.context["form"].fields["office"]
        self.assertTrue(office_field.disabled)
        self.assertEqual(office_field.initial, self.office)

        response = self.client.post(
            reverse("company_create"),
            {
                "office": str(self.other_office.pk),
                "name": "Nova empresa cliente",
                "user_log": "Novo cliente do escritório.",
            },
        )

        self.assertRedirects(
            response,
            reverse("company_list"),
            fetch_redirect_response=False,
        )
        company = Company.objects.get(name="Nova empresa cliente")
        self.assertEqual(company.office, self.office)
        self.assertFalse(hasattr(company, "users"))
        self.assertTrue(
            SystemLog.objects.filter(
                system_log=f"Create empresa cliente + {company.pk}",
                office=self.office,
            ).exists()
        )

    def test_global_admin_can_assign_client_company_to_an_office(self):
        super_admin = create_test_user(
            username="client-company-superadmin",
            password="safe-password-2026",
            role=User.Role.SUPER_ADMIN,
            is_staff=True,
            is_superuser=True,
        )
        self.client.force_login(super_admin)

        response = self.client.post(
            reverse("company_create"),
            {
                "office": str(self.other_office.pk),
                "name": "Cliente cadastrado globalmente",
            },
        )

        self.assertRedirects(
            response,
            reverse("company_list"),
            fetch_redirect_response=False,
        )
        company = Company.objects.get(name="Cliente cadastrado globalmente")
        self.assertEqual(company.office, self.other_office)

    def test_analyst_cannot_access_client_company_pages(self):
        analyst = create_test_user(
            username="client-company-analyst",
            password="safe-password-2026",
            role=User.Role.ANALYST,
            office=self.office,
        )
        self.client.force_login(analyst)

        self.assertEqual(self.client.get(reverse("company_list")).status_code, 200)
        self.assertEqual(self.client.get(reverse("company_create")).status_code, 403)


class PrivateFileAccessTests(TestCase):
    @staticmethod
    def _close_file_response(response):
        for closer in response._resource_closers:
            closer()
        response._resource_closers.clear()

    def setUp(self):
        self.office = Office.objects.create(name="Escritório dos arquivos")
        self.other_office = Office.objects.create(name="Outro escritório")
        self.company_user = create_test_user(
            username="company-photo-user",
            password="safe-password-2026",
            role=User.Role.ANALYST,
            office=self.office,
        )
        self.same_company_user = create_test_user(
            username="same-company-user",
            password="safe-password-2026",
            role=User.Role.ADMIN,
            office=self.office,
        )
        self.other_company_user = create_test_user(
            username="other-company-user",
            password="safe-password-2026",
            role=User.Role.ANALYST,
            office=self.other_office,
        )
        self.super_admin = create_test_user(
            username="media-super-admin",
            password="safe-password-2026",
            role=User.Role.SUPER_ADMIN,
            is_staff=True,
            is_superuser=True,
        )

    def _uploaded_png(self, filename):
        image_buffer = BytesIO()
        Image.new("RGB", (16, 16), color="purple").save(
            image_buffer,
            format="PNG",
        )
        return SimpleUploadedFile(
            filename,
            image_buffer.getvalue(),
            content_type="image/png",
        )

    def test_profile_photos_are_company_scoped_and_not_publicly_served(self):
        with TemporaryDirectory() as media_root:
            with self.settings(MEDIA_ROOT=media_root):
                self.company_user.profile_photo.save(
                    "profile.png",
                    self._uploaded_png("profile.png"),
                    save=True,
                )
                self.assertTrue(
                    self.company_user.profile_photo.name.startswith(
                        f"{self.office.storage_path}/users/"
                        f"{self.company_user.pk}/profile/"
                    )
                )

                self.client.force_login(self.same_company_user)
                response = self.client.get(
                    reverse(
                        "user_profile_photo",
                        kwargs={"pk": self.company_user.pk},
                    )
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response["Cache-Control"], "private, no-store")
                self._close_file_response(response)

                self.client.force_login(self.other_company_user)
                response = self.client.get(
                    reverse(
                        "user_profile_photo",
                        kwargs={"pk": self.company_user.pk},
                    )
                )
                self.assertEqual(response.status_code, 404)

                self.client.force_login(self.super_admin)
                response = self.client.get(
                    reverse(
                        "user_profile_photo",
                        kwargs={"pk": self.company_user.pk},
                    )
                )
                self.assertEqual(response.status_code, 200)
                self._close_file_response(response)

                response = self.client.get(
                    f"/media/{self.company_user.profile_photo.name}"
                )
                self.assertEqual(response.status_code, 404)

    def test_office_logos_are_office_scoped(self):
        with TemporaryDirectory() as media_root:
            with self.settings(MEDIA_ROOT=media_root):
                self.office.logo.save(
                    "logo.png",
                    self._uploaded_png("logo.png"),
                    save=True,
                )

                self.client.force_login(self.other_company_user)
                response = self.client.get(
                    reverse("office_logo", kwargs={"pk": self.office.pk})
                )
                self.assertEqual(response.status_code, 404)

                self.client.force_login(self.company_user)
                response = self.client.get(
                    reverse("office_logo", kwargs={"pk": self.office.pk})
                )
                self.assertEqual(response.status_code, 200)
                self._close_file_response(response)

    def test_client_company_logos_are_scoped_to_their_office(self):
        with TemporaryDirectory() as media_root:
            with self.settings(MEDIA_ROOT=media_root):
                company = Company.objects.create(
                    office=self.office,
                    name="Cliente com logo",
                )
                company.logo.save(
                    "logo.png",
                    self._uploaded_png("logo.png"),
                    save=True,
                )
                team = ServiceTeam.objects.create(
                    office=self.office,
                    name="Equipe Fiscal",
                    segment=ServiceTeam.Segment.FISCAL,
                )
                team.members.add(self.company_user)
                team.companies.add(company)

                self.client.force_login(self.other_company_user)
                response = self.client.get(
                    reverse("company_logo", kwargs={"pk": company.pk})
                )
                self.assertEqual(response.status_code, 404)

                self.client.force_login(self.company_user)
                response = self.client.get(
                    reverse("company_logo", kwargs={"pk": company.pk})
                )
                self.assertEqual(response.status_code, 200)
                self._close_file_response(response)


class OfficeFileOrganizationTests(TestCase):
    def test_office_directory_is_unique_created_and_stable_after_rename(self):
        office = Office.objects.create(name="Escritório São João")
        other = Office.objects.create(name="Escritório São João")

        self.assertRegex(
            office.storage_path,
            rf"^offices/escritorio-sao-joao-\d{{8}}-\d{{6}}-{office.pk.hex}$",
        )
        self.assertNotEqual(office.storage_path, other.storage_path)
        self.assertTrue(os.path.isdir(default_storage.path(office.storage_path)))
        original_path = office.storage_path
        office.name = "Novo nome"
        office.save()
        office.refresh_from_db()
        self.assertEqual(office.storage_path, original_path)

    def test_existing_files_are_moved_to_office_and_audited(self):
        office = Office.objects.create(name="Escritório de origem")
        company = Company.objects.create(office=office, name="Cliente")
        user = User.objects.create_user(username="legacy-photo", office=office)
        original_names = [
            default_storage.save("legacy/office.png", ContentFile(b"office")),
            default_storage.save("legacy/company.png", ContentFile(b"company")),
            default_storage.save("legacy/user.png", ContentFile(b"user")),
        ]
        Office.objects.filter(pk=office.pk).update(logo=original_names[0])
        Company.objects.filter(pk=company.pk).update(logo=original_names[1])
        User.objects.filter(pk=user.pk).update(profile_photo=original_names[2])

        output = StringIO()
        call_command("organize_office_files", "--dry-run", stdout=output)
        self.assertIn("3 arquivo(s) precisam ser transferidos", output.getvalue())
        self.assertTrue(all(default_storage.exists(name) for name in original_names))

        with self.captureOnCommitCallbacks(execute=True):
            call_command("organize_office_files", stdout=StringIO())
        office.refresh_from_db()
        company.refresh_from_db()
        user.refresh_from_db()
        for field, content in (
            (office.logo, b"office"),
            (company.logo, b"company"),
            (user.profile_photo, b"user"),
        ):
            self.assertTrue(field.name.startswith(f"{office.storage_path}/"))
            with field.open("rb") as saved:
                self.assertEqual(saved.read(), content)
        self.assertTrue(all(not default_storage.exists(name) for name in original_names))
        self.assertEqual(
            SystemLog.objects.filter(
                actor_id="System",
                office=office,
                system_log__startswith="Organize ",
            ).count(),
            3,
        )
        output = StringIO()
        call_command("organize_office_files", stdout=output)
        self.assertIn("0 arquivo(s) transferidos", output.getvalue())

    def test_missing_legacy_file_stops_before_moving_any_file(self):
        office = Office.objects.create(name="Escritório com arquivo ausente")
        company = Company.objects.create(office=office, name="Cliente")
        old_name = default_storage.save("legacy/present.png", ContentFile(b"present"))
        Office.objects.filter(pk=office.pk).update(logo=old_name)
        Company.objects.filter(pk=company.pk).update(logo="legacy/missing.png")

        with self.assertRaisesMessage(CommandError, "Arquivo não encontrado"):
            call_command("organize_office_files", stdout=StringIO())
        office.refresh_from_db()
        self.assertEqual(office.logo.name, old_name)
        self.assertTrue(default_storage.exists(old_name))

    def test_shared_source_is_kept_while_another_record_uses_it(self):
        office = Office.objects.create(name="Escritório")
        global_user = User.objects.create_user(
            username="global-shared-photo", role=User.Role.CONSULTANT
        )
        old_name = default_storage.save("legacy/shared.png", ContentFile(b"shared"))
        Office.objects.filter(pk=office.pk).update(logo=old_name)
        User.objects.filter(pk=global_user.pk).update(profile_photo=old_name)

        with self.captureOnCommitCallbacks(execute=True):
            call_command("organize_office_files", stdout=StringIO())
        office.refresh_from_db()
        global_user.refresh_from_db()
        self.assertNotEqual(office.logo.name, old_name)
        self.assertEqual(global_user.profile_photo.name, old_name)
        self.assertTrue(default_storage.exists(old_name))

    def test_files_follow_users_and_companies_when_office_changes(self):
        old_office = Office.objects.create(name="Escritório anterior")
        new_office = Office.objects.create(name="Novo escritório")
        company = Company.objects.create(office=old_office, name="Cliente")
        user = User.objects.create_user(username="transferred", office=old_office)
        company.logo.save("logo.png", ContentFile(b"logo"), save=True)
        user.profile_photo.save("photo.png", ContentFile(b"photo"), save=True)
        old_logo = company.logo.name
        old_photo = user.profile_photo.name

        with self.captureOnCommitCallbacks(execute=True):
            company.office = new_office
            company.save(update_fields=["office"])
            user.office = new_office
            user.save(update_fields=["office"])

        company.refresh_from_db()
        user.refresh_from_db()
        self.assertTrue(company.logo.name.startswith(f"{new_office.storage_path}/"))
        self.assertTrue(user.profile_photo.name.startswith(f"{new_office.storage_path}/"))
        self.assertFalse(default_storage.exists(old_logo))
        self.assertFalse(default_storage.exists(old_photo))
        with company.logo.open("rb") as logo:
            self.assertEqual(logo.read(), b"logo")
        with user.profile_photo.open("rb") as photo:
            self.assertEqual(photo.read(), b"photo")

    def test_missing_file_prevents_changing_office(self):
        old_office = Office.objects.create(name="Escritório anterior")
        new_office = Office.objects.create(name="Novo escritório")
        user = User.objects.create_user(username="missing-photo", office=old_office)
        User.objects.filter(pk=user.pk).update(profile_photo="legacy/missing.png")
        user.refresh_from_db()
        user.office = new_office

        with self.assertRaises(FileNotFoundError):
            user.save(update_fields=["office"])
        user.refresh_from_db()
        self.assertEqual(user.office_id, old_office.pk)
        self.assertEqual(user.profile_photo.name, "legacy/missing.png")

    def test_failed_copy_verification_preserves_original_and_office(self):
        old_office = Office.objects.create(name="Escritório anterior")
        new_office = Office.objects.create(name="Novo escritório")
        user = User.objects.create_user(username="failed-copy", office=old_office)
        user.profile_photo.save("photo.png", ContentFile(b"photo"), save=True)
        old_name = user.profile_photo.name
        user.office = new_office

        with patch("core.file_management.file_digest", side_effect=[b"old", b"new"]):
            with self.assertRaisesMessage(OSError, "Falha ao verificar"):
                user.save(update_fields=["office"])
        user.refresh_from_db()
        self.assertEqual(user.office_id, old_office.pk)
        self.assertEqual(user.profile_photo.name, old_name)
        self.assertTrue(default_storage.exists(old_name))

    def test_replacing_file_during_transfer_removes_old_file(self):
        old_office = Office.objects.create(name="Escritório anterior")
        new_office = Office.objects.create(name="Novo escritório")
        company = Company.objects.create(office=old_office, name="Cliente")
        company.logo.save("old.png", ContentFile(b"old"), save=True)
        old_name = company.logo.name

        with self.captureOnCommitCallbacks(execute=True):
            company.office = new_office
            company.logo = ContentFile(b"new", name="new.png")
            company.save()
        company.refresh_from_db()
        self.assertTrue(company.logo.name.startswith(f"{new_office.storage_path}/"))
        self.assertFalse(default_storage.exists(old_name))
        with company.logo.open("rb") as logo:
            self.assertEqual(logo.read(), b"new")


class OfficeStorageMigrationTests(TransactionTestCase):
    def test_existing_office_gets_storage_path_without_changing_its_logo(self):
        previous = [("core", "0006_office_departments")]
        current = [("core", "0007_office_storage_path")]
        executor = MigrationExecutor(connection)
        try:
            executor.migrate(previous)
            apps = executor.loader.project_state(previous).apps
            old_office = apps.get_model("core", "Office").objects.create(
                name="Escritório antigo",
                status=apps.get_model("core", "Status").objects.get(code="active"),
                logo="legacy/logo.png",
            )

            executor = MigrationExecutor(connection)
            executor.migrate(current)
            office = Office.objects.get(pk=old_office.pk)
            self.assertTrue(office.storage_path.startswith("offices/escritorio-antigo-"))
            self.assertTrue(office.storage_path.endswith(office.pk.hex))
            self.assertEqual(office.logo.name, "legacy/logo.png")
        finally:
            MigrationExecutor(connection).migrate(current)


class StatusManagementTests(TestCase):
    def setUp(self):
        self.admin = create_test_user(
            username="settings-admin",
            password="safe-password-2026",
            is_staff=True,
            is_superuser=True,
            role=User.Role.SUPER_ADMIN,
        )
        self.client.force_login(self.admin)

    def test_status_management_pages_are_restricted_to_super_admin(self):
        self.client.force_login(
            create_test_user(
                username="settings-analyst",
                password="safe-password-2026",
            )
        )
        status = Status.objects.get(code="pending")
        routes = (
            ("status_list", {}),
            ("status_create", {}),
            ("status_update", {"pk": status.pk}),
        )

        for route_name, kwargs in routes:
            with self.subTest(route_name=route_name):
                response = self.client.get(reverse(route_name, kwargs=kwargs))
                self.assertEqual(response.status_code, 403)

    def test_company_admin_can_manage_clients_but_not_global_settings(self):
        company_admin = create_test_user(
            username="company-settings-admin",
            password="safe-password-2026",
            role=User.Role.ADMIN,
        )
        self.client.force_login(company_admin)
        status = Status.objects.get(code="pending")
        other_office = Office.objects.create(name="Outro escritório")
        foreign_company = Company.objects.create(
            office=other_office,
            name="Empresa protegida",
        )
        self.assertEqual(self.client.get(reverse("company_list")).status_code, 200)
        self.assertEqual(self.client.get(reverse("company_create")).status_code, 200)

        routes = (
            ("office_list", {}),
            (
                "company_update",
                {"pk": foreign_company.pk},
            ),
            ("status_list", {}),
            ("status_create", {}),
            ("status_update", {"pk": status.pk}),
        )

        for route_name, kwargs in routes:
            with self.subTest(route_name=route_name):
                response = self.client.get(reverse(route_name, kwargs=kwargs))
                self.assertIn(response.status_code, {403, 404})

    def test_status_list_shows_catalog_and_create_action_without_delete_action(self):
        response = self.client.get(reverse("status_list"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Criar novo status")
        self.assertContains(response, "active")
        self.assertContains(response, "Editar nome")
        self.assertContains(response, "Criado em")
        self.assertNotContains(response, "Disponibilidade")
        self.assertNotContains(response, "Excluir")

    def test_status_list_filters_by_text_and_date(self):
        old_status = Status.objects.get(code="pending")
        Status.objects.filter(pk=old_status.pk).update(
            created_at=timezone.now() - timedelta(days=5),
        )
        recent_status = Status.objects.create(
            code="pending-review",
            name="Pendente análise",
            sort_order=70,
        )

        response = self.client.get(
            reverse("status_list"),
            {
                "query": "pend",
                "created_from": timezone.localdate().isoformat(),
                "created_to": timezone.localdate().isoformat(),
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            list(response.context["statuses"].values_list("pk", flat=True)),
            [recent_status.pk],
        )

    def test_new_status_gets_a_generated_code(self):
        response = self.client.post(
            reverse("status_create"),
            {
                "name": "Em análise",
                "user_log": "Precisamos deste status para revisão.",
            },
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        status = Status.objects.get(name="Em análise")
        self.assertEqual(status.code, "em-analise")
        self.assertEqual(status.sort_order, 70)
        log = SystemLog.objects.get(
            actor_id=str(self.admin.pk),
            system_log=f"Create status + {status.pk}",
        )
        self.assertEqual(log.user_log, "Precisamos deste status para revisão.")

    def test_existing_status_edit_changes_only_its_name(self):
        status = Status.objects.get(code="disabled")
        response = self.client.post(
            reverse("status_update", kwargs={"pk": status.pk}),
            {"name": "Desabilitado"},
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        status.refresh_from_db()
        self.assertEqual(status.name, "Desabilitado")
        self.assertEqual(status.code, "disabled")
        self.assertTrue(
            SystemLog.objects.filter(
                actor_id=str(self.admin.pk),
                system_log=f"Edit status + {status.pk}",
            ).exists()
        )

    def test_status_records_cannot_be_deleted(self):
        status = Status.objects.get(code="waiting")

        with self.assertRaises(ValidationError):
            status.delete()


class SystemLogTests(TestCase):
    def setUp(self):
        self.admin = create_test_user(
            username="audit-admin",
            password="safe-password-2026",
            is_staff=True,
            is_superuser=True,
            role=User.Role.SUPER_ADMIN,
        )
        self.client.force_login(self.admin)

    def test_log_page_shows_records_and_filters_by_action_and_actor(self):
        first = SystemLog.objects.create(
            actor_id=str(self.admin.pk),
            actor_name="Audit Admin",
            system_log="Create empresa + abc-123",
            user_log="Contrato iniciado.",
        )
        SystemLog.objects.create(
            actor_id="System",
            actor_name="Sistema",
            system_log="Password recovery requested",
        )

        response = self.client.get(
            reverse("system_log_list"),
            {"actor_id": str(self.admin.pk), "system_log": "Create empresa"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context["logs"].object_list), [first])
        self.assertContains(response, "Log do sistema")
        self.assertContains(response, "Contrato iniciado.")
        self.assertContains(response, "Audit Admin")

        unfiltered_response = self.client.get(reverse("system_log_list"))
        self.assertNotContains(unfiltered_response, str(self.admin.pk))
        self.assertEqual(unfiltered_response.context["logs"].paginator.count, 3)

    def test_company_admin_sees_only_logs_for_own_company(self):
        office = Office.objects.create(name="Escritório com acesso")
        other_office = Office.objects.create(name="Escritório sem acesso")
        company_admin = create_test_user(
            username="company-audit-admin",
            office=office,
            role=User.Role.ADMIN,
        )
        SystemLog.objects.create(
            actor_id=str(self.admin.pk),
            actor_name="Super Admin",
            office=office,
            system_log="Admin criou a empresa",
        )
        SystemLog.objects.create(
            actor_id=str(company_admin.pk),
            actor_name="company-audit-admin",
            office=office,
            system_log="Ação da própria empresa",
        )
        SystemLog.objects.create(
            actor_id="System",
            actor_name="Sistema",
            system_log="Ação global",
        )
        SystemLog.objects.create(
            actor_id=str(self.admin.pk),
            actor_name="Super Admin",
            office=other_office,
            system_log="Ação de outra empresa",
        )

        platform_response = self.client.get(reverse("system_log_list"))
        self.assertContains(platform_response, "Ação global")
        self.assertContains(platform_response, "Ação de outra empresa")

        self.client.force_login(company_admin)
        response = self.client.get(reverse("system_log_list"))

        self.assertEqual(response.status_code, 200)
        visible_logs = list(response.context["logs"].object_list)
        self.assertEqual(len(visible_logs), 3)
        self.assertTrue(all(log.office_id == office.pk for log in visible_logs))
        self.assertContains(response, "Ação da própria empresa")
        self.assertContains(response, "Admin criou a empresa")
        self.assertContains(response, "Login")
        self.assertNotContains(response, "Ação global")
        self.assertNotContains(response, "Ação de outra empresa")
        self.assertContains(response, reverse("system_log_export"))

    def test_company_admin_csv_export_is_scoped_and_formula_safe(self):
        office = Office.objects.create(name="Escritório CSV")
        other_office = Office.objects.create(name="Outro escritório CSV")
        company_admin = create_test_user(
            username="company-csv-admin",
            office=office,
            role=User.Role.ADMIN,
        )
        SystemLog.objects.create(
            actor_id=str(company_admin.pk),
            actor_name="Operador CSV",
            office=office,
            system_log="=SOMA(1;1)",
            user_log="Ação da empresa",
        )
        SystemLog.objects.create(
            actor_id="System",
            actor_name="Sistema",
            office=other_office,
            system_log="Não exportar",
        )
        request = RequestFactory().get(reverse("system_log_export"))
        request.user = company_admin

        response = system_log_export(request)
        csv_content = b"".join(response.streaming_content).decode("utf-8-sig")
        rows = list(csv.reader(StringIO(csv_content)))

        self.assertEqual(response.status_code, 200)
        self.assertIn("text/csv", response["Content-Type"])
        self.assertEqual(
            rows[1][1:5],
            ["Operador CSV", "Escritório CSV", "'=SOMA(1;1)", "Ação da empresa"],
        )
        self.assertEqual(len(rows), 2)

    def test_log_list_is_paginated(self):
        SystemLog.objects.bulk_create(
            [
                SystemLog(
                    actor_id="System",
                    actor_name="Sistema",
                    system_log=f"Evento {index}",
                )
                for index in range(51)
            ]
        )

        response = self.client.get(reverse("system_log_list"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["logs"].paginator.per_page, 50)
        self.assertEqual(response.context["logs"].paginator.num_pages, 2)
        self.assertEqual(len(response.context["logs"].object_list), 50)

    def test_log_records_are_read_only(self):
        log = SystemLog.objects.create(actor_id="System", system_log="Automated action")

        with self.assertRaises(ValidationError):
            log.delete()

    def test_analysts_cannot_view_system_logs(self):
        analyst = create_test_user(
            username="audit-analyst",
            password="safe-password-2026",
            role=User.Role.ANALYST,
        )
        self.client.force_login(analyst)

        response = self.client.get(reverse("system_log_list"))

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            self.client.get(reverse("system_log_export")).status_code,
            403,
        )


class SystemAuditMiddlewareTests(TestCase):
    def test_successful_mutation_without_explicit_log_gets_fallback_record(self):
        user = create_test_user(
            username="future-feature-user",
            password="safe-password-2026",
        )
        request = RequestFactory().post("/future-feature/")
        request.user = user
        request.resolver_match = type(
            "ResolverMatch",
            (),
            {"view_name": "future_feature"},
        )()
        middleware = SystemAuditMiddleware(
            lambda current_request: HttpResponseRedirect("/done/")
        )

        middleware(request)

        log = SystemLog.objects.get(
            system_log="Ação concluída: POST future_feature"
        )
        self.assertEqual(log.actor_id, str(user.pk))
        self.assertEqual(log.actor_name, user.get_username())
        self.assertEqual(log.office_id, user.office_id)


class UserManagementTests(TestCase):
    def setUp(self):
        self.office = Office.objects.create(name="Escritório principal")
        self.admin = create_test_user(
            username="user-manager",
            password="safe-password-2026",
            office=self.office,
            role=User.Role.ADMIN,
            is_staff=True,
        )
        self.client.force_login(self.admin)

    def test_bootstrap_non_superadmin_requires_company_and_forces_password_change(self):
        with self.assertRaises(CommandError):
            call_command(
                "bootstrap_user",
                username="cli-admin",
                role="admin",
                password="Initial-Account-Passphrase-2026!",
                stdout=StringIO(),
            )

        call_command(
            "bootstrap_user",
            username="cli-admin",
            role="admin",
            password="Initial-Account-Passphrase-2026!",
            office_id=str(self.office.pk),
            stdout=StringIO(),
        )
        user = User.objects.get(username="cli-admin")

        self.assertEqual(user.office, self.office)
        self.assertTrue(user.must_change_password)

    def test_user_form_requires_company_and_limits_roles(self):
        response = self.client.get(reverse("user_create"))

        self.assertEqual(response.status_code, 200)
        form = response.context["form"]
        self.assertTrue(form.fields["office"].required)
        self.assertEqual(
            [
                value
                for value, label in form.fields["role"].choices
                if value
            ],
            [User.Role.ADMIN, User.Role.ANALYST, User.Role.MANAGER, User.Role.CONTACT],
        )
        self.assertNotContains(response, "Super Admin")

    def test_create_user_requires_first_login_password_change_and_logs_reason(self):
        other_office = Office.objects.create(name="Escritório não autorizado")
        response = self.client.post(
            reverse("user_create"),
            {
                "username": "ana.analista",
                "first_name": "Ana",
                "last_name": "Silva",
                "email": "ana@example.com",
                "office": str(other_office.pk),
                "role": User.Role.ANALYST,
                "status": str(Status.objects.get(code="active").pk),
                "password1": "Initial-Account-Passphrase-2026!",
                "password2": "Initial-Account-Passphrase-2026!",
                "user_log": "Acesso para a equipe fiscal.",
            },
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "ana.analista")
        user = User.objects.get(username="ana.analista")
        self.assertEqual(user.office, self.office)
        self.assertEqual(user.role, User.Role.ANALYST)
        self.assertFalse(user.is_staff)
        self.assertTrue(user.must_change_password)
        self.assertTrue(user.check_password("Initial-Account-Passphrase-2026!"))

        log = SystemLog.objects.get(
            actor_id=str(self.admin.pk),
            system_log=f"Create user + {user.pk}",
        )
        self.assertEqual(log.user_log, "Acesso para a equipe fiscal.")

    def test_first_login_requires_password_change_before_access(self):
        user = create_test_user(
            username="first-login-user",
            password="Temporary-Password-2026!",
            office=self.office,
            role=User.Role.ANALYST,
            must_change_password=True,
        )
        self.client.logout()

        login_response = self.client.post(
            reverse("login"),
            {
                "username": user.username,
                "password": "Temporary-Password-2026!",
            },
        )
        self.assertRedirects(
            login_response,
            reverse("first_login_password_change"),
            fetch_redirect_response=False,
        )

        blocked_response = self.client.get(reverse("company_list"))
        self.assertRedirects(
            blocked_response,
            reverse("first_login_password_change"),
            fetch_redirect_response=False,
        )
        self.assertEqual(
            self.client.get(reverse("first_login_password_change")).status_code,
            200,
        )

        response = self.client.post(
            reverse("first_login_password_change"),
            {
                "new_password1": "Personal-Password-2026!",
                "new_password2": "Personal-Password-2026!",
            },
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Bem-vindo")
        user.refresh_from_db()
        self.assertFalse(user.must_change_password)
        self.assertTrue(user.check_password("Personal-Password-2026!"))
        self.assertTrue(
            SystemLog.objects.filter(
                actor_id=str(user.pk),
                system_log=f"First login password change + {user.pk}",
            ).exists()
        )

    def test_company_admin_cannot_reassign_or_promote_an_existing_analyst(self):
        user = create_test_user(
            username="existing-analyst",
            password="Previous-Password-2026!",
            office=self.office,
            role=User.Role.ANALYST,
        )
        new_office = Office.objects.create(name="Novo escritório")
        response = self.client.post(
            reverse("user_update", kwargs={"pk": user.pk}),
            {
                "username": user.username,
                "first_name": "Analista",
                "last_name": "Teste",
                "email": "analista@example.com",
                "office": str(new_office.pk),
                "role": User.Role.ADMIN,
                "status": str(Status.objects.get(code="active").pk),
                "password1": "Changed-Temporary-Password-2026!",
                "password2": "Changed-Temporary-Password-2026!",
                "user_log": "Mudança de carteira.",
            },
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        user.refresh_from_db()
        self.assertEqual(user.office, self.office)
        self.assertEqual(user.role, User.Role.ANALYST)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.must_change_password)
        self.assertTrue(user.check_password("Previous-Password-2026!"))
        self.assertIn("role", response.context["form"].errors)

    def test_super_admin_can_promote_an_existing_analyst(self):
        user = create_test_user(
            username="promotable-analyst",
            password="safe-password-2026",
            office=self.office,
            role=User.Role.ANALYST,
        )
        super_admin = create_test_user(
            username="role-super-admin",
            password="safe-password-2026",
            role=User.Role.SUPER_ADMIN,
            is_staff=True,
            is_superuser=True,
        )
        self.client.force_login(super_admin)

        response = self.client.post(
            reverse("user_update", kwargs={"pk": user.pk}),
            {
                "username": user.username,
                "first_name": user.first_name,
                "last_name": user.last_name,
                "email": user.email,
                "office": str(self.office.pk),
                "role": User.Role.ADMIN,
                "status": str(user.status_id),
            },
        )

        self.assertRedirects(
            response,
            reverse("user_list"),
            fetch_redirect_response=False,
        )
        user.refresh_from_db()
        self.assertEqual(user.role, User.Role.ADMIN)

    def test_super_admin_assigns_new_users_to_a_selected_office(self):
        office = Office.objects.create(name="Escritório selecionado")
        super_admin = create_test_user(
            username="office-assignment-superadmin",
            password="safe-password-2026",
            role=User.Role.SUPER_ADMIN,
            is_staff=True,
            is_superuser=True,
        )
        self.client.force_login(super_admin)

        response = self.client.post(
            reverse("user_create"),
            {
                "username": "office-assigned-user",
                "first_name": "Usuário",
                "last_name": "Escritório",
                "email": "office-user@example.com",
                "office": str(office.pk),
                "role": User.Role.ANALYST,
                "status": str(Status.objects.get(code="active").pk),
                "password1": "Initial-Account-Passphrase-2026!",
                "password2": "Initial-Account-Passphrase-2026!",
            },
        )

        self.assertRedirects(
            response,
            reverse("user_list"),
            fetch_redirect_response=False,
        )
        user = User.objects.get(username="office-assigned-user")
        self.assertEqual(user.office, office)

    def test_company_admin_only_lists_and_edits_own_company_users(self):
        own_user = create_test_user(
            username="own-company-user",
            password="safe-password-2026",
            office=self.office,
        )
        other_office = Office.objects.create(name="Outro escritório")
        other_user = create_test_user(
            username="other-company-user",
            password="safe-password-2026",
            office=other_office,
        )

        response = self.client.get(
            reverse("user_list"),
            {"office": str(other_office.pk)},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, own_user.username)
        self.assertNotContains(response, other_user.username)
        self.assertNotContains(response, 'name="office"')

        response = self.client.get(
            reverse("user_update", kwargs={"pk": other_user.pk}),
        )
        self.assertEqual(response.status_code, 404)

    def test_company_admin_cannot_access_django_admin(self):
        response = self.client.get("/admin/")

        self.assertEqual(response.status_code, 302)
        self.assertFalse(self.admin.is_staff)

    def test_company_admin_sees_users_under_settings_in_navigation(self):
        response = self.client.get(reverse("home"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Configurações")
        self.assertContains(response, 'href="/empresas/"')
        self.assertNotContains(response, 'href="/escritorios/"')
        sidebar_nav = (
            response.content.decode()
            .split('<nav class="sidebar-nav"', 1)[1]
            .split("</nav>", 1)[0]
        )
        configuration_menu = (
            sidebar_nav.split("<span>Configurações</span>", 1)[1]
            .split('<div class="nav-submenu">', 1)[1]
            .split("</div>", 1)[0]
        )
        self.assertIn(f'href="{reverse("user_list")}"', configuration_menu)
        self.assertIn("Log do sistema", configuration_menu)

    def test_analyst_cannot_manage_users(self):
        analyst = create_test_user(
            username="restricted-analyst",
            password="safe-password-2026",
            office=self.office,
        )
        self.client.force_login(analyst)

        for route_name in ("user_list", "user_create"):
            with self.subTest(route_name=route_name):
                response = self.client.get(reverse(route_name))
                self.assertEqual(response.status_code, 403)

    def test_super_admin_can_create_unaffiliated_consultant(self):
        super_admin = create_test_user(
            username="consultant-creator",
            password="safe-password-2026",
            role=User.Role.SUPER_ADMIN,
            is_staff=True,
            is_superuser=True,
        )
        self.client.force_login(super_admin)

        response = self.client.post(
            reverse("user_create"),
            {
                "username": "conecta-consultant",
                "first_name": "Equipe",
                "last_name": "Conecta",
                "email": "consultant@example.com",
                "office": "",
                "role": User.Role.CONSULTANT,
                "status": str(Status.objects.get(code="active").pk),
                "password1": "Initial-Account-Passphrase-2026!",
                "password2": "Initial-Account-Passphrase-2026!",
                "user_log": "Suporte às empresas clientes.",
            },
        )

        self.assertRedirects(
            response,
            reverse("user_list"),
            fetch_redirect_response=False,
        )
        consultant = User.objects.get(username="conecta-consultant")
        self.assertEqual(consultant.role, User.Role.CONSULTANT)
        self.assertIsNone(consultant.office_id)
        self.assertTrue(consultant.is_staff)
        self.assertFalse(consultant.is_superuser)
        self.assertTrue(consultant.must_change_password)

    def test_consultant_has_global_access_but_cannot_grant_privileged_roles(self):
        consultant = create_test_user(
            username="support-consultant",
            password="safe-password-2026",
            role=User.Role.CONSULTANT,
        )
        target = create_test_user(
            username="managed-analyst",
            password="safe-password-2026",
            office=self.office,
            role=User.Role.ANALYST,
        )
        self.client.force_login(consultant)

        for route_name in ("company_list", "status_list", "system_log_list"):
            with self.subTest(route_name=route_name):
                self.assertEqual(
                    self.client.get(reverse(route_name)).status_code,
                    200,
                )

        self.assertEqual(self.client.get("/admin/").status_code, 200)
        self.assertEqual(
            self.client.get(reverse("admin:core_status_changelist")).status_code,
            200,
        )
        admin_user_form = self.client.get(
            reverse("admin:core_user_change", args=[target.pk])
        )
        self.assertEqual(admin_user_form.status_code, 200)
        admin_role_choices = [
            value
            for value, label in admin_user_form.context[
                "adminform"
            ].form.fields["role"].choices
            if value
        ]
        self.assertEqual(
            admin_role_choices,
            [User.Role.ADMIN, User.Role.ANALYST, User.Role.MANAGER, User.Role.CONTACT],
        )

        create_response = self.client.get(reverse("user_create"))
        self.assertEqual(create_response.status_code, 200)
        role_choices = [
            value
            for value, label in create_response.context["form"].fields[
                "role"
            ].choices
            if value
        ]
        self.assertEqual(
            role_choices,
            [User.Role.ADMIN, User.Role.ANALYST, User.Role.MANAGER, User.Role.CONTACT],
        )

        update_response = self.client.post(
            reverse("user_update", kwargs={"pk": target.pk}),
            {
                "username": target.username,
                "first_name": target.first_name,
                "last_name": target.last_name,
                "email": target.email,
                "office": str(self.office.pk),
                "role": User.Role.CONSULTANT,
                "status": str(target.status_id),
            },
        )

        self.assertEqual(update_response.status_code, 200)
        self.assertIn("role", update_response.context["form"].errors)
        target.refresh_from_db()
        self.assertEqual(target.role, User.Role.ANALYST)


class NewRoleTests(TestCase):
    def setUp(self):
        self.office = Office.objects.create(name="Escritório próprio")
        self.other_office = Office.objects.create(name="Escritório externo")
        self.company = Company.objects.create(office=self.office, name="Cliente próprio")
        self.other_company = Company.objects.create(
            office=self.other_office, name="Cliente externo"
        )
        self.admin = create_test_user(
            username="office-admin", password="safe-password-2026",
            role=User.Role.ADMIN, office=self.office,
        )
        self.consultant = create_test_user(
            username="consultant", password="safe-password-2026",
            role=User.Role.CONSULTANT,
        )
        self.super_admin = create_test_user(
            username="super-admin", password="safe-password-2026",
            role=User.Role.SUPER_ADMIN, is_staff=True, is_superuser=True,
        )

    def user_data(self, username, role, **extra):
        data = {
            "username": username,
            "first_name": "Novo",
            "last_name": "Usuário",
            "email": f"{username}@example.com",
            "office": str(self.office.pk),
            "role": role,
            "status": str(Status.objects.get(code="active").pk),
        }
        data.update(extra)
        return data

    def test_authorized_roles_create_manager_and_contact_and_record_audit(self):
        for actor in (self.admin, self.consultant, self.super_admin):
            self.client.force_login(actor)
            for role in (User.Role.MANAGER, User.Role.CONTACT):
                username = f"{actor.username}-{role}"
                data = self.user_data(username, role, user_log="Novo vínculo")
                if role == User.Role.CONTACT:
                    data["company"] = str(self.company.pk)
                else:
                    data.update(
                        password1="Initial-Account-Passphrase-2026!",
                        password2="Initial-Account-Passphrase-2026!",
                    )
                with self.subTest(actor=actor.username, role=role):
                    response = self.client.post(reverse("user_create"), data)
                    self.assertRedirects(
                        response, reverse("user_list"), fetch_redirect_response=False
                    )
                    user = User.objects.get(username=username)
                    self.assertEqual(user.office_id, self.office.pk)
                    self.assertEqual(user.company_id, self.company.pk if role == User.Role.CONTACT else None)
                    self.assertEqual(user.has_usable_password(), role != User.Role.CONTACT)
                    self.assertEqual(user.must_change_password, role != User.Role.CONTACT)
                    self.assertTrue(SystemLog.objects.filter(
                        actor_id=str(actor.pk), office=self.office,
                        system_log=f"Create user + {user.pk}", user_log="Novo vínculo",
                    ).exists())

    def test_contact_company_must_belong_to_office_and_is_required(self):
        for actor in (self.admin, self.consultant, self.super_admin):
            self.client.force_login(actor)
            for company in ("", str(self.other_company.pk)):
                with self.subTest(actor=actor.username, company=company):
                    response = self.client.post(
                        reverse("user_create"),
                        self.user_data("invalid-contact", User.Role.CONTACT, company=company),
                    )
                    self.assertEqual(response.status_code, 200)
                    self.assertIn("company", response.context["form"].errors)
                    self.assertFalse(User.objects.filter(username="invalid-contact").exists())
        self.client.force_login(self.admin)
        response = self.client.get(reverse("user_create"))
        self.assertNotContains(response, self.other_company.name)

    def test_contact_cannot_be_given_a_password_during_registration(self):
        self.client.force_login(self.admin)
        response = self.client.post(
            reverse("user_create"),
            self.user_data(
                "contact-with-password", User.Role.CONTACT,
                company=str(self.company.pk),
                password1="Initial-Account-Passphrase-2026!",
                password2="Initial-Account-Passphrase-2026!",
            ),
        )
        self.assertIn("password1", response.context["form"].errors)
        self.assertFalse(User.objects.filter(username="contact-with-password").exists())

    def test_contact_cannot_authenticate_or_keep_an_existing_session(self):
        user = create_test_user(
            username="session-user", password="existing-password-2026",
            office=self.office, role=User.Role.ANALYST,
        )
        self.client.force_login(user)
        User.objects.filter(pk=user.pk).update(
            role=User.Role.CONTACT, company=self.company,
            password=make_password("existing-password-2026"),
        )
        self.assertEqual(self.client.get(reverse("home")).status_code, 302)
        self.assertFalse(self.client.login(
            username=user.username, password="existing-password-2026"
        ))

    def test_manager_has_read_only_access_only_to_own_office(self):
        manager = create_test_user(
            username="manager", password="safe-password-2026",
            office=self.office, role=User.Role.MANAGER,
        )
        self.company.street = "Rua de consulta"
        self.company.save()
        team = ServiceTeam.objects.create(
            office=self.office, name="Fiscal", segment=ServiceTeam.Segment.FISCAL
        )
        team.members.add(manager)
        team.companies.add(self.company)
        self.client.force_login(manager)
        response = self.client.get(reverse("company_list"))
        self.assertContains(response, self.company.name)
        self.assertNotContains(response, self.other_company.name)
        self.assertNotContains(response, reverse("company_create"))
        self.assertNotContains(response, reverse("company_update", args=[self.company.pk]))
        detail = self.client.get(reverse("company_detail", args=[self.company.pk]))
        self.assertContains(detail, "Rua de consulta")
        self.assertEqual(
            self.client.get(reverse("company_detail", args=[self.other_company.pk])).status_code,
            404,
        )
        for url in (
            reverse("company_create"), reverse("company_update", args=[self.company.pk]),
            reverse("user_list"), reverse("user_create"), reverse("system_log_list"),
        ):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 403)
                self.assertEqual(self.client.post(url, {}).status_code, 403)

    def test_change_to_and_from_contact_requires_new_temporary_password(self):
        user = create_test_user(
            username="transition-user", password="old-password-2026",
            office=self.office, role=User.Role.ANALYST,
        )
        self.client.force_login(self.admin)
        url = reverse("user_update", args=[user.pk])
        response = self.client.post(url, self.user_data(
            user.username, User.Role.CONTACT, company=str(self.company.pk),
        ))
        self.assertEqual(response.status_code, 302)
        user.refresh_from_db()
        self.assertFalse(user.has_usable_password())
        self.assertFalse(user.must_change_password)
        data = self.user_data(user.username, User.Role.MANAGER)
        response = self.client.post(url, data)
        self.assertIn("password1", response.context["form"].errors)
        data.update(password1="Initial-Account-Passphrase-2026!", password2="Initial-Account-Passphrase-2026!")
        self.assertEqual(self.client.post(url, data).status_code, 302)
        user.refresh_from_db()
        self.assertEqual(user.role, User.Role.MANAGER)
        self.assertIsNone(user.company_id)
        self.assertTrue(user.must_change_password)
        self.assertTrue(user.check_password(data["password1"]))
        self.assertTrue(SystemLog.objects.filter(
            system_log=f"Reset user password + {user.pk}", office=self.office
        ).exists())

    def test_company_with_contact_cannot_be_transferred(self):
        User.objects.create_user(
            username="company-contact", role=User.Role.CONTACT,
            office=self.office, company=self.company,
        )
        self.client.force_login(self.super_admin)
        response = self.client.post(
            reverse("company_update", args=[self.company.pk]),
            {"office": str(self.other_office.pk), "name": self.company.name},
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("office", response.context["form"].errors)
        self.company.refresh_from_db()
        self.company.office = self.other_office
        with self.assertRaises(ValidationError):
            self.company.save()
        self.company.refresh_from_db()
        self.assertEqual(self.company.office_id, self.office.pk)

    def test_contact_rejects_mismatched_office_even_on_model_save(self):
        with self.assertRaises(ValidationError):
            User.objects.create_user(
                username="wrong-office", role=User.Role.CONTACT,
                office=self.office, company=self.other_company,
            )

    def test_django_admin_cannot_set_contact_password_or_change_contact_role(self):
        contact = User.objects.create_user(
            username="admin-contact", role=User.Role.CONTACT,
            office=self.office, company=self.company,
        )
        self.client.force_login(self.super_admin)
        change_page = self.client.get(reverse("admin:core_user_change", args=[contact.pk]))
        self.assertContains(change_page, "O acesso será disponibilizado com o portal da empresa.")
        password_url = reverse("admin:auth_user_password_change", args=[contact.pk])
        self.assertEqual(self.client.get(password_url).status_code, 403)
        self.assertEqual(self.client.post(
            password_url,
            {"password1": "Initial-Account-Passphrase-2026!",
             "password2": "Initial-Account-Passphrase-2026!"},
        ).status_code, 403)
        from django.contrib import admin

        request = RequestFactory().get("/")
        request.user = self.super_admin
        form_class = admin.site._registry[User].get_form(request, contact, change=True)
        form = form_class(
            data={
                "username": contact.username, "role": User.Role.MANAGER,
                "office": str(self.office.pk), "status": str(contact.status_id),
            },
            instance=contact,
        )
        self.assertFalse(form.is_valid())
        self.assertIn("role", form.errors)

    def test_django_admin_reset_for_manager_requires_password_change(self):
        manager = create_test_user(
            username="reset-manager", password="old-password-2026",
            office=self.office, role=User.Role.MANAGER,
        )
        self.client.force_login(self.super_admin)
        response = self.client.post(
            reverse("admin:auth_user_password_change", args=[manager.pk]),
            {"password1": "Initial-Account-Passphrase-2026!",
             "password2": "Initial-Account-Passphrase-2026!"},
        )
        self.assertEqual(response.status_code, 302)
        manager.refresh_from_db()
        self.assertTrue(manager.must_change_password)
        self.assertTrue(manager.check_password("Initial-Account-Passphrase-2026!"))
        self.assertTrue(SystemLog.objects.filter(
            system_log=f"Reset user password + {manager.pk}", office=self.office
        ).exists())


class ServiceTeamManagementTests(TestCase):
    def setUp(self):
        self.office = Office.objects.create(name="Escritório Equipes")
        self.other_office = Office.objects.create(name="Outro Escritório")
        self.admin = create_test_user(
            username="team-admin", password="safe-password-2026",
            office=self.office, role=User.Role.ADMIN,
        )
        self.manager = create_test_user(
            username="team-manager", password="safe-password-2026",
            office=self.office, role=User.Role.MANAGER,
        )
        self.analyst = create_test_user(
            username="team-analyst", password="safe-password-2026",
            office=self.office, role=User.Role.ANALYST,
        )
        self.other_analyst = create_test_user(
            username="other-team-analyst", password="safe-password-2026",
            office=self.office, role=User.Role.ANALYST,
        )
        self.company = Company.objects.create(
            office=self.office, name="Empresa da equipe", street="Rua A"
        )
        self.other_company = Company.objects.create(
            office=self.office, name="Empresa de outra equipe"
        )
        self.foreign_company = Company.objects.create(
            office=self.other_office, name="Empresa de outro escritório"
        )
        self.fiscal = ServiceTeam.objects.create(
            office=self.office, name="Fiscal Principal",
            segment=ServiceTeam.Segment.FISCAL,
        )
        self.fiscal.members.add(self.manager, self.analyst)
        self.fiscal.companies.add(self.company)
        self.accounting = ServiceTeam.objects.create(
            office=self.office, name="Contábil",
            segment=ServiceTeam.Segment.ACCOUNTING,
        )
        self.accounting.members.add(self.other_analyst)
        self.accounting.companies.add(self.other_company)

    def team_data(self, name, **extra):
        data = {
            "office": str(self.office.pk),
            "name": name,
            "segment": ServiceTeam.Segment.FISCAL,
            "members": [str(self.manager.pk), str(self.analyst.pk)],
            "companies": [str(self.company.pk)],
            "user_log": "Distribuição da equipe",
        }
        data.update(extra)
        return data

    def test_gestores_and_analysts_only_see_companies_assigned_to_their_teams(self):
        for user in (self.manager, self.analyst):
            self.client.force_login(user)
            response = self.client.get(reverse("company_list"))
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, self.company.name)
            self.assertNotContains(response, self.other_company.name)
            self.assertNotContains(response, self.foreign_company.name)
            self.assertEqual(
                self.client.get(reverse("company_detail", args=[self.company.pk])).status_code,
                200,
            )
            self.assertEqual(
                self.client.get(reverse("company_detail", args=[self.other_company.pk])).status_code,
                404,
            )
            self.assertEqual(
                self.client.get(reverse("company_logo", args=[self.other_company.pk])).status_code,
                404,
            )

    def test_analyst_only_sees_companies_from_their_segment_team(self):
        self.client.force_login(self.other_analyst)
        response = self.client.get(reverse("company_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.other_company.name)
        self.assertNotContains(response, self.company.name)
        self.assertNotContains(response, self.foreign_company.name)
        self.assertEqual(
            self.client.get(
                reverse("company_detail", args=[self.other_company.pk])
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.get(
                reverse("company_detail", args=[self.company.pk])
            ).status_code,
            404,
        )

    def test_office_admin_can_create_and_audit_a_multi_segment_team(self):
        self.client.force_login(self.admin)
        response = self.client.post(
            reverse("team_create"),
            self.team_data(
                "Atendimento Fiscal e Pessoal",
                segment=ServiceTeam.Segment.PERSONNEL,
                members=[str(self.manager.pk), str(self.analyst.pk)],
                companies=[str(self.company.pk), str(self.other_company.pk)],
            ),
        )
        self.assertRedirects(response, reverse("team_list"), fetch_redirect_response=False)
        team = ServiceTeam.objects.get(name="Atendimento Fiscal e Pessoal")
        self.assertEqual(team.segment, ServiceTeam.Segment.PERSONNEL)
        self.assertSetEqual(set(team.members.values_list("pk", flat=True)), {
            self.manager.pk, self.analyst.pk
        })
        self.assertSetEqual(set(team.companies.values_list("pk", flat=True)), {
            self.company.pk, self.other_company.pk
        })
        self.assertTrue(SystemLog.objects.filter(
            actor_id=str(self.admin.pk),
            system_log=f"Create service team + {team.pk}",
            office=self.office,
            user_log="Distribuição da equipe",
        ).exists())

    def test_admin_can_check_and_uncheck_team_members(self):
        self.client.force_login(self.admin)
        url = reverse("team_update", args=[self.fiscal.pk])
        response = self.client.get(url)
        self.assertContains(response, 'type="checkbox" name="members"', count=3)
        choices = {
            str(choice.data["value"]): choice.data["selected"]
            for choice in response.context["form"]["members"]
        }
        self.assertTrue(choices[str(self.analyst.pk)])
        self.assertFalse(choices[str(self.other_analyst.pk)])

        response = self.client.post(
            url,
            self.team_data(
                self.fiscal.name,
                members=[str(self.manager.pk), str(self.other_analyst.pk)],
            ),
        )
        self.assertRedirects(response, reverse("team_list"), fetch_redirect_response=False)
        self.assertSetEqual(
            set(self.fiscal.members.values_list("pk", flat=True)),
            {self.manager.pk, self.other_analyst.pk},
        )
        response = self.client.get(url)
        choices = {
            str(choice.data["value"]): choice.data["selected"]
            for choice in response.context["form"]["members"]
        }
        self.assertFalse(choices[str(self.analyst.pk)])
        self.assertTrue(choices[str(self.other_analyst.pk)])
        self.client.force_login(self.analyst)
        self.assertEqual(
            self.client.get(reverse("company_detail", args=[self.company.pk])).status_code,
            404,
        )
        self.client.force_login(self.other_analyst)
        self.assertEqual(
            self.client.get(reverse("company_detail", args=[self.company.pk])).status_code,
            200,
        )

    def test_admin_can_check_and_uncheck_team_companies(self):
        self.client.force_login(self.admin)
        url = reverse("team_update", args=[self.fiscal.pk])
        response = self.client.get(url)
        self.assertContains(response, 'type="checkbox" name="companies"', count=2)
        choices = {
            str(choice.data["value"]): choice.data["selected"]
            for choice in response.context["form"]["companies"]
        }
        self.assertTrue(choices[str(self.company.pk)])
        self.assertFalse(choices[str(self.other_company.pk)])
        self.assertNotIn(str(self.foreign_company.pk), choices)

        response = self.client.post(
            url,
            self.team_data(self.fiscal.name, companies=[str(self.other_company.pk)]),
        )
        self.assertRedirects(response, reverse("team_list"), fetch_redirect_response=False)
        self.assertSetEqual(
            set(self.fiscal.companies.values_list("pk", flat=True)),
            {self.other_company.pk},
        )
        response = self.client.get(url)
        choices = {
            str(choice.data["value"]): choice.data["selected"]
            for choice in response.context["form"]["companies"]
        }
        self.assertFalse(choices[str(self.company.pk)])
        self.assertTrue(choices[str(self.other_company.pk)])
        self.client.force_login(self.analyst)
        self.assertEqual(
            self.client.get(reverse("company_detail", args=[self.company.pk])).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(reverse("company_detail", args=[self.other_company.pk])).status_code,
            200,
        )

        self.client.force_login(self.admin)
        data = self.team_data(self.fiscal.name)
        del data["companies"]
        response = self.client.post(url, data)
        self.assertRedirects(response, reverse("team_list"), fetch_redirect_response=False)
        self.assertFalse(self.fiscal.companies.exists())

    def test_manager_cannot_remove_all_members_from_their_team(self):
        self.client.force_login(self.manager)
        data = self.team_data(self.fiscal.name)
        del data["members"]
        response = self.client.post(reverse("team_update", args=[self.fiscal.pk]), data)
        self.assertEqual(response.status_code, 200)
        self.assertIn("members", response.context["form"].errors)
        self.assertTrue(self.fiscal.members.filter(pk=self.manager.pk).exists())

    def test_manager_can_manage_only_teams_in_their_segments_and_must_remain_member(self):
        self.client.force_login(self.manager)
        response = self.client.get(reverse("team_list"))
        self.assertContains(response, self.fiscal.name)
        self.assertNotContains(response, self.accounting.name)
        self.assertEqual(
            self.client.get(reverse("team_update", args=[self.accounting.pk])).status_code,
            404,
        )
        response = self.client.post(
            reverse("team_create"),
            self.team_data(
                "Manager Attempts Accounting",
                segment=ServiceTeam.Segment.ACCOUNTING,
            ),
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("segment", response.context["form"].errors)
        response = self.client.post(
            reverse("team_update", args=[self.fiscal.pk]),
            self.team_data(
                self.fiscal.name,
                members=[str(self.analyst.pk)],
            ),
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("members", response.context["form"].errors)
        self.fiscal.refresh_from_db()
        self.assertTrue(self.fiscal.members.filter(pk=self.manager.pk).exists())

    def test_manager_cannot_assign_company_outside_visible_set_or_other_office(self):
        self.client.force_login(self.manager)
        for company in (self.other_company, self.foreign_company):
            response = self.client.post(
                reverse("team_create"),
                self.team_data("Invalid assignment", companies=[str(company.pk)]),
            )
            self.assertEqual(response.status_code, 200)
            self.assertIn("companies", response.context["form"].errors)
            self.assertFalse(ServiceTeam.objects.filter(name="Invalid assignment").exists())

    def test_analyst_cannot_manage_teams_and_cannot_access_unassigned_companies(self):
        self.client.force_login(self.analyst)
        self.assertEqual(self.client.get(reverse("team_list")).status_code, 403)
        self.assertEqual(self.client.get(reverse("team_create")).status_code, 403)
        self.assertEqual(
            self.client.get(reverse("company_detail", args=[self.other_company.pk])).status_code,
            404,
        )

    def test_cross_office_team_relations_are_rejected_and_company_transfer_is_blocked(self):
        with self.assertRaises(ValidationError):
            ServiceTeamMembership(
                team=self.fiscal, user=create_test_user(
                    username="foreign-team-user", password="safe-password-2026",
                    office=self.other_office, role=User.Role.ANALYST,
                )
            ).full_clean()
        with self.assertRaises(ValidationError):
            ServiceTeamCompany(team=self.fiscal, company=self.foreign_company).full_clean()

        self.company.office = self.other_office
        with self.assertRaises(ValidationError):
            self.company.save()
        self.company.refresh_from_db()
        self.assertEqual(self.company.office_id, self.office.pk)

    def test_user_cannot_change_office_or_role_while_assigned_to_a_team(self):
        self.client.force_login(self.admin)
        response = self.client.post(
            reverse("user_update", args=[self.manager.pk]),
            {
                "username": self.manager.username,
                "first_name": self.manager.first_name,
                "last_name": self.manager.last_name,
                "email": self.manager.email,
                "office": str(self.office.pk),
                "role": User.Role.ADMIN,
                "status": str(self.manager.status_id),
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("role", response.context["form"].errors)
        self.manager.refresh_from_db()
        self.assertEqual(self.manager.role, User.Role.MANAGER)
