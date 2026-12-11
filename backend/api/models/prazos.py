"""
    `backend/api/models/prazos.py`

    Funções de prazo usadas como `default=` de campos de modelo.

    Ficam em um módulo próprio (e não em `Emprestimo.py`) porque, em
    `api/models/__init__.py`, a classe `Emprestimo` sombreia o módulo de mesmo
    nome. O caminho `api.models.Emprestimo.default_data_prevista`, gravado nas
    migrations, apontaria para o método da classe e não para a função, e o
    `makemigrations --check` acusaria uma mudança que nunca some.
"""
from datetime import timedelta

from django.utils.timezone import now


def default_data_prevista():
    """Prazo padrão de devolução: 7 dias a partir de hoje."""
    return now().date() + timedelta(days=7)
