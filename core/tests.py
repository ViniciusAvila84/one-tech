import csv
import os
from datetime import timedelta
from io import BytesIO, StringIO
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.contrib.staticfiles import finders
from django.core import mail
from django.core.exceptions import ValidationError
from django.http import HttpResponseRedirect
from django.core.management import call_command
from django.core.management.base import CommandError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import RequestFactory, TestCase
from django.urls import reverse
from django.templatetags.static import static
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from PIL import Image

from .middleware import SystemAuditMiddleware
from .models import Company, Status, SystemLog
from .views.system_logs import system_log_export


User = get_user_model()


def create_test_user(**kwargs):
    if kwargs.get("role", User.Role.ANALYST) != User.Role.SUPER_ADMIN:
        kwargs.setdefault(
            "company",
            Company.objects.create(name="Empresa de teste"),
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
        self.assertContains(response, "Status geral")
        self.assertContains(response, "Log do sistema")
        self.assertContains(response, "Painel")
        self.assertContains(response, "Módulos por atividade")
        self.assertContains(response, "Nenhuma obrigação cadastrada")
        self.assertNotContains(response, "Vértice Tecnologia")
        self.assertTrue(
            SystemLog.objects.filter(
                actor_id=str(user.pk),
                system_log="Login",
            ).exists()
        )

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


class CompanyRegistrationTests(TestCase):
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

        for route_name in ("company_list", "company_create"):
            with self.subTest(route_name=route_name):
                response = self.client.get(reverse(route_name))
                self.assertRedirects(
                    response,
                    f"{reverse('login')}?next={reverse(route_name)}",
                )

    def test_company_edit_page_requires_authentication(self):
        company = Company.objects.create(name="Empresa de Teste")
        self.client.logout()

        response = self.client.get(
            reverse("company_update", kwargs={"pk": company.pk})
        )

        self.assertRedirects(
            response,
            f"{reverse('login')}?next={reverse('company_update', kwargs={'pk': company.pk})}",
        )

    def test_only_registered_name_is_required(self):
        response = self.client.get(reverse("company_create"))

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
            reverse("company_create"),
            {
                "name": "Empresa de Teste",
                "user_log": "Cadastro inicial para validar o fluxo.",
            },
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Empresa de Teste")
        company = Company.objects.get(name="Empresa de Teste")
        self.assertEqual(company.postal_code, "")
        self.assertFalse(company.logo)
        self.assertEqual(company.status.code, "active")
        log = SystemLog.objects.get(
            actor_id=str(self.user.pk),
            system_log=f"Create empresa + {company.pk}",
        )
        self.assertEqual(log.user_log, "Cadastro inicial para validar o fluxo.")

    def test_company_can_be_edited(self):
        company = Company.objects.create(
            name="Nome anterior",
            city="Curitiba",
            state="PR",
        )

        response = self.client.post(
            reverse("company_update", kwargs={"pk": company.pk}),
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
        self.assertContains(response, "foi atualizada com sucesso")
        company.refresh_from_db()
        self.assertEqual(company.name, "Nome atualizado")
        self.assertEqual(company.city, "Florianópolis")
        self.assertEqual(company.state, "SC")
        self.assertEqual(company.status.code, "pending")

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

    def test_company_list_can_filter_and_sort_companies(self):
        old_company = Company.objects.create(
            name="Alfa Contábil",
            city="Porto Alegre",
            state="RS",
        )
        matching_company = Company.objects.create(
            name="Beta Contábil",
            city="Porto Alegre",
            state="RS",
        )
        Company.objects.create(
            name="Zeta Contábil",
            city="Curitiba",
            state="PR",
        )
        Company.objects.filter(pk=old_company.pk).update(
            created_at=timezone.now() - timedelta(days=5)
        )

        response = self.client.get(
            reverse("company_list"),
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
            list(response.context["companies"].values_list("name", flat=True)),
            [matching_company.name],
        )

        ordered_response = self.client.get(reverse("company_list"))
        self.assertEqual(
            list(ordered_response.context["companies"].values_list("name", flat=True)),
            [
                "Alfa Contábil",
                "Beta Contábil",
                "Zeta Contábil",
            ],
        )

    def test_company_logo_is_saved(self):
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
                    reverse("company_create"),
                    {"name": "Empresa com Logo", "logo": logo},
                    follow=True,
                )

                self.assertEqual(response.status_code, 200)
                company = Company.objects.get(name="Empresa com Logo")
                self.assertTrue(os.path.isfile(company.logo.path))
                self.assertTrue(
                    company.logo.name.startswith(
                        f"companies/{company.pk}/logos/"
                    )
                )


class PrivateFileAccessTests(TestCase):
    @staticmethod
    def _close_file_response(response):
        for closer in response._resource_closers:
            closer()
        response._resource_closers.clear()

    def setUp(self):
        self.company = Company.objects.create(name="Empresa dos arquivos")
        self.other_company = Company.objects.create(name="Outra empresa")
        self.company_user = create_test_user(
            username="company-photo-user",
            password="safe-password-2026",
            role=User.Role.ANALYST,
            company=self.company,
        )
        self.same_company_user = create_test_user(
            username="same-company-user",
            password="safe-password-2026",
            role=User.Role.ADMIN,
            company=self.company,
        )
        self.other_company_user = create_test_user(
            username="other-company-user",
            password="safe-password-2026",
            role=User.Role.ANALYST,
            company=self.other_company,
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
                        f"companies/{self.company.pk}/users/"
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

    def test_company_logos_are_company_scoped(self):
        with TemporaryDirectory() as media_root:
            with self.settings(MEDIA_ROOT=media_root):
                self.company.logo.save(
                    "logo.png",
                    self._uploaded_png("logo.png"),
                    save=True,
                )

                self.client.force_login(self.other_company_user)
                response = self.client.get(
                    reverse("company_logo", kwargs={"pk": self.company.pk})
                )
                self.assertEqual(response.status_code, 404)

                self.client.force_login(self.company_user)
                response = self.client.get(
                    reverse("company_logo", kwargs={"pk": self.company.pk})
                )
                self.assertEqual(response.status_code, 200)
                self._close_file_response(response)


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

    def test_company_admin_cannot_access_settings_routes(self):
        company_admin = create_test_user(
            username="company-settings-admin",
            password="safe-password-2026",
            role=User.Role.ADMIN,
        )
        self.client.force_login(company_admin)
        status = Status.objects.get(code="pending")
        routes = (
            ("company_list", {}),
            ("company_create", {}),
            (
                "company_update",
                {"pk": Company.objects.create(name="Empresa protegida").pk},
            ),
            ("status_list", {}),
            ("status_create", {}),
            ("status_update", {"pk": status.pk}),
        )

        for route_name, kwargs in routes:
            with self.subTest(route_name=route_name):
                response = self.client.get(reverse(route_name, kwargs=kwargs))
                self.assertEqual(response.status_code, 403)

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
        company = Company.objects.create(name="Empresa com acesso")
        other_company = Company.objects.create(name="Empresa sem acesso")
        company_admin = create_test_user(
            username="company-audit-admin",
            company=company,
            role=User.Role.ADMIN,
        )
        SystemLog.objects.create(
            actor_id=str(self.admin.pk),
            actor_name="Super Admin",
            company=company,
            system_log="Admin criou a empresa",
        )
        SystemLog.objects.create(
            actor_id=str(company_admin.pk),
            actor_name="company-audit-admin",
            company=company,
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
            company=other_company,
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
        self.assertTrue(all(log.company_id == company.pk for log in visible_logs))
        self.assertContains(response, "Ação da própria empresa")
        self.assertContains(response, "Admin criou a empresa")
        self.assertContains(response, "Login")
        self.assertNotContains(response, "Ação global")
        self.assertNotContains(response, "Ação de outra empresa")
        self.assertContains(response, reverse("system_log_export"))

    def test_company_admin_csv_export_is_scoped_and_formula_safe(self):
        company = Company.objects.create(name="Empresa CSV")
        other_company = Company.objects.create(name="Outra empresa CSV")
        company_admin = create_test_user(
            username="company-csv-admin",
            company=company,
            role=User.Role.ADMIN,
        )
        SystemLog.objects.create(
            actor_id=str(company_admin.pk),
            actor_name="Operador CSV",
            company=company,
            system_log="=SOMA(1;1)",
            user_log="Ação da empresa",
        )
        SystemLog.objects.create(
            actor_id="System",
            actor_name="Sistema",
            company=other_company,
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
            ["Operador CSV", "Empresa CSV", "'=SOMA(1;1)", "Ação da empresa"],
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
        self.assertEqual(log.company_id, user.company_id)


class UserManagementTests(TestCase):
    def setUp(self):
        self.company = Company.objects.create(name="Empresa principal")
        self.admin = create_test_user(
            username="user-manager",
            password="safe-password-2026",
            company=self.company,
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
            company_id=str(self.company.pk),
            stdout=StringIO(),
        )
        user = User.objects.get(username="cli-admin")

        self.assertEqual(user.company, self.company)
        self.assertTrue(user.must_change_password)

    def test_user_form_requires_company_and_limits_roles(self):
        response = self.client.get(reverse("user_create"))

        self.assertEqual(response.status_code, 200)
        form = response.context["form"]
        self.assertTrue(form.fields["company"].required)
        self.assertEqual(
            [
                value
                for value, label in form.fields["role"].choices
                if value
            ],
            [User.Role.ADMIN, User.Role.ANALYST],
        )
        self.assertNotContains(response, "Super Admin")

    def test_create_user_requires_first_login_password_change_and_logs_reason(self):
        other_company = Company.objects.create(name="Empresa não autorizada")
        response = self.client.post(
            reverse("user_create"),
            {
                "username": "ana.analista",
                "first_name": "Ana",
                "last_name": "Silva",
                "email": "ana@example.com",
                "company": str(other_company.pk),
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
        self.assertEqual(user.company, self.company)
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
            company=self.company,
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
            company=self.company,
            role=User.Role.ANALYST,
        )
        new_company = Company.objects.create(name="Nova empresa")
        response = self.client.post(
            reverse("user_update", kwargs={"pk": user.pk}),
            {
                "username": user.username,
                "first_name": "Analista",
                "last_name": "Teste",
                "email": "analista@example.com",
                "company": str(new_company.pk),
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
        self.assertEqual(user.company, self.company)
        self.assertEqual(user.role, User.Role.ANALYST)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.must_change_password)
        self.assertTrue(user.check_password("Previous-Password-2026!"))
        self.assertIn("role", response.context["form"].errors)

    def test_super_admin_can_promote_an_existing_analyst(self):
        user = create_test_user(
            username="promotable-analyst",
            password="safe-password-2026",
            company=self.company,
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
                "company": str(self.company.pk),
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

    def test_company_admin_only_lists_and_edits_own_company_users(self):
        own_user = create_test_user(
            username="own-company-user",
            password="safe-password-2026",
            company=self.company,
        )
        other_company = Company.objects.create(name="Outra empresa")
        other_user = create_test_user(
            username="other-company-user",
            password="safe-password-2026",
            company=other_company,
        )

        response = self.client.get(
            reverse("user_list"),
            {"company": str(other_company.pk)},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, own_user.username)
        self.assertNotContains(response, other_user.username)
        self.assertNotContains(response, 'name="company"')

        response = self.client.get(
            reverse("user_update", kwargs={"pk": other_user.pk}),
        )
        self.assertEqual(response.status_code, 404)

    def test_company_admin_cannot_access_django_admin(self):
        response = self.client.get("/admin/")

        self.assertEqual(response.status_code, 302)
        self.assertFalse(self.admin.is_staff)

    def test_company_admin_does_not_see_settings_in_navigation(self):
        response = self.client.get(reverse("home"))

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Configurações")
        self.assertNotContains(response, 'href="/empresas/"')

    def test_analyst_cannot_manage_users(self):
        analyst = create_test_user(
            username="restricted-analyst",
            password="safe-password-2026",
            company=self.company,
        )
        self.client.force_login(analyst)

        for route_name in ("user_list", "user_create"):
            with self.subTest(route_name=route_name):
                response = self.client.get(reverse(route_name))
                self.assertEqual(response.status_code, 403)
