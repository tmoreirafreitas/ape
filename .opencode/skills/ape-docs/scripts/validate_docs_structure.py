#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Valida a ESTRUTURA de `docs/` contra o padrao da skill `ape-docs`.

Uso:
    python .opencode/skills/ape-docs/scripts/validate_docs_structure.py docs
    python .opencode/skills/ape-docs/scripts/validate_docs_structure.py --json docs

O portao de sintaxe (`validate_mermaid.py`) responde "o diagrama renderiza?". Este responde
"o documento esta no lugar certo, no grain certo, e esta indexado?". Os dois fecham juntos:
sem 0 erros nos dois a documentacao nao e entregue.

Regras conferidas (o padrao esta em `ape-docs/SKILL.md`, secao "Estrutura padrao"):

  ERRO  - documento obrigatorio ausente (README indice, arquitetura/c4.md, banco/mer.md,
          banco/der.md, negocio/{visao,glossario,regras,jornadas}.md, fluxos/<fluxo>.md)
  ERRO  - nome/caminho legado: `dados/` (=> `banco/`), `fluxos.md` agregado ou
          `arquitetura/fluxos.md` (=> `fluxos/<caso-de-uso>.md`), `produto/glossario.md`
          (=> `negocio/glossario.md`)
  ERRO  - dois fluxos no mesmo arquivo (`>= 2 sequenceDiagram` em um `fluxos/*.md`) -
          um arquivo por caso de uso
  ERRO  - nome de fluxo fora do kebab-case (`login-de-usuario.md`, nao `LoginUsuario.md`)
  ERRO  - `README.md` ausente, link do indice quebrado, ou documento de `docs/` que o
          indice nao lista (doc existente e nao indexado = doc invisivel)
  AVISO - pasta nova em `docs/` (confirmar o territorio: `adr/` e da `ape-arquitetura`,
          `engenharia/` da `ape-constitution`, `produto/` da `ape-backlog`/`ape-story`)

Saida 1 = portao fechado (ha erros). Saida 0 = estrutura ok.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

# Documentos obrigatorios do padrao (caminhos relativos a docs/).
OBRIGATORIOS = [
    "README.md",
    "arquitetura/c4.md",
    "banco/mer.md",
    "banco/der.md",
    "negocio/visao.md",
    "negocio/glossario.md",
    "negocio/regras.md",
    "negocio/jornadas.md",
]

# Territorio de outras especialistas: ficam em docs/, a ape-docs indexa e nao edita.
TERRITORIO_DE_OUTRAS_SKILLS = {"adr", "engenharia", "produto"}

# Pastas/arquivos que existiram antes do padrao: sempre erro, com o caminho certo.
LEGADO = {
    "dados": "use `banco/` (mer.md, der.md) - `dados/` e o nome antigo",
    "produto/glossario.md": "o glossario vive em `negocio/glossario.md`",
    "arquitetura/fluxos.md": "fluxo tecnico nao mora em arquitetura/: um arquivo por caso de "
                             "uso em `fluxos/<caso-de-uso>.md`",
    "fluxos.md": "fluxo tecnico nao mora em `fluxos.md`: um arquivo por caso de uso em "
                 "`fluxos/<caso-de-uso>.md`",
}

KEBAB = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*\.md$")
LINK = re.compile(r"\[[^\]]*\]\(([^)#]+)(?:#[^)]*)?\)")


def relatorio_para_caminhos(docs: Path):
    """(problemas, arquivos) de docs/: problemas = [(severidade, onde, mensagem)]."""
    problemas, arquivos = [], sorted(p for p in docs.rglob("*.md"))
    presentes = {p.relative_to(docs).as_posix() for p in arquivos}
    pastas = {p.relative_to(docs).parts[0] for p in arquivos if len(p.relative_to(docs).parts) > 1}

    for pasta, motivo in LEGADO.items():
        if (pasta in pastas or pasta in presentes) or any(f.startswith(pasta + "/") for f in presentes):
            problemas.append(("erro", pasta, f"caminho legado: {motivo}"))

    for obrigatorio in OBRIGATORIOS:
        if obrigatorio not in presentes:
            problemas.append(("erro", obrigatorio, "documento obrigatorio do padrao ausente"))

    problemas += checa_fluxos(docs, presentes)
    problemas += checa_indice(docs, presentes)

    conhecidos = {"arquitetura", "banco", "fluxos", "negocio"} | TERRITORIO_DE_OUTRAS_SKILLS
    for pasta in sorted(pastas - conhecidos - set(LEGADO)):
        problemas.append(("aviso", pasta, "pasta nova em docs/: confirme o territorio (a `ape-docs` e dona de "
                                          "arquitetura/, banco/, fluxos/, negocio/; o indice do README e obrigatorio)"))
    return problemas, arquivos


