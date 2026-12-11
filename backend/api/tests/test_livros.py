"""Testes de `/api/livros/`: listagem, filtros por ação e permissões de escrita."""
from django.test import TestCase
from rest_framework.test import APIClient

from api.models import Livro

from .helpers import cliente_como, criar_associado, criar_livro

URL = "/api/livros/"


def _ids(resp):
    dados = resp.data["results"] if isinstance(resp.data, dict) and "results" in resp.data else resp.data
    return {item["id"] for item in dados}


class LivroLeituraTests(TestCase):
    def setUp(self):
        self.leitor = cliente_como(criar_associado("leitor"))
        criar_livro("L001", status=Livro.Status.DISPONIVEL)
        criar_livro("L002", titulo="Outro", status=Livro.Status.EMPRESTADO)

    def test_listagem_exige_autenticacao(self):
        self.assertIn(APIClient().get(URL).status_code, (401, 403))

    def test_usuario_autenticado_lista_livros(self):
        resp = self.leitor.get(URL)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(_ids(resp), {"L001", "L002"})

    def test_detalhe_do_livro(self):
        resp = self.leitor.get(f"{URL}L001/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["titulo"], "Dom Casmurro")

    def test_disponiveis_so_traz_livros_disponiveis(self):
        self.assertEqual(_ids(self.leitor.get(f"{URL}disponiveis/")), {"L001"})

    def test_emprestados_so_traz_livros_emprestados(self):
        self.assertEqual(_ids(self.leitor.get(f"{URL}emprestados/")), {"L002"})


class LivroEscritaTests(TestCase):
    PAYLOAD = {"id": "L100", "titulo": "Novo", "autor": "Alguém", "ano": 2020,
               "status": "DISPONIVEL"}

    def setUp(self):
        self.leitor = cliente_como(criar_associado("leitor"))
        self.staff = cliente_como(criar_associado("gerente", staff=True))

    def test_leitor_nao_cria_livro(self):
        self.assertEqual(self.leitor.post(URL, self.PAYLOAD, format="json").status_code, 403)
        self.assertFalse(Livro.objects.filter(pk="L100").exists())

    def test_staff_cria_livro(self):
        resp = self.staff.post(URL, self.PAYLOAD, format="json")
        self.assertEqual(resp.status_code, 201, resp.data)
        self.assertTrue(Livro.objects.filter(pk="L100").exists())

    def test_leitor_nao_edita_livro(self):
        criar_livro("L001")
        resp = self.leitor.patch(f"{URL}L001/", {"titulo": "Hackeado"}, format="json")
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(Livro.objects.get(pk="L001").titulo, "Dom Casmurro")

    def test_staff_edita_livro(self):
        criar_livro("L001")
        resp = self.staff.patch(f"{URL}L001/", {"titulo": "Editado"}, format="json")
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertEqual(Livro.objects.get(pk="L001").titulo, "Editado")

    def test_leitor_nao_apaga_livro(self):
        criar_livro("L001")
        self.assertEqual(self.leitor.delete(f"{URL}L001/").status_code, 403)
        self.assertTrue(Livro.objects.filter(pk="L001").exists())

    def test_staff_apaga_livro(self):
        criar_livro("L001")
        self.assertEqual(self.staff.delete(f"{URL}L001/").status_code, 204)
        self.assertFalse(Livro.objects.filter(pk="L001").exists())
