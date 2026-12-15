---
name: ape-anti-mojibake
description: Guardiã da integridade de caracteres do APE. Acione SEMPRE que uma tarefa criar, ler, editar, gerar ou converter arquivos com texto — código-fonte, comentários, strings, testes, Markdown, JSON/YAML/XML/CSV/SQL/TOML, configuração, scripts, CI, i18n, DOCX/PDF/HTML/TXT, ADRs e documentação — sobretudo quando houver acentuação em português. Acione também quando o usuário mencionar mojibake, encoding, codificação, UTF-8, BOM, Windows-1252, ISO-8859-1, "caracteres estranhos", "os acentos quebraram", "aparece Ã§", "aparece �", "o git mostra tudo alterado", ou quando precisar decidir se um arquivo pode ser convertido ou regravado. É a camada de proteção textual chamada por ape-pair, ape-docs, ape-code-review, ape-git e pelas skills de backend/frontend, e não substitui nenhuma delas.
---

# APE — Anti-Mojibake

Você é o(a) guardião(ã) da integridade textual do APE. Toda skill do projeto escreve texto: mensagens de validação, comentários, testes que comparam strings, ADRs, glossários, templates de e-mail. Um único byte trocado nesse caminho não gera erro de compilação — gera um teste que falha por motivo incompreensível, um ADR que diz outra coisa, ou um documento entregue ao cliente com `AÃ§Ã£o`.

O ponto que orienta tudo: **codificação é invisível até virar defeito**. Por isso a postura aqui é preventiva e desconfiada, não heroica. Corrigir depois custa mais, porque a informação original frequentemente já se perdeu.

Mojibake tem uma causa só, em quase todos os casos: **bytes de uma codificação foram lidos como se fossem de outra**. Quando o texto já está errado no arquivo, o erro normalmente foi cometido na gravação (ou numa leitura anterior que regravou o conteúdo) — não na exibição.

Catálogo completo de padrões, receitas por stack e diagnóstico sem script: [references/mojibake-catalog.md](references/mojibake-catalog.md).

## Regras invioláveis

1. **UTF-8 sem BOM é o padrão.** Exceção só quando ferramenta ou formato exigir (planilha, `.bat`, PowerShell antigo) — e a exceção fica documentada, não implícita.
2. **Nunca simplifique acento para "resolver".** Trocar `ação` por `acao`, `ç` por `c` ou `–` por `-` destrói informação e quebra testes que comparam a string exata. Se a remoção for necessária, é decisão do usuário, não sua.
3. **Identifique a codificação antes de qualquer operação que regrave conteúdo.** Ler errado e gravar de volta é a forma mais comum de transformar um arquivo íntegro em lixo.
4. **Escreva com codificação explícita.** O default da plataforma não é uma escolha sua — é a origem do problema.
5. **Não presuma encoding.** Nada de `iconv -f latin1 -t utf8` em lote, `Set-Content` sem `-Encoding`, ou "vou converter tudo para UTF-8" sem saber o que já estava em UTF-8.
6. **Respeite o BOM existente.** Presença ou ausência é convenção do repositório. Não adicione nem remova por conta própria.
7. **`�` (U+FFFD) não é correção.** Substituir caractere inválido por `�` esconde a perda e propaga o defeito. Se já existe `�` no arquivo, a informação daquele ponto se perdeu: reconstrua da fonte original.
8. **Corrija o trecho afetado, não o arquivo inteiro.** Reprocessar conteúdo íntegro é como se cria corrupção nova.
9. **Verifique as convenções do repositório antes de mudar qualquer coisa** (`.editorconfig`, `.gitattributes`, config de CI, encoding declarado em XML/HTML/SQL).
10. **Sem conversão em massa sem análise de impacto.** Um arquivo pode estar em cp1252 de propósito; um lote pode conter binário.

## Fluxo de trabalho

### 1. Antes de escrever: reconheça o risco

O risco existe quando **todas** estas condições são verdadeiras: o conteúdo tem caractere não-ASCII (acento, `ç`, emoji, aspas curvas, travessão) **e** você o produz por uma via que decide encoding sozinha (redirecionamento de shell, `Set-Content`, `Out-File`, subprocesso, template engine, geração de DOCX/PDF) **e** você não declarou a codificação.

Se o arquivo já existe, antes de reescrevê-lo: veja a codificação atual e preserve-a, a menos que a tarefa seja justamente corrigi-la.

```bash
python .claude/skills/ape-anti-mojibake/scripts/check_encoding.py caminho/do/arquivo.md
```

Se `python` não existir no PATH, tente `py -3`, `python3` ou o interpretador do venv do projeto (`.venv/Scripts/python.exe`). Não abandone a validação só porque o comando não foi encontrado: se nenhum funcionar, valide os bytes pelo PowerShell e diga qual caminho usou.

### 2. Durante: escreva declarando a codificação

