"""Testes de `/api/associados/`: cadastro público, permissões, busca e ativação."""
from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from api.models import Associado

from .helpers import SENHA, cliente_como, criar_associado

URL = "/api/associados/"


def _results(resp):
    return resp.data["results"] if isinstance(resp.data, dict) and "results" in resp.data else resp.data


class CadastroTests(TestCase):
    def payload(self, **extra):
        base = {
            "username": "novo",
            "email": "novo@example.com",
            "first_name": "Novo",
            "last_name": "Sócio",
            "password": SENHA,
            "password_confirmation": SENHA,
            "aniversario": "1995-05-05",
            "telefone": "51988887777",
        }
        base.update(extra)
        return base

    def test_cadastro_publico_cria_user_e_associado(self):
        resp = APIClient().post(URL, self.payload(), format="json")
        self.assertEqual(resp.status_code, 201, resp.data)
        self.assertTrue(Associado.objects.filter(user__username="novo").exists())

    def test_cadastro_nao_expoe_a_senha(self):
        resp = APIClient().post(URL, self.payload(), format="json")
        self.assertNotIn("password", str(resp.data).lower().replace("password_confirmation", ""))

    def test_senha_e_guardada_com_hash(self):
        APIClient().post(URL, self.payload(), format="json")
        user = User.objects.get(username="novo")
        self.assertNotEqual(user.password, SENHA)
        self.assertTrue(user.check_password(SENHA))

    def test_senhas_diferentes_sao_rejeitadas(self):
        resp = APIClient().post(URL, self.payload(password_confirmation="outra"), format="json")
        self.assertEqual(resp.status_code, 400)
        self.assertFalse(User.objects.filter(username="novo").exists())

    def test_username_duplicado_e_rejeitado(self):
        criar_associado("novo")
        resp = APIClient().post(URL, self.payload(), format="json")
        self.assertEqual(resp.status_code, 400)

    def test_usuario_recem_cadastrado_consegue_logar(self):
        client = APIClient()
        client.post(URL, self.payload(), format="json")
        resp = client.post("/api/auth/login/", {"username": "novo", "password": SENHA}, format="json")
        self.assertEqual(resp.status_code, 200)


class PermissoesTests(TestCase):
    def setUp(self):
        self.leitor = criar_associado("leitor")
        self.alvo = criar_associado("alvo")
        self.admin = criar_associado("admin", superuser=True)

    def test_listagem_exige_autenticacao(self):
        self.assertIn(APIClient().get(URL).status_code, (401, 403))

    def test_usuario_comum_lista_associados(self):
        self.assertEqual(cliente_como(self.leitor).get(URL).status_code, 200)

    def test_usuario_comum_nao_ve_associados_inativos(self):
        inativo = criar_associado("inativo", ativo=False)
        ids = {a["id"] for a in _results(cliente_como(self.leitor).get(URL))}
        self.assertNotIn(inativo.id, ids)

    def test_admin_ve_associados_inativos(self):
        inativo = criar_associado("inativo", ativo=False)
        ids = {a["id"] for a in _results(cliente_como(self.admin).get(URL))}
        self.assertIn(inativo.id, ids)

    def test_usuario_comum_nao_desativa_ninguem(self):
        resp = cliente_como(self.leitor).post(f"{URL}{self.alvo.id}/deactivate/")
        self.assertEqual(resp.status_code, 403)
        self.alvo.user.refresh_from_db()
        self.assertTrue(self.alvo.user.is_active)

    def test_admin_desativa_e_reativa(self):
        api = cliente_como(self.admin)
        self.assertEqual(api.post(f"{URL}{self.alvo.id}/deactivate/").status_code, 200)
        self.alvo.user.refresh_from_db()
        self.assertFalse(self.alvo.user.is_active)
        self.assertEqual(api.post(f"{URL}{self.alvo.id}/activate/").status_code, 200)
        self.alvo.user.refresh_from_db()
        self.assertTrue(self.alvo.user.is_active)

    def test_usuario_comum_nao_apaga_associado(self):
        self.assertEqual(cliente_como(self.leitor).delete(f"{URL}{self.alvo.id}/").status_code, 403)


class MeEBuscaTests(TestCase):
    def setUp(self):
        self.maria = criar_associado("maria")
        criar_associado("joao")
        self.api = cliente_como(self.maria)

    def test_me_retorna_o_proprio_perfil(self):
        resp = self.api.get(f"{URL}me/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["id"], self.maria.id)

    def test_busca_por_nome(self):
        resp = self.api.get(f"{URL}search/", {"q": "joao"})
        self.assertEqual(resp.status_code, 200, getattr(resp, "data", None))