def checa_fluxos(docs: Path, presentes: set):
    """Um arquivo por caso de uso, kebab-case, nunca um `fluxos.md` agregado."""
    problemas = []
    for caminho in sorted(f for f in presentes if Path(f).parent.name == "fluxos" or f == "fluxos.md"):
        arquivo = docs / caminho
        if caminho == "fluxos.md" or Path(caminho).parent.name != "fluxos":
            problemas.append(("erro", caminho, "fluxos agregado: cada caso de uso e um arquivo "
                                               "`fluxos/<caso-de-uso>.md`"))
            continue
        if not KEBAB.match(Path(caminho).name):
            problemas.append(("erro", caminho, "nome de fluxo fora do kebab-case "
                                               "(ex.: `cadastro-de-profissional.md`)"))
        cabecalhos = tipos_de_blocos(arquivo)
        sequencias = cabecalhos.count("sequenceDiagram")
        if sequencias >= 2:
            problemas.append(("erro", caminho, f"{sequencias} `sequenceDiagram` no mesmo arquivo - "
                                               "mais de um caso de uso aqui: divida em um arquivo por fluxo"))
        if not cabecalhos:
            problemas.append(("aviso", caminho, "arquivo de fluxo sem diagrama (fluxo tecnico e sequenceDiagram/flowchart)"))
    return problemas


def checa_indice(docs: Path, presentes: set):
    """README.md existe, nao tem link quebrado e lista todo documento de docs/."""
    readme = docs / "README.md"
    if not readme.is_file():
        return [("erro", "README.md", "indice ausente: docs/README.md e o ponto de entrada da documentacao")]

    problemas, texto = [], readme.read_text(encoding="utf-8-sig")
    for alvo in LINK.findall(texto):
        if alvo.startswith(("http://", "https://", "mailto:")):
            continue
        if not (docs / alvo.replace("%20", " ")).exists():
            problemas.append(("erro", f"README.md -> {alvo}", "link do indice aponta para arquivo inexistente"))

    for caminho in sorted(presentes - {"README.md"}):
        nome = Path(caminho).name
        # basta o indice citar o caminho (link markdown ou code span); o leitor navega pelo README
        if caminho not in texto and nome not in texto:
            problemas.append(("erro", caminho, "documento existe mas o README nao o indexa (doc nao indexado e doc invisivel)"))
    return problemas


def tipos_de_blocos(arquivo: Path):
    """Cabecalhos dos blocos ```mermaid do arquivo (mesma leitura do validate_mermaid)."""
    tipos, bloco, dentro = [], [], False
    for linha in arquivo.read_text(encoding="utf-8-sig").splitlines():
        if linha.strip().startswith("```"):
            if dentro:
                tipos.append(cabecalho(bloco))
                bloco, dentro = [], False
            else:
                dentro = True
            continue
        if dentro:
            bloco.append(linha)
    return tipos


def cabecalho(bloco):
    """1a linha nao vazia do bloco: o tipo do diagrama (`sequenceDiagram`, `C4Container`...)."""
    for linha in bloco:
        if linha.strip():
            return linha.strip().split()[0].split("(")[0]
    return ""


def main():
    parser = argparse.ArgumentParser(description="Valida a estrutura de docs/ contra o padrao da ape-docs")
    parser.add_argument("entradas", nargs="+", help="a pasta docs/ (ou arquivos .md para confere-los)")
    parser.add_argument("--json", action="store_true", help="saidar em JSON (para portao automatizado)")
    args = parser.parse_args()

    relatorio, erros, avisos, blocos = [], 0, 0, 0
    for entrada in args.entradas:
        caminho = Path(entrada)
        docs = caminho if caminho.is_dir() else caminho.parent
        problemas, arquivos = relatorio_para_caminhos(docs)
        erros += sum(1 for p in problemas if p[0] == "erro")
        avisos += sum(1 for p in problemas if p[0] == "aviso")
        blocos = len(arquivos)
        relatorio.append(f"\n{docs}  ({len(arquivos)} documento(s) .md)")
        for severidade, onde, msg in problemas:
            relatorio.append(f"  {severidade.upper():5} {onde}: {msg}")
        if args.json:
            print(json.dumps({"docs": str(docs), "documentos": blocos,
                              "problemas": [{"severidade": s, "onde": o, "mensagem": m}
                                            for s, o, m in problemas]}, ensure_ascii=False))

    if not args.json:
        print("\n".join(relatorio))
        print(f"\n{blocos} documento(s) · {erros} erro(s) · {avisos} aviso(s)")
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main())
