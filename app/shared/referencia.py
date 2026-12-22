"""Referências no padrão ABNT NBR 6023 (R14)."""

from dataclasses import dataclass
from datetime import date

_SUFIXOS = frozenset({"filho", "júnior", "junior", "neto", "sobrinho"})
_MESES = ("jan.", "fev.", "mar.", "abr.", "maio", "jun.", "jul.", "ago.", "set.", "out.", "nov.", "dez.")
_DISSERTACAO = (
    "Dissertação (Mestrado Profissional em Gestão de Riscos e Desastres Naturais na Amazônia) – "
    "Instituto de Geociências, Universidade Federal do Pará, Belém"
)


@dataclass(frozen=True)
class Referencia:
    texto: str
    destaque: str
    """Trecho que a tela põe em itálico."""


def _autor(nome: str) -> str:
    partes = nome.split()
    if len(partes) == 1:
        return partes[0].upper()
    tamanho = 2 if len(partes) > 2 and partes[-1].lower() in _SUFIXOS else 1
    return f"{' '.join(partes[-tamanho:]).upper()}, {' '.join(partes[:-tamanho])}"


def _autoria(autores: list[str]) -> str:
    if len(autores) > 3:
        return f"{_autor(autores[0])} et al."
    return "; ".join(_autor(autor) for autor in autores)


def _frase(texto: str) -> str:
    return texto if texto.endswith((".", "?", "!")) else f"{texto}."


def referencia_trabalho(
    autores: list[str], titulo: str, ano: int, natureza: str, tipo_nome: str, link: str | None, acesso_em: date
) -> Referencia:
    inicio = f"{_frase(_autoria(autores))} {_frase(titulo)} {ano}."
    if natureza == "dissertacao":
        texto = f"{inicio} {_DISSERTACAO}, {ano}."
    else:
        texto = f"{inicio} {_frase(tipo_nome)}"
        if link:
            acesso = f"{acesso_em.day} {_MESES[acesso_em.month - 1]} {acesso_em.year}"
            texto += f" Disponível em: <{link}>. Acesso em: {acesso}."
    return Referencia(texto=texto, destaque=titulo)


def referencia_produto(autores: list[str], nome: str, versao: str | None, ano: int, tipo_nome: str) -> Referencia:
    """Referência do produto: sem data própria, vale o ano do trabalho."""
    partes = [_frase(_autoria(autores)), _frase(nome)]
    if versao:
        partes.append(_frase(f"Versão {versao}"))
    partes += [f"Belém: PPGGRD/UFPA, {ano}.", _frase(tipo_nome)]
    return Referencia(texto=" ".join(partes), destaque=nome)
