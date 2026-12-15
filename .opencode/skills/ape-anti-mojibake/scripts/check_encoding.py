#!/usr/bin/env python3
"""Inspeção de integridade de codificação de arquivos textuais.

Detecta BOM inesperado, bytes inválidos para UTF-8, caracteres de substituição
(U+FFFD) e assinaturas de mojibake reversível (UTF-8 lido como Windows-1252).

Uso:
    python check_encoding.py <arquivo-ou-diretório> [mais...]
    python check_encoding.py docs/ --ext .md,.cs --json
    python check_encoding.py docs/ --fix            # prévia, não grava
    python check_encoding.py docs/ --fix --write    # grava a correção

Códigos de saída:
    0  nada suspeito
    1  há erro (bytes inválidos, U+FFFD) ou mojibake reversível
    2  apenas avisos (BOM, assinatura não reversível) — falha só com --strict

Só biblioteca padrão. Nenhuma dependência externa.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

# Assinaturas clássicas: bytes UTF-8 renderizados como Windows-1252/Latin-1.
# "Ã" e "Â" lideram quase todo mojibake de português; "â€" cobre aspas e travessões;
# "ï»¿" é o BOM UTF-8 lido como Latin-1 (aparece no MEIO do texto quando um arquivo
# com BOM é concatenado); "ð" é o início dos pares substitutos de emoji.
SIGNATURES = re.compile(
    r"(?:Ã[\u0080-\u00BF\u2018-\u203A\u0152\u0153\u0160\u0161\u0178\u017D\u017E\u0192\u02C6\u02DC]"
    r"|Â[\u0080-\u00BF\u00A0-\u00BF\u0152\u0153\u0160\u0161\u0178\u017D\u017E\u0192\u02C6\u02DC\u2030\u2039\u203A\u20AC\u2122]"
    r"|â€[\u0080-\u00BF\u2013-\u2122\u0152\u0153\u0160\u0161\u0178\u017D\u017E\u0192\u02C6\u02DC]"
    r"|ï»¿"
    r"|ðŸ)"
)

BOM_UTF8 = b"\xef\xbb\xbf"
BOM_UTF16_LE = b"\xff\xfe"
BOM_UTF16_BE = b"\xfe\xff"

# Diretórios que nunca interessam e costumam explodir em volume.
SKIP_DIRS = {
    ".git", "node_modules", "bin", "obj", "dist", "build", ".venv", "venv",
    "__pycache__", ".pytest_cache", ".next", "target", "coverage", ".idea",
}

BINARY_EXT = {
    ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".ico", ".pdf", ".zip", ".gz",
    ".7z", ".rar", ".exe", ".dll", ".so", ".dylib", ".jar", ".class", ".woff",
    ".woff2", ".ttf", ".eot", ".mp3", ".mp4", ".mov", ".docx", ".xlsx",
    ".pptx", ".pyc",
}


@dataclass
class Finding:
    path: str
    severity: str  # "erro" | "aviso"
    kind: str
    detail: str
    line: int | None = None


@dataclass
class FileReport:
    path: str
    size: int = 0
    encoding: str = "desconhecida"
    bom: str = "ausente"
    findings: list[Finding] = field(default_factory=list)
    fixable: bool = False
    repaired_text: str | None = None
    changed_lines: int = 0


def _short(text: str, limit: int = 72) -> str:
    text = text.strip().replace("\t", " ")
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _byte_context(data: bytes, offset: int, width: int = 12) -> str:
    lo = max(0, offset - width)
    hi = min(len(data), offset + width)
    chunk = data[lo:hi]
    return " ".join(f"{b:02X}" for b in chunk)


def _line_of(data: bytes, offset: int) -> int:
    return data.count(b"\n", 0, offset) + 1


def _decode_any(data: bytes) -> tuple[str, str]:
    """Decodifica com a melhor hipótese disponível, sem perder a informação do erro."""
    if data.startswith(BOM_UTF8):
        return data.decode("utf-8-sig"), "utf-8-sig"
    try:
        return data.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        pass
    for enc in ("cp1252", "latin-1"):
        try:
            return data.decode(enc), enc
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1", errors="replace"), "latin-1 (com substituições)"


def _to_legacy_bytes(text: str) -> bytes:
    """Recupera os bytes originais de um texto lido como Windows-1252/Latin-1.

    cp1252 não mapeia 0x81, 0x8D, 0x8F, 0x90 e 0x9D; quando um byte desses aparece
    num mojibake (ex.: o `\x9d` final de `â€\x9d` = `”`), ele volta como caractere de
    controle C1. Estes precisam voltar como byte cru, não via tabela cp1252.
    """
    out = bytearray()
    for ch in text:
        code = ord(ch)
        if code < 0x80 or 0x80 <= code <= 0x9F:
            out.append(code)
        else:
            out.extend(ch.encode("cp1252"))
    return bytes(out)


def _repair_line(line: str) -> str | None:
    """Desfaz o mojibake reversível de uma linha; None se não for reversível."""
    try:
        return _to_legacy_bytes(line).decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return None


def inspect_file(path: Path, check_bom: bool = True) -> FileReport:
    report = FileReport(path=str(path))
    data = path.read_bytes()
    report.size = len(data)

    if not data:
        report.encoding = "vazio"
        return report

    if data.startswith(BOM_UTF8):
        report.bom = "UTF-8 BOM"
        report.encoding = "utf-8-sig"
    elif data.startswith(BOM_UTF16_LE):
        report.bom = "UTF-16 LE BOM"
    elif data.startswith(BOM_UTF16_BE):
        report.bom = "UTF-16 BE BOM"

    if report.bom.startswith("UTF-16"):
        report.encoding = report.bom.split()[0].lower()
        report.findings.append(
            Finding(report.path, "erro", "utf-16",
                    f"arquivo em {report.bom}: ferramentas do projeto, git e revisores esperam UTF-8")
        )
        return report

    if b"\x00" in data:
        report.findings.append(
            Finding(report.path, "erro", "nul",
                    "bytes NUL no arquivo (binário ou UTF-16 sem BOM); não edite como texto")
        )
        return report

    text, report.encoding = _decode_any(data)

    # 1. Bytes inválidos para UTF-8 — o sintoma mais grave: informação já perdida
    #    ou arquivo realmente em outra codificação.
    if report.encoding != "utf-8-sig":
        try:
            data.decode("utf-8")
        except UnicodeDecodeError as exc:
            report.findings.append(
                Finding(
                    report.path, "erro", "utf8-invalido",
                    f"byte 0x{data[exc.start]:02X} na posição {exc.start} não é UTF-8 válido "
                    f"(contexto: {_byte_context(data, exc.start)}) — arquivo provavelmente em "
                    f"cp1252/latin-1 ou corrompido",
                    line=_line_of(data, exc.start),
                )
            )

    # 2. Caractere de substituição — perda irreversível, nunca é "só aparência".
    if "\ufffd" in text:
        lines = [i for i, ln in enumerate(text.splitlines(), 1) if "\ufffd" in ln]
        report.findings.append(
            Finding(report.path, "erro", "u+fffd",
                    f"{text.count(chr(0xFFFD))} caractere(s) de substituição (U+FFFD): o texto "
                    f"original já foi perdido e precisa ser reconstruído da fonte",
                    line=lines[0] if lines else None)
        )

    # 3. Assinaturas de mojibake + teste de reversibilidade.
    hits = [i for i, ln in enumerate(text.splitlines(), 1) if SIGNATURES.search(ln)]
    if hits:
        repairable: list[int] = []
        stubborn: list[int] = []
        for i in hits:
            line = text.splitlines()[i - 1]
            (repairable if _repair_line(line) is not None else stubborn).append(i)

        if repairable:
            sample_line = repairable[0]
            sample = text.splitlines()[sample_line - 1]
            preview = _repair_line(sample) or ""
            report.findings.append(
                Finding(report.path, "erro", "mojibake-reversivel",
                        f"{len(repairable)} linha(s) com suspeita reversível de UTF-8 lido como "
                        f"Windows-1252 (linha {sample_line}: \"{_short(sample)}\" → "
                        f"\"{_short(preview)}\"). Confirme pelo contexto: exemplos que descrevem "
                        f"o próprio padrão também revertem e NÃO devem ser alterados",
                        line=sample_line)
            )
        if stubborn:
            sample_line = stubborn[0]
            report.findings.append(
                Finding(report.path, "aviso", "mojibake-nao-reversivel",
                        f"{len(stubborn)} linha(s) com assinatura suspeita que NÃO reverte "
                        f"automaticamente (linha {sample_line}: "
                        f"\"{_short(text.splitlines()[sample_line - 1])}\") — pode ser exemplo "
                        f"legítimo do padrão, não corrupção",
                        line=sample_line)
            )

    # 4. BOM — convenção, não corrupção. Vira aviso para o agente decidir.
    if check_bom and report.bom == "UTF-8 BOM":
        report.findings.append(
            Finding(report.path, "aviso", "bom",
                    "UTF-8 com BOM: legítimo em alguns contextos (Excel, PowerShell), "
                    "indesejado em código/configuração e em testes de string")
        )

    # 5. Correção disponível?
    if any(f.kind == "mojibake-reversivel" for f in report.findings):
        new_lines: list[str] = []
        changed = 0
        for line in text.splitlines(keepends=True):
            fixed = _repair_line(line)
            if fixed is not None and fixed != line:
                changed += 1
                new_lines.append(fixed)
            else:
                new_lines.append(line)
        report.fixable = changed > 0
        report.repaired_text = "".join(new_lines)
        report.changed_lines = changed

    return report


def collect(paths: list[str], exts: list[str] | None) -> list[Path]:
    found: list[Path] = []
    for raw in paths:
        p = Path(raw)
        if p.is_file():
            found.append(p)
        elif p.is_dir():
            for root, dirs, files in os.walk(p):
                dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
                for name in files:
                    f = Path(root) / name
                    if f.suffix.lower() in BINARY_EXT:
                        continue
                    if exts and f.suffix.lower() not in exts:
                        continue
                    found.append(f)
        else:
            print(f"aviso: caminho inexistente: {raw}", file=sys.stderr)
    return found


def apply_fix(report: FileReport, write: bool) -> None:
    if not report.fixable or report.repaired_text is None:
        return
    target = Path(report.path)
    if not write:
        print(f"  prévia: {report.changed_lines} linha(s) seriam corrigidas em {target}")
        return
    data = target.read_bytes()
    bom = data.startswith(BOM_UTF8)
    payload = report.repaired_text.encode("utf-8")
    if bom:
        payload = BOM_UTF8 + payload
    target.write_bytes(payload)
    print(f"  corrigido: {report.changed_lines} linha(s) em {target}")


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    parser = argparse.ArgumentParser(
        description="Detecta problemas de codificação (mojibake, BOM, bytes inválidos)."
    )
    parser.add_argument("paths", nargs="+", help="arquivos ou diretórios")
    parser.add_argument("--ext", help="extensões a considerar, ex: .md,.cs,.json")
    parser.add_argument("--json", action="store_true", help="saída em JSON")
    parser.add_argument("--fix", action="store_true", help="prévia da correção de mojibake reversível")
    parser.add_argument("--write", action="store_true", help="grava a correção (exige --fix)")
    parser.add_argument("--strict", action="store_true", help="avisos também falham")
    parser.add_argument("--no-bom-check", action="store_true", help="não reportar BOM")
    parser.add_argument("--quiet", action="store_true", help="só o resumo")
    args = parser.parse_args(argv)

    if args.write and not args.fix:
        parser.error("--write exige --fix")

    exts = None
    if args.ext:
        exts = {e.strip().lower() if e.strip().startswith(".") else "." + e.strip().lower()
                for e in args.ext.split(",") if e.strip()}

    files = collect(args.paths, exts)
    if not files:
        print("nenhum arquivo analisado", file=sys.stderr)
        return 0

    reports = [inspect_file(f, check_bom=not args.no_bom_check) for f in files]

    if args.json:
        payload = {
            "total": len(reports),
            "erros": sum(1 for r in reports for f in r.findings if f.severity == "erro"),
            "avisos": sum(1 for r in reports for f in r.findings if f.severity == "aviso"),
            "arquivos": [
                {
                    "path": r.path,
                    "encoding": r.encoding,
                    "bom": r.bom,
                    "fixable": r.fixable,
                    "changed_lines": r.changed_lines,
                    "findings": [
                        {"severity": f.severity, "kind": f.kind,
                         "line": f.line, "detail": f.detail}
                        for f in r.findings
                    ],
                }
                for r in reports
                if r.findings
            ],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        problems = [r for r in reports if r.findings]
        if not problems and not args.quiet:
            print(f"ok: {len(reports)} arquivo(s) sem indício de problema de codificação")
        for r in problems:
            print(f"\n{r.path}  [{r.encoding}]")
            for f in r.findings:
                loc = f" (linha {f.line})" if f.line else ""
                print(f"  {f.severity.upper():5} {f.kind}{loc}: {f.detail}")

    if args.fix:
        for r in reports:
            apply_fix(r, write=args.write)

    erros = sum(1 for r in reports for f in r.findings if f.severity == "erro")
    avisos = sum(1 for r in reports for f in r.findings if f.severity == "aviso")

    if not args.json:
        print(f"\nresumo: {len(reports)} arquivo(s), {erros} erro(s), {avisos} aviso(s)")

    if erros:
        return 1
    if avisos and args.strict:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
