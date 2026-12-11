"""
    Testes de autenticação por JWT em cookies HttpOnly.

    Cobrem login, `me`, logout e renovação do token (`refresh`).
"""
from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken

from .helpers import SENHA, criar_associado

LOGIN = "/api/auth/login/"
LOGOUT = "/api/auth/logout/"
REFRESH = "/api/auth/refresh/"
ME = "/api/auth/me/"


class LoginTests(TestCase):
    def setUp(self):
        self.associado = criar_associado("maria")
        self.client = APIClient()

    def _login(self, username="maria", password=SENHA):
        return self.client.post(
            LOGIN, {"username": username, "password": password}, format="json"
        )

    def test_login_valido_retorna_o_associado(self):
        resp = self._login()
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["user"]["id"], self.associado.id)
        self.assertEqual(resp.data["user"]["user"]["username"], "maria")

    def test_login_valido_define_cookies_httponly(self):
        resp = self._login()
        for nome in ("access_token", "refresh_token"):
            self.assertIn(nome, resp.cookies)
            self.assertTrue(resp.cookies[nome]["httponly"], f"{nome} deve ser HttpOnly")

    def test_tokens_nao_aparecem_no_corpo_da_resposta(self):
        resp = self._login()
        corpo = str(resp.data)
        self.assertNotIn(resp.cookies["access_token"].value, corpo)
        self.assertNotIn(resp.cookies["refresh_token"].value, corpo)

    def test_senha_errada_retorna_400_sem_cookies(self):
        resp = self._login(password="errada")
        self.assertEqual(resp.status_code, 400)
        self.assertNotIn("access_token", resp.cookies)

    def test_usuario_inexistente_retorna_400(self):
        self.assertEqual(self._login(username="ninguem").status_code, 400)

    def test_usuario_inativo_nao_consegue_entrar(self):
        criar_associado("inativo", ativo=False)
        resp = self._login(username="inativo")
        self.assertEqual(resp.status_code, 400)
        self.assertNotIn("access_token", resp.cookies)

    def test_campos_obrigatorios(self):
        resp = self.client.post(LOGIN, {"username": "maria"}, format="json")
        self.assertEqual(resp.status_code, 400)

    def test_usuario_sem_perfil_de_associado_retorna_404(self):
        User.objects.create_user("semperfil", password=SENHA)
        resp = self._login(username="semperfil")
        self.assertEqual(resp.status_code, 404)


class MeTests(TestCase):
    def setUp(self):
        self.associado = criar_associado("maria")
        self.client = APIClient()

    def test_sem_cookie_retorna_401(self):
        self.assertEqual(self.client.get(ME).status_code, 401)

    def test_com_cookie_do_login_retorna_o_perfil(self):
        self.client.post(LOGIN, {"username": "maria", "password": SENHA}, format="json")
        resp = self.client.get(ME)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["user"]["username"], "maria")
        self.assertEqual(resp.data["nome_completo"], "Maria Teste")

    def test_cookie_com_token_invalido_retorna_401(self):
        self.client.cookies["access_token"] = "isto-nao-e-um-jwt"
        self.assertEqual(self.client.get(ME).status_code, 401)


class LogoutTests(TestCase):
    def setUp(self):
        self.associado = criar_associado("maria")
        self.client = APIClient()
        self.client.post(LOGIN, {"username": "maria", "password": SENHA}, format="json")

    def test_logout_apaga_os_cookies_e_retorna_204(self):
        resp = self.client.post(LOGOUT)
        self.assertEqual(resp.status_code, 204)
        for nome in ("access_token", "refresh_token"):
            self.assertEqual(resp.cookies[nome].value, "")
            self.assertEqual(resp.cookies[nome]["max-age"], 0)

    def test_logout_coloca_o_refresh_token_na_lista_de_bloqueio(self):
        self.assertEqual(BlacklistedToken.objects.count(), 0)
        self.client.post(LOGOUT)
        self.assertEqual(BlacklistedToken.objects.count(), 1)

    def test_refresh_token_nao_funciona_depois_do_logout(self):
        refresh = self.client.cookies["refresh_token"].value
        self.client.post(LOGOUT)
        outro = APIClient()
        outro.cookies["refresh_token"] = refresh
        self.assertEqual(outro.post(REFRESH).status_code, 401)

    def test_logout_exige_autenticacao(self):
        self.assertEqual(APIClient().post(LOGOUT).status_code, 401)


class RefreshTests(TestCase):
    def setUp(self):
        self.associado = criar_associado("maria")
        self.client = APIClient()
        self.client.post(LOGIN, {"username": "maria", "password": SENHA}, format="json")

    def test_sem_cookie_retorna_401(self):
        self.assertEqual(APIClient().post(REFRESH).status_code, 401)

    def test_token_invalido_retorna_401(self):
        outro = APIClient()
        outro.cookies["refresh_token"] = "lixo"
        self.assertEqual(outro.post(REFRESH).status_code, 401)

    def test_renova_os_cookies(self):
        antigo = self.client.cookies["refresh_token"].value
        resp = self.client.post(REFRESH)
        self.assertEqual(resp.status_code, 200)
        self.assertIn("access_token", resp.cookies)
        self.assertNotEqual(resp.cookies["refresh_token"].value, antigo)

    def test_novo_token_pertence_ao_mesmo_usuario(self):
        self.client.post(REFRESH)
        resp = self.client.get(ME)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["user"]["username"], "maria")

    def test_refresh_antigo_e_rejeitado_depois_da_rotacao(self):
        antigo = self.client.cookies["refresh_token"].value
        self.assertEqual(self.client.post(REFRESH).status_code, 200)
        reutilizado = APIClient()
        reutilizado.cookies["refresh_token"] = antigo
        self.assertEqual(reutilizado.post(REFRESH).status_code, 401)
