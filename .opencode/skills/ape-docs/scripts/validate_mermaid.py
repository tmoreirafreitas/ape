#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Portão de sintaxe Mermaid do APE — nenhum diagrama quebrado sai para a documentação.

Diagrama que não renderiza é **bug de documentação**. Este script é o portão que impede
isso: extrai os blocos ```mermaid dos Markdowns e aponta, com arquivo e linha, o que o
Mermaid não perdoa.

As regras não são palpite: cada uma foi conferida contra o parser real do Mermaid 11/12
e contra o renderizador do Kroki (o Mermaid lê `;` como fim de instrução, e um alias C4
não declarado passa no parse e só explode no render).

Uso:
    python validate_mermaid.py <arquivo.md|pasta> [...]   # checagens estáticas
    python validate_mermaid.py --render <arquivo.md> ...  # + render real no kroki.io (rede)
    python validate_mermaid.py --node <arquivo.md> ...    # + mermaid.parse local (npm i mermaid)
    python validate_mermaid.py --json <arquivo.md> ...    # saída para máquina

Saída: ERRO (o diagrama quebra) e AVISO (renderiza hoje, mas é frágil).
Exit code 1 quando há erro — é assim que o portão fecha o fluxo.

Sem dependências: só a biblioteca padrão do Python 3.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import subprocess
import sys
import urllib.error
import urllib.request

# --------------------------------------------------------------------- gramática conhecida
C4_TYPES = ("C4Context", "C4Container", "C4Component", "C4Dynamic", "C4Deployment")
OTHER_TYPES = (
    "sequenceDiagram", "classDiagram", "erDiagram", "stateDiagram-v2", "stateDiagram",
    "journey", "gantt", "pie", "mindmap", "timeline", "quadrantChart", "xychart-beta",
    "requirementDiagram", "gitGraph", "packet", "block-beta", "architecture-beta",
    "venn", "radar", "treemap", "ishikawa", "kanban", "flowchart", "graph",
)
# cabeçalhos reconhecidos; os mais longos primeiro para casar `stateDiagram-v2` antes de `stateDiagram`
HEADERS = tuple(sorted(C4_TYPES + OTHER_TYPES, key=len, reverse=True))

SEQUENCE_BLOCKS = ("alt", "opt", "loop", "par", "critical", "break", "rect", "box", "menu")
FLOW_TYPES = ("flowchart", "graph")

# macros que só existem no C4-PlantUML — no Mermaid elas quebram o render
PLANTUML_ONLY = (
    "@startuml", "@enduml", "!include", "!theme", "SHOW_LEGEND", "LAYOUT_WITH_LEGEND",
    "AddElementTag", "AddRelTag", "$tags", "$sprite", "Lay_U", "Lay_Up", "Lay_D",
    "Lay_Down", "Lay_L", "Lay_R", "Lay_Distance", "LAYOUT_TOP_DOWN", "LAYOUT_LEFT_RIGHT",
    "LAYOUT_LANDSCAPE", "LAYOUT_AS_SKETCH", "Boundary_End", "SHOW_PERSON_SPRITE",
    "SHOW_PERSON_PORTRAIT", "HIDE_STEREOTYPE", "SetPropertyHeader", "AddProperty",
    "C4_Sequence",
)

# elementos C4: o 1º argumento declara o alias
C4_DECLARE = (
    "Person", "Person_Ext", "System", "SystemDb", "SystemQueue", "System_Ext",
    "SystemDb_Ext", "SystemQueue_Ext", "Container", "ContainerDb", "ContainerQueue",
    "Container_Ext", "ContainerDb_Ext", "ContainerQueue_Ext", "Component", "ComponentDb",
    "ComponentQueue", "Component_Ext", "ComponentDb_Ext", "ComponentQueue_Ext",
    "Boundary", "Enterprise_Boundary", "System_Boundary", "Container_Boundary",
    "Deployment_Node", "Node_TL", "Node_BL", "Node_TR", "Node_BR", "Node_L", "Node_R",
    "Node_T", "Node_B", "Node",
)
# relacionamentos C4: todo alias referenciado precisa estar declarado
C4_REL_2 = ("Rel", "Rel_U", "Rel_Up", "Rel_D", "Rel_Down", "Rel_L", "Rel_Left", "Rel_R",
            "Rel_Right", "Rel_Back", "BiRel")
C4_STYLE_2 = ("UpdateRelStyle",)
C4_STYLE_1 = ("UpdateElementStyle",)
C4_COMPOSTOS = C4_DECLARE + C4_REL_2 + C4_STYLE_1 + C4_STYLE_2

FENCE = re.compile(r"^\s*(`{3,}|~{3,})\s*mermaid\s*$", re.IGNORECASE)
ENTITY = re.compile(r"&(?:[#]?[0-9A-Za-z]+);")
# macro C4: `Rel(a, b, "x")` ou boundary `System_Boundary(c, "X") {`
MACRO = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*\((.*)\)\s*\{?\s*$")
NAME = r"[A-Za-z_][A-Za-z0-9_]*"
ER_ATTR = re.compile(r'^\s*[\w"]+\s*\{\s*$')
ER_COMMENT = re.compile(r'"[^"]*"')


# ---------------------------------------------------------------------------- extração
def extrair_blocos(caminho: pathlib.Path):
    """Blocos ```mermaid do arquivo: (linha_ini, linha_fim, corpo, fecha).

    `corpo` é [(linha, texto)] — a numeração é do arquivo, para o erro apontar pro lugar certo.
    """
    # utf-8-sig: descarta o BOM, que senão gruda na 1ª linha e esconde o fence ```mermaid
    linhas = caminho.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    blocos, i = [], 0
    while i < len(linhas):
        abertura = FENCE.match(linhas[i])
        if not abertura:
            i += 1
            continue
        fecha = re.compile(r"^\s*" + re.escape(abertura.group(1)) + r"\s*$")
        corpo, j, fechado = [], i + 1, False
        while j < len(linhas):
            if fecha.match(linhas[j]):
                fechado = True
                break
            corpo.append((j + 1, linhas[j]))
            j += 1
        blocos.append((i + 1, j + 1, corpo, fechado))
        i = j + 1
    return blocos


# ------------------------------------------------------------------------------ helpers
def sem_comentario(linha: str) -> str:
    """Corta o comentário `%% ...` (até o fim da linha)."""
    idx = linha.find("%%")
    return linha if idx < 0 else linha[:idx]


def eh_comentario(linha: str) -> bool:
    return linha.strip().startswith("%%")


def fora_das_aspas(texto: str) -> str:
    """Some com o conteúdo entre aspas duplas — o que importa é a estrutura."""
    return ER_COMMENT.sub('""', texto)


def tipo_do_diagrama(corpo):
    """Cabeçalho = 1ª linha não vazia que não seja comentário/diretiva init."""
    for _, linha in corpo:
        if eh_comentario(linha) or not linha.strip():
            continue
        s = linha.strip()
        for cab in HEADERS:
            if s == cab or s.startswith((cab + " ", cab + "\t")):
                return cab
        return s.split()[0]
    return ""


def macro_da(linha: str):
    """(nome, argumentos) da macro C4 da linha, ou None."""
    return MACRO.match(sem_comentario(linha))


def linhas_de_macros(corpo, nomes):
    """[(linha, nome, args)] das linhas que chamam uma macro do conjunto `nomes`."""
    achados = []
    for ln, l in corpo:
        m = macro_da(l)
        if m and m.group(1) in nomes:
            achados.append((ln, m.group(1), m.group(2)))
    return achados


def aliases_de(args: str, posicoes=2):
    """Aliases (identificadores puros) nos primeiros `posicoes` argumentos."""
    partes = [p.strip() for p in args.split(",")][:posicoes]
    return [p for p in partes if re.fullmatch(NAME, p)]


# ------------------------------------------------------------------ checagens de sintaxe
# Cada checagem devolve [(severidade, linha, mensagem)]. Severidade: "erro" ou "aviso".

def checa_fence(ini, corpo, fecha):
    if not corpo:
        return [("erro", ini, "bloco mermaid vazio")]
    if not fecha:
        return [("erro", corpo[-1][0], "bloco mermaid não fechado (fence ``` sem par)")]
    return []


def checa_cabecalho(corpo):
    """Cabeçalho precisa ser um tipo conhecido, um só por bloco.

    O erro clássico: `C4Container("título", ...)` — macro que não existe no Mermaid
    (existiu num ADR deste projeto e virou errata de sintaxe).
    """
    problemas, tipo = [], tipo_do_diagrama(corpo)
    if tipo not in HEADERS:
        bruto = corpo[0][1].strip()
        macro = re.match(r"^(C4\w+)\s*\(", bruto)
        if macro:
            problemas.append(("erro", corpo[0][0],
                              f'cabeçalho `{macro.group(1)}("título", ...)` não existe no Mermaid — '
                              f"use `{macro.group(1)}` sozinho na 1ª linha e `title ...` na linha seguinte"))
        else:
            problemas.append(("erro", corpo[0][0],
                              f"cabeçalho de diagrama não reconhecido: `{bruto[:60]}` "
                              f"(use um de: {', '.join(HEADERS[:10])}...)"))
    cabeçalhos = [(ln, l) for ln, l in corpo
                  if re.match(r"^\s*(" + "|".join(HEADERS) + r")(\s|$)", l)]
    if len(cabeçalhos) > 1:
        problemas.append(("erro", cabeçalhos[1][0],
                          "mais de um diagrama no mesmo bloco — cada figura é um bloco ```mermaid próprio"))
    return problemas


def checa_macros_plantuml(corpo):
    """Macros do C4-PlantUML que o Mermaid não tem (`!include`, `SHOW_LEGEND`, `Lay_*`...)."""
    return [("erro", ln, f"`{palavra}` é C4-PlantUML e não existe no Mermaid — quebra o render")
            for ln, l in corpo for palavra in PLANTUML_ONLY if palavra in l]


def checa_ponto_e_virgula(corpo, tipo):
    """Regra nº 1 do APE: nenhum `;` dentro do bloco.

    O Mermaid trata `;` como FIM DE INSTRUÇÃO. Em `sequenceDiagram`/`journey` e no `title`
    do C4 isso derruba o parse na hora — e aspas não protegem. Dentro do texto de uma macro
    C4 ele ainda renderiza por acaso, mas é a mesma armadilha: aviso.
    """
    erros, avisos = [], []
    for ln, l in corpo:
        if eh_comentario(l):
            continue
        limpo = ENTITY.sub(" ", sem_comentario(l))
        if ";" not in limpo:
            continue
        m = macro_da(limpo)
        em_macro_c4 = bool(m) and m.group(1) in C4_COMPOSTOS
        if tipo in ("sequenceDiagram", "journey") or (tipo in C4_TYPES and not em_macro_c4):
            erros.append(ln)
        else:
            avisos.append(ln)

    problemas = []
    if erros:
        problemas.append(("erro", erros[0],
                          "ponto e vírgula é lido pelo Mermaid como FIM DE INSTRUÇÃO — nesta posição "
                          "quebra o parse (aspas não protegem). Troque por `,`, travessão ou ponto final"))
        if len(erros) > 1:
            problemas.append(("erro", erros[1], f"mesmo problema em {len(erros) - 1} outra(s) linha(s): "
                                                + ", ".join(str(x) for x in erros[1:])))
    if avisos:
        problemas.append(("aviso", avisos[0],
                          "ponto e vírgula renderiza nesta gramática hoje, mas é separador de instrução "
                          "no Mermaid — evite (linhas: " + ", ".join(map(str, avisos[:8])) + ")"))
    return problemas


def checa_aspas(corpo):
    """Aspas duplas desbalanceadas na linha fecham o argumento errado e quebram o bloco."""
    return [("erro", ln, "aspas duplas desbalanceadas nesta linha")
            for ln, l in corpo if not eh_comentario(l) and l.count('"') % 2]


def checa_chaves(corpo, tipo):
    """Chaves de `boundary`/`subgraph`/bloco de atributo precisam fechar."""
    if tipo == "erDiagram":
        # aqui só contam as chaves do bloco de atributos: a cardinalidade `||--o{` também usa `{`
        abre = sum(1 for _, l in corpo if ER_ATTR.match(sem_comentario(l)))
        fecha = sum(1 for _, l in corpo if re.match(r"^\s*\}\s*$", sem_comentario(l)))
    else:
        corpo_limpo = [fora_das_aspas(l) for _, l in corpo
                       if not eh_comentario(l) and not l.strip().startswith("%%{")]
        abre = sum(s.count("{") for s in corpo_limpo)
        fecha = sum(s.count("}") for s in corpo_limpo)
    if abre != fecha:
        return [("erro", corpo[-1][0],
                 f"chaves desbalanceadas no bloco ({abre} `{{` × {fecha} `}}`) "
                 "— boundary/subgraph/bloco sem `}` quebra o render")]
    return []


def checa_blocos_sequence(corpo):
    """Todo `alt`/`opt`/`loop`/... de `sequenceDiagram` tem o `end` correspondente."""
    abertos = [(ln, l) for ln, l in corpo
               if re.match(r"^(" + "|".join(SEQUENCE_BLOCKS) + r")\s+\S", sem_comentario(l).strip())]
    fechados = [ln for ln, l in corpo if re.match(r"^end\b", sem_comentario(l).strip())]
    if len(abertos) != len(fechados):
        return [("erro", corpo[-1][0],
                 f"`sequenceDiagram` com {len(abertos)} blocos (alt/loop/opt/...) e {len(fechados)} `end` "
                 "— toda estrutura precisa do `end`")]
    return []


def checa_aliases_c4(corpo):
    """Alias usado em `Rel`/estilo sem ter sido declarado: parse deixa passar, render não.

    Confirmado no renderizador real: `C4 rel "a" -> "zzz" references an unknown shape or boundary`.
    """
    declarados, duplicados = set(), []
    usados_rel, usados_estilo = {}, {}
    for ln, nome, args in linhas_de_macros(corpo, C4_COMPOSTOS + ("RelIndex",)):
        primeiro = args.strip().split(",")[0].strip().strip('"')
        if nome in C4_DECLARE:
            if primeiro in declarados:
                duplicados.append((ln, primeiro))
            declarados.add(primeiro)
        elif nome == "RelIndex":
            for a in aliases_de(args[args.index(",") + 1:]):
                usados_rel.setdefault(a, ln)
        elif nome in C4_REL_2:
            for a in aliases_de(args):
                usados_rel.setdefault(a, ln)
        elif nome in C4_STYLE_2:
            for a in aliases_de(args):
                usados_estilo.setdefault(a, ln)
        elif nome in C4_STYLE_1 and re.fullmatch(NAME, primeiro):
            usados_estilo.setdefault(primeiro, ln)

    problemas = [("erro", usados_rel[a],
                  f"relacionamento C4 referencia o alias `{a}`, que não foi declarado "
                  "(render falha: 'references an unknown shape or boundary')")
                 for a in sorted(usados_rel) if a not in declarados]
    problemas += [("aviso", ln, f"alias `{a}` declarado duas vezes — o 2º elemento sobrescreve o 1º")
                  for ln, a in duplicados]
    problemas += [("aviso", usados_estilo[a], f"estilo aplicado ao alias `{a}`, que não existe neste diagrama")
                  for a in sorted(usados_estilo) if a not in declarados]
    return problemas


def checa_rotulos_flow(corpo):
    """Label de `flowchart`/`graph` com caractere estrutural precisa de aspas.

    Ex.: `A[Cliente (PF)]` quebra; `A["Cliente (PF)"]` renderiza.
    """
    problemas = []
    for ln, l in corpo:
        if eh_comentario(l):
            continue
        s = sem_comentario(l)
        for rotulo in re.findall(r"\[([^\]\[]*)\]", s):
            if not rotulo.strip().startswith('"') and any(c in rotulo for c in "()|"):
                problemas.append(("erro", ln, f'label `[ {rotulo.strip()[:40]} ]` com parênteses/barra '
                                             'precisa de aspas: `["..."]`'))
        for rotulo in re.findall(r"\|([^|]*)\|", s):
            if not rotulo.strip().startswith('"') and any(c in rotulo for c in "()"):
                problemas.append(("erro", ln, f'rótulo de aresta `|{rotulo.strip()[:40]}|` precisa de aspas: '
                                              '`-->|"..."|`'))
        sub = re.match(r"^\s*subgraph\s+(.+?)\s*$", s)
        if sub and any(c in sub.group(1) for c in "()") and '"' not in sub.group(1):
            problemas.append(("erro", ln, f'rótulo de `subgraph` com parênteses precisa de aspas: '
                                          f'`subgraph id["{sub.group(1).strip()}"]`'))
    return problemas


def checa_er_diagrama(corpo):
    """`erDiagram`: identificadores ASCII e atributo na forma `tipo nome [PK|FK|UK] ["comentário"]`.

    Testado contra o renderizador: `uuid id FK PK`, `varchar 80 nome` e
    `varchar especialidade principal` são todos erro de parse.
    """
    problemas, dentro_de_bloco = [], 0
    for ln, l in corpo:
        if eh_comentario(l):
            continue
        s = sem_comentario(l).strip()
        if not s:
            continue
        if ER_ATTR.match(s):
            dentro_de_bloco += 1
            continue
        if re.match(r"^\s*\}\s*$", s):
            dentro_de_bloco = max(0, dentro_de_bloco - 1)
            continue
        for token in re.findall(r"\S+", fora_das_aspas(s)):
            if re.search(r"[^\x00-\x7F]", token):
                problemas.append(("erro", ln, f"`{token}` tem acento/caractere não-ASCII — em `erDiagram` "
                                              "entidade, tipo e atributo são identificadores ASCII sem espaço "
                                              "(o detalhe vai no rótulo/comentário entre aspas)"))
                break
        if dentro_de_bloco:
            tokens = re.findall(r'"[^"]*"|\S+', s)
            if not eh_forma_de_atributo(tokens):
                problemas.append(("erro", ln,
                                  f'atributo `{s[:60]}` fora da forma do `erDiagram`: '
                                  '`tipo nome [PK|FK|UK] ["comentário"]` — nome e tipo são uma palavra só, '
                                  "há uma única chave, e o detalhe vai no comentário entre aspas"))
    return problemas


def eh_forma_de_atributo(tokens) -> bool:
    def he_chave(t):
        return t.upper() in {"PK", "FK", "UK"}

    def he_comentario(t):
        return t.startswith('"')

    return (len(tokens) == 2
            or (len(tokens) == 3 and (he_chave(tokens[2]) or he_comentario(tokens[2])))
            or (len(tokens) == 4 and he_chave(tokens[2]) and he_comentario(tokens[3])))


def checar(ini, corpo, fecha):
    """Todas as checagens de um bloco: [(severidade, linha, mensagem)]."""
    problemas = checa_fence(ini, corpo, fecha)
    if not corpo:
        return problemas
    tipo = tipo_do_diagrama(corpo)
    problemas += checa_cabecalho(corpo) + checa_macros_plantuml(corpo)
    problemas += checa_ponto_e_virgula(corpo, tipo) + checa_aspas(corpo) + checa_chaves(corpo, tipo)
    if tipo == "sequenceDiagram":
        problemas += checa_blocos_sequence(corpo)
    if tipo in C4_TYPES:
        problemas += checa_aliases_c4(corpo)
    if tipo in FLOW_TYPES:
        problemas += checa_rotulos_flow(corpo)
    if tipo == "erDiagram":
        problemas += checa_er_diagrama(corpo)
    return problemas


# ------------------------------------------------------------------- validadores reais
def render_kroki(codigo: str):
    """Render real no kroki.io. Pega o que o parse deixa passar (ex.: alias C4 inexistente).

    Retorna (True, info) / (False, erro) / (None, indisponível).
    """
    requisicao = urllib.request.Request(
        "https://kroki.io/mermaid/svg",
        data=codigo.encode("utf-8"),
        headers={"Content-Type": "text/plain",
                 # sem User-Agent de navegador o Cloudflare responde 403
                 "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                               "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(requisicao, timeout=60) as resposta:
            return True, f"svg {len(resposta.read())} bytes"
    except urllib.error.HTTPError as erro:
        return False, _resumo_erro_kroki(erro.read())
    except Exception as erro:  # noqa: BLE001 — rede fora do nosso controle: aviso, não erro
        return None, f"kroki indisponível ({type(erro).__name__}: {erro})"


def _resumo_erro_kroki(corpo: bytes) -> str:
    import gzip  # local: só quando o Kroki devolve comprimido

    try:
        corpo = gzip.decompress(corpo)
    except OSError:
        pass
    texto = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", corpo.decode("utf-8", "replace"))).strip()
    encontrado = re.search(r"(Error 400:.*?)(?: at |$)", texto)
    return (encontrado.group(1) if encontrado else texto)[:400]


NODE_PARSE = """
import { createRequire } from "node:module";
const req = createRequire(process.cwd() + "/");
let J; try { J = req("jsdom"); } catch {}
if (J) {
  const d = new J.JSDOM("<!DOCTYPE html><html><body></body></html>", { pretendToBeVisual: true });
  for (const k of ["window","document","navigator","location","DOMParser","XMLSerializer","Node","SVGElement","HTMLElement","getComputedStyle"])
    if (globalThis[k] === undefined) globalThis[k] = d.window[k];
}
const m = (await import("mermaid")).default;
let entrada = "";
process.stdin.setEncoding("utf8");
for await (const c of process.stdin) entrada += c;
try { await m.parse(entrada, { suppressErrors: false }); console.log("OK"); }
catch (e) { console.log((e && (e.str || e.message)) || String(e)); process.exitCode = 1; }
"""


def parse_node(codigo: str):
    """`mermaid.parse` local (o parser oficial). Requer `npm i mermaid` no diretório atual."""
    try:
        processo = subprocess.run(["node", "-e", NODE_PARSE], input=codigo, capture_output=True,
                                  text=True, timeout=120)
    except (FileNotFoundError, subprocess.TimeoutExpired) as erro:
        return None, f"node indisponível ({erro})"
    saida = (processo.stdout or "").strip() or (processo.stderr or "").strip()
    if "Cannot find package 'mermaid'" in saida or "ERR_MODULE_NOT_FOUND" in saida:
        return None, "lib `mermaid` não instalada (rode `npm i mermaid` no diretório atual)"
    if processo.returncode == 0 and saida == "OK":
        return True, "mermaid.parse OK"
    return False, re.sub(r"\s+", " ", saida)[:400]


# --------------------------------------------------------------------------------- CLI
def coletar_arquivos(entradas):
    arquivos = []
    for entrada in entradas:
        caminho = pathlib.Path(entrada)
        if caminho.is_dir():
            arquivos.extend(sorted(caminho.rglob("*.md")))
        elif caminho.is_file():
            arquivos.append(caminho)
        else:
            print(f"ERRO: caminho não encontrado: {entrada}", file=sys.stderr)
    return arquivos


def aplicar_validadores_reais(codigo, fim, args):
    """Render real (Kroki) e/ou `mermaid.parse` local, quando pedidos na linha de comando."""
    pedidos = [(render_kroki, "render kroki")] if args.render else []
    if args.node:
        pedidos.append((parse_node, "mermaid.parse"))
    problemas = []
    for validador, nome in pedidos:
        ok, info = validador(codigo)
        if ok is True:
            problemas.append(("info", fim, info))
        elif ok is False:
            problemas.append(("erro", fim, f"{nome} falhou: {info}"))
        else:  # sem rede/sem lib: não é erro do diagrama, é fragilidade da checagem
            problemas.append(("aviso", fim, f"{nome} não verificado — {info}"))
    return problemas


def validar_bloco(bloco, args):
    """(problemas, tipo) de um bloco, incluindo os validadores reais pedidos."""
    ini, fim, corpo, fecha = bloco
    problemas = checar(ini, corpo, fecha)
    problemas += aplicar_validadores_reais("\n".join(l for _, l in corpo), fim, args)
    return problemas, tipo_do_diagrama(corpo)


def relatorio_de_arquivo(arquivo, blocos, args):
    """Relatório de um arquivo: (linhas, erros, avisos). Com --json, linhas são JSON."""
    linhas, erros, avisos = [f"\n{arquivo}  ({len(blocos)} bloco(s) mermaid)"], 0, 0
    for ini, fim, corpo, fecha in blocos:
        problemas, tipo = validar_bloco((ini, fim, corpo, fecha), args)
        tem_erro = any(p[0] == "erro" for p in problemas)
        tem_aviso = any(p[0] == "aviso" for p in problemas)
        erros += sum(1 for p in problemas if p[0] == "erro")
        avisos += sum(1 for p in problemas if p[0] == "aviso")
        status = "ERRO" if tem_erro else ("aviso" if tem_aviso else "OK")
        linhas.append(f"  {status:5} linhas {ini}-{fim}  [{tipo or '?'}]")
        for severidade, linha, msg in problemas:
            if severidade != "info":
                linhas.append(f"        {severidade.upper()} linha {linha}: {msg}")
        if args.json:
            linhas.append(json.dumps({
                "arquivo": str(arquivo), "inicio": ini, "fim": fim, "tipo": tipo, "ok": not tem_erro,
                "problemas": [{"severidade": s, "linha": l, "mensagem": m} for s, l, m in problemas],
            }, ensure_ascii=False))
    return linhas, erros, avisos


def main():
    parser = argparse.ArgumentParser(description="Valida blocos mermaid de arquivos Markdown")
    parser.add_argument("entradas", nargs="+", help="arquivos .md ou pastas")
    parser.add_argument("--render", action="store_true", help="renderiza no kroki.io (checagem real)")
    parser.add_argument("--node", action="store_true", help="usa o mermaid.parse local (npm i mermaid)")
    parser.add_argument("--json", action="store_true", help="saída para máquina")
    argumentos = parser.parse_args()

    relatorio, blocos_total, erros, avisos = [], 0, 0, 0
    for arquivo in coletar_arquivos(argumentos.entradas):
        blocos = extrair_blocos(arquivo)
        if not blocos:
            continue
        blocos_total += len(blocos)
        linhas, erros_no_arquivo, avisos_no_arquivo = relatorio_de_arquivo(arquivo, blocos, argumentos)
        relatorio += linhas
        erros += erros_no_arquivo
        avisos += avisos_no_arquivo

    if not blocos_total:
        print("nenhum bloco mermaid encontrado nos caminhos informados")
        return 0
    print("\n".join(relatorio))
    print(f"\n{blocos_total} bloco(s) · {erros} erro(s) · {avisos} aviso(s)")
    if erros:
        print("→ corrija os erros antes de entregar o documento: diagrama quebrado é bug de documentação")
        return 1
    if avisos:
        print("→ sem erros; avisos são fragilidades conhecidas — vale ajustar")
    return 0


if __name__ == "__main__":
    sys.exit(main())
