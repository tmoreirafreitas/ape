# Catálogo de mojibake e escrita segura

Material de apoio da skill `ape-anti-mojibake`. Consulte quando precisar identificar um padrão específico, escrever arquivos com uma ferramenta que decide encoding sozinha, ou diagnosticar sem o script.

## Índice

1. [As duas doenças diferentes](#as-duas-doenças-diferentes)
2. [Tabela de padrões — português](#tabela-de-padrões--português)
3. [Tabela de padrões — pontuação e símbolos](#tabela-de-padrões--pontuação-e-símbolos)
4. [Falsos positivos](#falsos-positivos)
5. [Escrita segura por ferramenta](#escrita-segura-por-ferramenta)
6. [Política de BOM](#política-de-bom)
7. [Normalização Unicode (NFC/NFD)](#normalização-unicode-nfcnfd)
8. [Diagnóstico manual](#diagnóstico-manual)

## As duas doenças diferentes

Confundir uma com a outra é o erro que estraga arquivos.

**A) Arquivo em outra codificação.** O arquivo contém bytes cp1252/latin-1. Não é UTF-8 válido — a decodificação estrita falha. O texto está *legível* no Bloco de Notas antigo e ilegível em UTF-8. Aqui existe informação a preservar: converter corretamente (uma vez, com backup) recupera tudo.

**B) Arquivo UTF-8 com conteúdo duplamente codificado.** O arquivo é UTF-8 válido, mas alguém leu UTF-8 como cp1252 e gravou o resultado **como UTF-8**. Os bytes `C3 A7` (`ç`) foram interpretados como os caracteres `Ã` e `§`, e esses dois caracteres foram gravados em UTF-8 (`C3 83 C2 A7`). A decodificação estrita passa, o arquivo "está em UTF-8", e ainda assim mostra `AÃ§Ã£o`.

O tipo B é reversível sem perda: reencode em cp1252 e decodifique em UTF-8. O tipo A exige decidir a codificação de origem. O script sinaliza os dois de forma distinta (`utf8-invalido` vs `mojibake-reversivel`).

## Tabela de padrões — português

Como o UTF-8 de cada caractere aparece quando lido como Windows-1252:

| Correto | Bytes UTF-8 | Aparece como | Observação |
|---|---|---|---|
| `ç` | `C3 A7` | `Ã§` | o mais comum de todos |
| `ã` | `C3 A3` | `Ã£` | |
| `é` | `C3 A9` | `Ã©` | |
| `á` | `C3 A1` | `Ã¡` | |
| `â` | `C3 A2` | `Ã¢` | |
| `ê` | `C3 AA` | `Ãª` | |
| `í` | `C3 AD` | `Ã` + invisível | `0xAD` = soft hyphen; o segundo caractere não aparece |
| `ó` | `C3 B3` | `Ã³` | |
| `ô` | `C3 B4` | `Ã´` | |
| `õ` | `C3 B5` | `Ãµ` | |
| `ú` | `C3 BA` | `Ãº` | |
| `à` | `C3 A0` | `Ã` + espaço | `0xA0` = NBSP: parece "Ã " com espaço |
| `Á` | `C3 81` | `Ã` + ilegível | `0x81` não é mapeado em cp1252 |
| `º` | `C2 BA` | `Âº` | ordinal |
| `ª` | `C2 AA` | `Âª` | |
| `Ã` (literal) | `C3 83` | `Ãƒ` | |

Regra prática: **`Ã` seguido de um caractere estranho = UTF-8 lido como cp1252.** `Â` costuma acompanhar o mesmo problema (vem do byte `C2`).

## Tabela de padrões — pontuação e símbolos

| Correto | Bytes UTF-8 | Aparece como |
|---|---|---|
| `“` `”` | `E2 80 9C` / `E2 80 9D` | `â€œ` / `â€` + invisível |
| `‘` `’` | `E2 80 98` / `E2 80 99` | `â€˜` / `â€™` |
| `–` `—` | `E2 80 93` / `E2 80 94` | `â€“` / `â€”` |
| `…` | `E2 80 A6` | `â€¦` |
| `€` | `E2 82 AC` | `â‚¬` |
| `•` | `E2 80 A2` | `â€¢` |
| `✓` | `E2 9C 93` | `âœ“` |
| `😀` | `F0 9F 98 80` | `ðŸ˜€` |
| BOM UTF-8 | `EF BB BF` | `ï»¿` |
| `�` (U+FFFD) | `EF BF BD` | perda já consumada, não mojibake |

`ï»¿` no **início** do arquivo é só BOM. `ï»¿` no **meio** do texto indica arquivos concatenados com BOM preservado.

## Falsos positivos

Assinatura encontrada não prova corrupção. Casos reais em que `Ã`, `Â` e `â€` são legítimos:

- **Documentação que ensina o padrão** — tabelas como a deste arquivo. Reverter destruiria o conteúdo.
- **Outros idiomas** — `Ã` aparece em islandês/feroês (`fjör` em NFD), em vietnamita e em transliterações; `Â` em francês (`Âge`) e em romeno (`Â`).
- **Nome próprio ou citação** de alguém cujo nome contém essas letras.
- **Base64, hash, chave** — símbolos aleatórios podem formar a sequência por acaso.
- **Saída de compressão/criptografia** em texto — mesma razão.

Teste prático: a correção produz **texto legível no contexto**? Se a linha é `| Sintoma | Ã§ |`, corrigir para `| ç |` remove a evidência que o texto existe para mostrar — não corrija.

## Escrita segura por ferramenta

| Ferramenta | Risco | Faça assim |
|---|---|---|
| Python | `open()` sem `encoding` usa locale (cp1252 no Windows < 3.15) | `open(p, "w", encoding="utf-8", newline="\n")`; `pathlib.Path.write_text(s, encoding="utf-8")`; ou `PYTHONUTF8=1` |
| Node.js | baixo — `fs` usa UTF-8 por padrão | `fs.writeFileSync(p, data, "utf8")` explícito; cuidado com `latin1` herdado |
| .NET / C# | `File.WriteAllText` já grava UTF-8 sem BOM no .NET Core+ | `new UTF8Encoding(false)` explícito; **nunca** `Encoding.Default` |
| Java | `FileReader`/`FileWriter` usam charset padrão da JVM | `Files.writeString(p, s, StandardCharsets.UTF_8)`; rode com `-Dfile.encoding=UTF-8` |
| PowerShell 5.1 | `>` e `Out-File` gravam **UTF-16 LE**; `Set-Content` grava ANSI | `Out-File -Encoding utf8`; ou `[IO.File]::WriteAllText(p, s, [Text.UTF8Encoding]::new($false))` |
| PowerShell 7+ | UTF-8 sem BOM por padrão | ainda assim declare `-Encoding utf8` para deixar a intenção explícita |
| Bash / sh | `LC_ALL` influencia ferramentas; `echo >` é seguro para UTF-8 | prefira `printf '%s\n' "$s" > arq`; nunca `iconv` em lote |
| Git | diff mostra tudo alterado quando o encoding muda | `.gitattributes` com `* text=auto`; inspecione `git diff --stat` antes de commitar |
| SQL (SQL Server) | literais sem `N` perdem acento com collation não-Unicode | `N'Coração'`; verifique `COLLATE` da coluna |
| SQL (MySQL) | charset da conexão pode não ser o da tabela | `utf8mb4` em coluna, conexão e dump |
| XML / HTML | encoding declarado diverge do bytes | `<?xml version="1.0" encoding="UTF-8"?>`, `<meta charset="utf-8">` |
| CSV / Excel | Excel assume ANSI sem BOM | UTF-8 **com BOM** é a exceção legítima; ou `sep=,` + importação explícita |
| DOCX / PDF | fonte sem o glifo mostra caixa ou `?` | use fonte com cobertura latina; valide o artefato final, não só a origem |
| Docker / `docker exec` | saída do container pode vir em locale `C` | `docker exec -e LANG=C.UTF-8`; log é exibição, não conteúdo |
| Mermaid / diagramas | rótulo acentuado quebra em renderizador com encoding errado | acento é permitido; valide o renderizador do projeto |

## Política de BOM

- **Padrão do APE: UTF-8 sem BOM.** Código, config, Markdown, JSON, YAML, SQL.
- **Exceções legítimas:** CSV aberto no Excel, `.bat`/`.cmd` com acento, alguns validadores XSD, arquivos consumidos por ferramenta legada que exige BOM.
- **Nunca** adicione BOM porque "resolveu no meu editor". BOM no meio de um include PHP, num cabeçalho HTTP ou num JSON concatenado vira bug difícil.
- **JSON com BOM** é rechazado por vários parsers (RFC 8259 não permite BOM).
- Se o arquivo já tem BOM, **preserve**. O script reporta BOM como aviso, não como erro.

## Normalização Unicode (NFC/NFD)

`ç` pode existir como um caractere (NFC: `U+00E7`) ou como `c` + cedilha combinante (NFD: `U+0063 U+0327`). Visualmente idênticos, diferentes para `==`, para `LIKE` no banco e para asserção de teste.

Sintoma típico: "a string parece igual, mas o teste falha" ou "a busca não encontra".

- Grave sempre em **NFC** (forma composta) por padrão.
- Se precisar normalizar, faça de forma explícita e consistente — e nunca como efeito colateral de uma conversão de encoding.
- Comparações de texto do usuário devem normalizar os dois lados, não só um.

## Diagnóstico manual

Ordem que evita conclusão errada:

1. **O arquivo é UTF-8 válido?**
   ```bash
   python -c "import sys;open(sys.argv[1],encoding='utf-8').read()" arquivo.md && echo "UTF-8 OK"
   ```
   Falhou → tipo A (outra codificação). Passou → siga.

2. **Tem assinatura de mojibake?**
   ```bash
   grep -nP 'Ã[\x80-\xBF]|Â[\x80-\xBF]|â€|ï»¿|ðŸ' arquivo.md
   ```
   Se sim, teste a reversão antes de qualquer edição:
   ```bash
   python -c "
   import sys,pathlib
   t=pathlib.Path(sys.argv[1]).read_text(encoding='utf-8')
   for i,l in enumerate(t.splitlines(),1):
       if 'Ã' in l or 'â€' in l:
           try: print(i, l, '->', l.encode('cp1252').decode('utf-8'))
           except Exception: print(i, l, '-> não reversível')
   " arquivo.md
   ```

3. **Há `U+FFFD`?** É perda irreversível — não há o que reverter.
   ```bash
   grep -n $'\uFFFD' arquivo.md
   ```

4. **BOM?**
   ```bash
   head -c 3 arquivo.md | Format-Hex      # Windows
   head -c 3 arquivo.md | xxd             # Unix
   ```

5. **O diff é só encoding?**
   ```bash
   git diff --stat            # muitas linhas alteradas em arquivo que você mexeu pouco = suspeita
   git diff --word-diff       # mostra o que realmente mudou
   git show HEAD:arquivo.md | head -5   # comparar com a versão íntegra
   ```

Quando o diagnóstico apontar tipo A (arquivo em cp1252), **não converta sozinho**: confirme com o usuário qual é a codificação-alvo e se há consumidores do arquivo que dependem do formato atual.
