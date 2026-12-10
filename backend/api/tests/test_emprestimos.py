"""Testes de `/api/emprestimos/`: criação, devolução, renovação e regras de negócio."""
from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from api.models import Emprestimo, Livro

from .helpers import cliente_como, criar_associado, criar_livro

URL = "/api/emprestimos/"


def _results(resp):
    return resp.data["results"] if isinstance(resp.data, dict) and "results" in resp.data else resp.data


class EmprestimoBase(TestCase):
    def setUp(self):
        self.gerente = criar_associado("gerente", staff=True)
        self.leitor = criar_associado("leitor")
        self.api = cliente_como(self.gerente)
        self.livro = criar_livro("L001")

    def emprestar(self, livro=None, associado=None, dias=14):
        livro = livro or self.livro
        associado = associado or self.leitor
        return self.api.post(
            URL,
            {
                "livro": livro.pk,
                "associado": associado.pk,
                "data_prevista": str(timezone.now().date() + timedelta(days=dias)),
            },
            format="json",
        )


class CriacaoTests(EmprestimoBase):
    def test_exige_autenticacao(self):
        from rest_framework.test import APIClient
        self.assertIn(APIClient().get(URL).status_code, (401, 403))

    def test_cria_emprestimo_e_marca_livro_como_emprestado(self):
        resp = self.emprestar()
        self.assertEqual(resp.status_code, 201, resp.data)
        self.livro.refresh_from_db()
        self.assertEqual(self.livro.status, Livro.Status.EMPRESTADO)

    def test_registra_quem_emprestou(self):
        resp = self.emprestar()
        self.assertEqual(resp.data["quem_emprestou"], self.gerente.pk)

    def test_livro_emprestado_nao_pode_ser_emprestado_de_novo(self):
        self.assertEqual(self.emprestar().status_code, 201)
        outro = criar_associado("outro")
        resp = self.emprestar(associado=outro)
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(Emprestimo.objects.count(), 1)

    def test_livro_perdido_nao_pode_ser_emprestado(self):
        perdido = criar_livro("L002", status=Livro.Status.PERDIDO)
        self.assertEqual(self.emprestar(livro=perdido).status_code, 400)
        self.assertEqual(Emprestimo.objects.count(), 0)

    def test_livro_inexistente_retorna_400(self):
        resp = self.api.post(URL, {"livro": "NAO-EXISTE", "associado": self.leitor.pk}, format="json")
        self.assertEqual(resp.status_code, 400)

    def test_data_prevista_e_opcional(self):
        """Sem `data_prevista` o empréstimo deve ser criado com um prazo padrão."""
        resp = self.api.post(
            URL, {"livro": self.livro.pk, "associado": self.leitor.pk}, format="json"
        )
        self.assertEqual(resp.status_code, 201, resp.data)
        self.assertIsNotNone(resp.data["data_prevista"])


class DevolucaoTests(EmprestimoBase):
    def setUp(self):
        super().setUp()
        self.emp_id = self.emprestar().data["id"]

    def test_devolver_libera_o_livro(self):
        resp = self.api.post(f"{URL}{self.emp_id}/devolver/")
        self.assertEqual(resp.status_code, 200, resp.data)
        self.livro.refresh_from_db()
        self.assertEqual(self.livro.status, Livro.Status.DISPONIVEL)

    def test_devolver_registra_data_e_responsavel(self):
        resp = self.api.post(f"{URL}{self.emp_id}/devolver/")
        self.assertEqual(resp.data["data_devolucao"], str(timezone.now().date()))
        self.assertEqual(resp.data["quem_devolveu"], self.gerente.pk)

    def test_nao_devolve_duas_vezes(self):
        self.api.post(f"{URL}{self.emp_id}/devolver/")
        self.assertEqual(self.api.post(f"{URL}{self.emp_id}/devolver/").status_code, 400)

    def test_livro_devolvido_pode_ser_emprestado_novamente(self):
        self.api.post(f"{URL}{self.emp_id}/devolver/")
        self.assertEqual(self.emprestar().status_code, 201)


class RenovacaoTests(EmprestimoBase):
    def setUp(self):
        super().setUp()
        self.emp = self.emprestar(dias=3).data

    def test_renovar_estende_o_prazo_em_7_dias(self):
        antes = Emprestimo.objects.get(pk=self.emp["id"]).data_prevista
        resp = self.api.post(f"{URL}{self.emp['id']}/renovar/")
        self.assertEqual(resp.status_code, 200, resp.data)
        depois = Emprestimo.objects.get(pk=self.emp["id"]).data_prevista
        self.assertEqual(depois - antes, timedelta(days=7))

    def test_nao_renova_emprestimo_devolvido(self):
        self.api.post(f"{URL}{self.emp['id']}/devolver/")
        self.assertEqual(self.api.post(f"{URL}{self.emp['id']}/renovar/").status_code, 400)


class ListagensTests(EmprestimoBase):
    def test_ativos_exclui_devolvidos(self):
        a = self.emprestar().data["id"]
        b = self.emprestar(livro=criar_livro("L002")).data["id"]
        self.api.post(f"{URL}{a}/devolver/")
        ids = {e["id"] for e in _results(self.api.get(f"{URL}ativos/"))}
        self.assertEqual(ids, {b})

    def test_atrasados_traz_so_vencidos_e_nao_devolvidos(self):
        vencido = self.emprestar(dias=14).data["id"]
        Emprestimo.objects.filter(pk=vencido).update(
            data_prevista=timezone.now().date() - timedelta(days=1)
        )
        self.emprestar(livro=criar_livro("L002"), dias=14)  # em dia
        ids = {e["id"] for e in _results(self.api.get(f"{URL}atrasados/"))}
        self.assertEqual(ids, {vencido})


class RemocaoTests(EmprestimoBase):
    def test_emprestimos_nao_podem_ser_removidos(self):
        emp_id = self.emprestar().data["id"]
        resp = self.api.delete(f"{URL}{emp_id}/")
        self.assertEqual(resp.status_code, 403)
        self.assertTrue(Emprestimo.objects.filter(pk=emp_id).exists())
