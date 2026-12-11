"""
    `backend/api/tests/helpers.py`

    Funções de apoio compartilhadas pelos testes: criação de usuários,
    associados e livros, e um cliente de API já autenticado.
"""
from datetime import date

from django.contrib.auth.models import User
from rest_framework.test import APIClient

from api.models import Associado, Livro

SENHA = "senha-de-teste-123"


def criar_associado(username="maria", *, staff=False, ativo=True, superuser=False):
    """Cria um `User` e o `Associado` (perfil) vinculado a ele."""
    user = User.objects.create_user(
        username=username,
        password=SENHA,
        email=f"{username}@example.com",
        first_name=username.capitalize(),
        last_name="Teste",
        is_staff=staff or superuser,
        is_superuser=superuser,
        is_active=ativo,
    )
    return Associado.objects.create(
        user=user,
        aniversario=date(1990, 1, 1),
        telefone="51999999999",
    )


def criar_livro(id="L001", titulo="Dom Casmurro", autor="Machado de Assis",
                ano=1899, status=Livro.Status.DISPONIVEL):
    return Livro.objects.create(id=id, titulo=titulo, autor=autor, ano=ano, status=status)


def cliente_como(associado):
    """
    Cliente de API autenticado como `associado`, sem passar pelo login.

    Usa `force_authenticate`, que ignora a autenticação por cookie. Assim os
    testes de livros, empréstimos etc. não dependem do fluxo de login, que
    tem os seus próprios testes em `test_auth.py`.
    """
    client = APIClient()
    client.force_authenticate(user=associado.user)
    return client


def cliente_como_usuario(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client