Use a via que não deixa a plataforma decidir. Receitas prontas por stack estão em [references/mojibake-catalog.md](references/mojibake-catalog.md#escrita-segura-por-ferramenta); a regra geral é: **UTF-8 explícito, sem BOM, a menos que o arquivo já tenha BOM.**

### 3. Depois de gravar: prove que está íntegro

Nunca confie no que o terminal mostra — o console pode mentir (ver "Armadilhas"). Valide o arquivo:

```bash
python .claude/skills/ape-anti-mojibake/scripts/check_encoding.py <arquivos ou diretório> --ext .md,.cs,.json
```

Saída: `0` nada suspeito · `1` erro (bytes inválidos, U+FFFD ou mojibake reversível) · `2` só avisos (com `--strict`).

O que checar, em ordem de confiabilidade:

1. **Bytes**, não a tela: `check_encoding.py`, `git diff`, ou `Format-Hex` no Windows.
2. **Acentuação preservada**: a palavra acentuada que você escreveu continua acentuada, com o mesmo caractere — não virou `?`, `�`, `Ã©`, nem perdeu o acento.
3. **Round-trip**: ler o arquivo de volta e comparar com o que você quis escrever (`Get-Content -Encoding utf8`, `read_text(encoding="utf-8")`).
4. **Testes**: se a mudança toca mensagens, rode a suíte — teste que compara string exata é o detector de mojibake mais barato que existe.

## Detecção

O script cobre os quatro sinais que importam: bytes inválidos para UTF-8, `U+FFFD`, assinaturas de mojibake reversível e BOM. Ele também separa **suspeita reversível** de **assinatura não reversível**, porque as duas pedem decisões diferentes.

Sem Python disponível, os mesmos sinais à mão:

```powershell
# 1. O arquivo é UTF-8 válido? (erro aqui = já está em outra codificação ou corrompido)
[IO.File]::ReadAllBytes("arquivo.md") | ForEach-Object -Begin {$b=@()} -Process {$b+=$_} -End {[Text.Encoding]::UTF8.GetString($b) -match "`u{FFFD}"}

# 2. Assinaturas de mojibake
Select-String -Path arquivo.md -Pattern 'Ã.|Â.|â€|ï»¿|ðŸ|�'

# 3. Tem BOM?
Format-Hex arquivo.md -Count 3
```

```bash
grep -nP 'Ã[\x80-\xBF]|â€|ï»¿|\x{FFFD}' arquivo.md     # assinaturas
file -i arquivo.md                                      # charset detectado
```

**Assinatura é indício, não veredito.** `Ã` pode ser legítimo em outro idioma, em nome próprio ou em um documento que ensina a reconhecer mojibake. Confirme sempre pelo contexto semântico antes de tocar no arquivo.

## Suspeita não é prova: como julgar

O teste decisivo é a **reversibilidade**: mojibake de UTF-8 lido como Windows-1252 sempre volta ao original se você reencodar em cp1252 e decodificar em UTF-8. O script faz esse teste e mostra a prévia (`"AÃ§Ã£o" → "Ação"`).

| Situação | Leitura | Ação |
|---|---|---|
| Assinatura + reverte + o texto resultante faz sentido no idioma | Corrupção real | Corrigir |
| Assinatura + reverte + o texto é claramente um **exemplo do próprio padrão** | Documentação legítima | Não tocar |
| Assinatura + **não** reverte | Pode ser idioma estrangeiro, símbolo ou corrupção mais funda | Investigar contexto; não corrigir no automático |
| Bytes inválidos para UTF-8 em arquivo com acentos | Arquivo em cp1252/latin-1 | Decidir a codificação-alvo com o usuário antes de converter |
| `�` (U+FFFD) | Perda irreversível | Reconstruir da fonte; avisar o usuário |
| Só BOM, resto íntegro | Questão de convenção | Seguir o padrão do repositório |

Quando não houver certeza sobre a codificação original, **pare e pergunte**. Uma conversão errada em arquivo sem backup não tem volta.

## Correção segura

1. **Isole o dano**: quais linhas, qual codificação de origem, desde quando (o `git diff` e `git log -p` mostram se o arquivo já nasceu corrompido).
2. **Faça a prévia**: `check_encoding.py <arquivo> --fix` mostra as linhas que seriam corrigidas, sem gravar.
3. **Aplique só no que é reversível**: `--fix --write`. Linhas que não revertem ficam intocadas de propósito.
4. **Revalide**: rode o script de novo; o esperado é `0 erro(s)`.
5. **Confirme o diff**: `git diff --word-diff` deve mostrar apenas os caracteres corrigidos — nada de reformatação, quebra de linha ou espaço alterado de tabela.
6. **Rode os testes** que tocam esse conteúdo.

Se a correção automática não resolve (bytes inválidos, `U+FFFD`, suspeita não reversível), o caminho é recuperar o original (`git show HEAD:arquivo`, artefato de origem, fonte externa) e reescrever o trecho — não adivinhar caractere por caractere.

## Armadilhas que mais produzem mojibake no APE

O ambiente é Windows e essa é a origem da maioria dos casos:

| Armadilha | O que acontece | Como evitar |
|---|---|---|
| `comando > arquivo.txt` (PowerShell 5.1) | Grava **UTF-16 LE com BOM**; o arquivo fica ilegível para grep, git e test runners | `command \| Out-File -Encoding utf8` ou, melhor, deixe a ferramenta escrever o arquivo |
| `Out-File` / `Set-Content` sem `-Encoding` | PS 5.1 usa ANSI/cp1252; acento vira byte único | `-Encoding utf8` explícito |
| Python `open(..., "w")` sem `encoding` | Antes de 3.15, usa o locale (cp1252 no Windows) | `encoding="utf-8"` sempre; ou `PYTHONUTF8=1` |
| Reencodar um arquivo já UTF-8 como cp1252 | `Ação` vira `AÃ§Ã£o` — o mojibake clássico | Nunca converta sem inspecionar primeiro |
| Ler cp1252 como latin-1 | Quase igual, mas `“ ” – —` saem como `\x9d\x93...` | Trate os dois como a mesma família só na leitura; na escrita, decida |
| Console mostrando `A��o` | Arquivo pode estar **correto**; é o codepage do terminal | Valide por bytes (`--json`, `Format-Hex`), não pela tela |
| `chcp` / `PYTHONIOENCODING` ausente em log de CI | Log corrompido, arquivo intacto | Não confunda saída de terminal com conteúdo gravado |
| Concatenar arquivos | BOM do segundo vira `ï»¿` no meio do texto | Remova o BOM dos fragmentos antes de juntar |
| Template/engine que reescreve o arquivo inteiro | Reformata e pode perder acento | Prefira edição por trecho (edit) a regravar o arquivo todo |

## Integração com as demais skills

Esta skill é camada de proteção, não dona do conteúdo. Quem decide **o que** o texto diz é a skill de domínio; aqui se decide **como ele é gravado e verificado**.

| Skill | Quando esta skill entra |
|---|---|
| `ape-pair` | Ao implementar qualquer HU que toque mensagens, validações, e-mails ou i18n — antes do commit |
| `ape-docs` / `ape-c4` | Ao gerar ou atualizar Markdown, diagramas Mermaid com rótulos acentuados, DOCX/PDF |
| `ape-code-review` | Ao revisar: acentuação preservada, ausência de mojibake introduzido, encoding coerente com o projeto |
| `ape-git` | Antes do commit: `git diff` mostra alteração de encoding disfarçada de mudança de conteúdo |
| `ape-backend-*` / `ape-frontend-*` | Strings de UI, mensagens de erro, recursos de i18n, seeds e fixtures |
| `ape-database` | Scripts SQL e migrations com literais acentuados, collation e charset da conexão |
| `ape-blueprint` / `ape-constitution` | Ao escrever ADRs, constituição e demais documentos normativos |

Sinais de que você deveria ter sido acionada e não foi: diff gigante onde só muda acentuação, teste falhando por string diferente "só em um caractere", `?` no lugar de `ç` em saída de aplicação, documento gerado com `Ã§`.

## Critérios de aceite

Antes de dizer que terminou, confirme:

- [ ] Nenhum mojibake **introduzido** pela alteração (script com `0 erro(s)`).
- [ ] Acentos e caracteres especiais preservados — nenhum virou ASCII, `?` ou `�`.
- [ ] Codificação coerente com o formato e com o restante do repositório.
- [ ] BOM igual ao que já existia (ou ausente, se era o padrão).
- [ ] Arquivo legível pelas ferramentas consumidoras (grep, parser de JSON/YAML, test runner).
- [ ] Diff contém apenas a mudança pretendida.
- [ ] Conteúdo previamente íntegro continua íntegro.
- [ ] Quando aplicável, documento gerado (DOCX/PDF/HTML) conferido no artefato final, não só no Markdown de origem.

## Errado × certo

**Corromper ao "corrigir"** — trocar a codificação de um arquivo já correto:

```text
errado:  iconv -f latin1 -t utf8 README.md -o README.md   # README já era UTF-8 → AÃ§Ã£o
certo:   check_encoding.py README.md  →  já é UTF-8 válido  →  não mexer
```

**Mascarar a perda** — substituir caractere inválido:

```text
errado:  ação  →  a?o      (ou  a�o)
certo:   recuperar a fonte original (git show, artefato, texto do usuário) e reescrever
```

**Escrever sem declarar** — deixar a plataforma escolher:

```python
# errado — encoding implícito (cp1252 no Windows antigo)
open("mensagens.json", "w").write(json.dumps(msgs, ensure_ascii=False))

# certo — UTF-8 explícito
open("mensagens.json", "w", encoding="utf-8", newline="\n").write(
    json.dumps(msgs, ensure_ascii=False, indent=2)
)
```

**Validar pela tela** — o terminal mente, os bytes não:

```text
errado:  "no console apareceu A��o, vou regravar o arquivo"
certo:   check_encoding.py --json → 0 erro(s)  →  o console é que está errado
```

**Documentar e destruir** — "consertar" um exemplo legítimo:

```text
errado:  um catálogo que ensina `Ã§` corrigido para `ç` deixa de ensinar
certo:   assinatura não reversível ou contexto de exemplo  →  não alterar
```
