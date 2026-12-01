# C4 em Mermaid — Referência de sintaxe (API oficial)

Consulta técnica da **sintaxe C4 nativa do Mermaid** (compatível com C4-PlantUML, mas **sem PlantUML, sem jar, sem `!include`**). Fonte: <https://mermaid.js.org/syntax/c4.html>. Leia **antes de escrever** um diagrama e sempre que usar **deployment, dinâmico, layout ou estilos**. Use **somente** o que está documentado aqui — nunca invente nomes de elemento, parâmetro ou recurso, e nunca traga macros do C4-PlantUML que o Mermaid não tem (ver "Não suportado").

## Índice

- [Tipos de diagrama (cabeçalho)](#tipos-de-diagrama-cabeçalho)
- [Regras gerais de escrita](#regras-gerais-de-escrita)
- [Elementos](#elementos)
- [Boundaries](#boundaries)
- [Relacionamentos](#relacionamentos)
- [Estilos e layout](#estilos-e-layout)
- [Não suportado (era C4-PlantUML, o Mermaid não tem)](#não-suportado-era-c4-plantuml-o-mermaid-não-tem)
- [Erros comuns e correções](#erros-comuns-e-correções)
- [Checklist de validação](#checklist-de-validação)
- [Exemplos completos por nível](#exemplos-completos-por-nível)

## Tipos de diagrama (cabeçalho)

A **primeira linha** do bloco `mermaid` declara o tipo. Não há `!include` — o cabeçalho já habilita os elementos do nível.

| Tipo | Cabeçalho | Habilita elementos de |
|---|---|---|
| System Context / Landscape | `C4Context` | person, system, boundary |
| Container | `C4Container` | context + container |
| Component | `C4Component` | container + component |
| Dynamic | `C4Dynamic` | component + relacionamentos numerados |
| Deployment | `C4Deployment` | container + `Deployment_Node` |

- **Um cabeçalho por bloco.** Uma figura = um bloco `mermaid`. Vários níveis no mesmo arquivo = vários blocos.
- **`title ...`** é opcional e fica logo abaixo do cabeçalho.
- **Sequência** não existe no C4 do Mermaid — use `sequenceDiagram` nativo (território da `ape-docs`).

## Regras gerais de escrita

- **Alias** (1º argumento) é um identificador: sem acento, sem espaço, sem pontuação. É assim que elementos e relacionamentos se referenciam.
- **Rótulo** e **descrição** vão entre aspas duplas: `Person(cliente, "Cliente", "Pessoa que usa o sistema")`.
- **Quebra de linha** na descrição: use `<br/>`. Ex.: `"... <br/> próxima linha"`.
- **Parâmetros opcionais** podem ser posicionais (na ordem da assinatura) **ou** nomeados, começando com `$`: `Container(api, "API", "ASP.NET Core")` e `Container(api, "API", $techn="ASP.NET Core")` são equivalentes.
- **Tecnologia**: em `Container`/`Component`, o 3º argumento é a tecnologia; preencha quando souber.
- **Wrap**: desde o Mermaid 11.17.1 o texto quebra sozinho. Para desligar, use a diretiva `%%{init: {'c4': {'wrap': false}}}%%` na 1ª linha do bloco (antes do cabeçalho) ou a config `c4.wrap: false`.
- **NUNCA `;` (ponto e vírgula) em lugar nenhum do bloco.** O Mermaid trata `;` como **fim de instrução**: na linha `title` ele produz `Lexical error ... Unrecognized text` e o diagrama inteiro desaparece; dentro do texto de uma macro hoje ele até renderiza, mas é o mesmo caractere estrutural — não conte com isso. Separe ideias com `,`, travessão ou ponto final. **Aspas duplas não protegem** o `;` nas gramáticas de sequência (`sequenceDiagram`), que é onde esse erro já derrubou documento neste projeto.
  - ❌ `title Componentes — API Agenda (monólito hexagonal; dependências apontam para dentro)`
  - ✅ `title Componentes — API Agenda (monólito hexagonal, dependências apontam para dentro)`
- **Caracteres que são seguros** dentro de texto entre aspas: `()`, `:`, `,`, `/`, `-`, `+`, `#`, `<br/>`, acentos. O que o parser separa é instrução, não palavra — por isso `;`, `%%` (comentário) e quebra de linha no meio do argumento são os perigosos.
- **Um argumento por macro, sem quebra de linha no meio:** o `;` não é o único separador — a **nova linha também encerra a instrução**, então nunca continue um `Rel(...)` na linha de baixo.

## Elementos

### Nível Context (`C4Context`)

| Elemento | Assinatura |
|---|---|
| `Person` | `Person(alias, label, ?descr)` |
| `Person_Ext` | `Person_Ext(alias, label, ?descr)` |
| `System` | `System(alias, label, ?descr)` |
| `SystemDb` | `SystemDb(alias, label, ?descr)` |
| `SystemQueue` | `SystemQueue(alias, label, ?descr)` |
| `System_Ext` | `System_Ext(alias, label, ?descr)` |
| `SystemDb_Ext` | `SystemDb_Ext(alias, label, ?descr)` |
| `SystemQueue_Ext` | `SystemQueue_Ext(alias, label, ?descr)` |

### Nível Container (`C4Container`)

| Elemento | Assinatura |
|---|---|
| `Container` | `Container(alias, label, ?techn, ?descr)` |
| `ContainerDb` | `ContainerDb(alias, label, ?techn, ?descr)` |
| `ContainerQueue` | `ContainerQueue(alias, label, ?techn, ?descr)` |
| `Container_Ext` | `Container_Ext(alias, label, ?techn, ?descr)` |
| `ContainerDb_Ext` | `ContainerDb_Ext(alias, label, ?techn, ?descr)` |
| `ContainerQueue_Ext` | `ContainerQueue_Ext(alias, label, ?techn, ?descr)` |

### Nível Component (`C4Component`)

| Elemento | Assinatura |
|---|---|
| `Component` | `Component(alias, label, ?techn, ?descr)` |
| `ComponentDb` | `ComponentDb(alias, label, ?techn, ?descr)` |
| `ComponentQueue` | `ComponentQueue(alias, label, ?techn, ?descr)` |
| `Component_Ext` | `Component_Ext(alias, label, ?techn, ?descr)` |
| `ComponentDb_Ext` | `ComponentDb_Ext(alias, label, ?techn, ?descr)` |
| `ComponentQueue_Ext` | `ComponentQueue_Ext(alias, label, ?techn, ?descr)` |

### Nível Deployment (`C4Deployment`)

| Elemento | Assinatura | Observação |
|---|---|---|
| `Deployment_Node` | `Deployment_Node(alias, label, ?descr)` | nó de infraestrutura |
| `Node` | `Node(alias, label, ?descr)` | nome curto de `Deployment_Node` |
| `Node_L` | `Node_L(alias, label, ?descr)` | `Node` alinhado à esquerda |
| `Node_R` | `Node_R(alias, label, ?descr)` | `Node` alinhado à direita |

`Deployment_Node` aceita elementos aninhados (outro `Deployment_Node`, `Container`, `ContainerDb`) entre `{ }`.

## Boundaries

Agrupam elementos relacionados entre `{ }`. A cor/estilo default já diferencia.

| Boundary | Assinatura | Nível |
|---|---|---|
| `Boundary` | `Boundary(alias, label, ?descr)` | context+ |
| `Enterprise_Boundary` | `Enterprise_Boundary(alias, label, ?descr)` | context+ |
| `System_Boundary` | `System_Boundary(alias, label, ?descr)` | context+ |
| `Container_Boundary` | `Container_Boundary(alias, label, ?descr)` | container+ |

Aninhamento é permitido (uma boundary dentro da outra). Diferente do C4-PlantUML de sequência, **aqui a boundary sempre usa `{ }`** — não existe `Boundary_End()`.

## Relacionamentos

### Básicos

| Relacionamento | Assinatura |
|---|---|
| `Rel` | `Rel(from, to, label, ?techn)` |
| `BiRel` | `BiRel(from, to, label, ?techn)` — bidirecional |
| `Rel_Back` | `Rel_Back(from, to, label, ?techn)` — seta no sentido inverso (leitura "de") |

### Direcionais

| Macro | Direção |
|---|---|
| `Rel_U`, `Rel_Up` | Cima |
| `Rel_D`, `Rel_Down` | Baixo |
| `Rel_L`, `Rel_Left` | Esquerda |
| `Rel_R`, `Rel_Right` | Direita |

Use direção explícita **só** quando melhorar a legibilidade; o padrão segue a ordem das declarações.

### Numerados (Dynamic)

```
RelIndex(1, c1, c2, "Submete credenciais", "JSON/HTTPS")
```

`RelIndex(index, from, to, label, ?techn)`. O Mermaid **ignora o valor do índice** e numera pela **ordem** em que os `RelIndex` aparecem — então escreva na ordem dos passos.

## Estilos e layout

### Estilo de elemento

```
UpdateElementStyle(alias, $fontColor="red", $bgColor="grey", $borderColor="red")
```

`UpdateElementStyle(alias, ?bgColor, ?fontColor, ?borderColor, ...)`. Ajusta a **caixa** de um elemento já declarado (por alias). Não cria legenda.

### Estilo de relacionamento

```
UpdateRelStyle(from, to, $textColor="blue", $lineColor="blue", $offsetX="-40", $offsetY="20")
```

`UpdateRelStyle(from, to, ?textColor, ?lineColor, ?offsetX, ?offsetY)`. `$offsetX`/`$offsetY` deslocam o **rótulo** da aresta — a ferramenta principal para evitar rótulo sobreposto.

### Layout

O Mermaid C4 **não usa algoritmo automático** de posicionamento: a posição depende da **ordem em que as declarações são escritas**. Ajuste reordenando elementos/relacionamentos e agrupando em boundaries. Para densidade:

```
UpdateLayoutConfig($c4ShapeInRow="3", $c4BoundaryInRow="1")
```

`UpdateLayoutConfig(?c4ShapeInRow, ?c4BoundaryInRow)` — default 4 shapes/linha e 2 boundaries/linha. Coloque no fim do diagrama.

### Paleta

O estilo é **fixo** (paleta C4 padrão: azul para interno, cinza para externo, formatos para DB/fila). Por isso **cores não precisam ser definidas** para o diagrama ficar correto — `UpdateElementStyle`/`UpdateRelStyle` são só para **destaque** pontual.

## Não suportado (era C4-PlantUML, o Mermaid não tem)

Se o diagrama precisar de algo desta lista, **não insista**: reorganize, use a paleta default, ou divida em várias figuras. Usar qualquer um destes quebra o render.

| Recurso (C4-PlantUML) | No Mermaid C4 | O que fazer no lugar |
|---|---|---|
| `!include` / `@startuml` / `@enduml` | ❌ | Só o cabeçalho (`C4Context`/...) — sintaxe nativa |
| Legenda `SHOW_LEGEND`, `LAYOUT_WITH_LEGEND` | ❌ | Paleta default já diferencia tipos |
| Tags/skinparams `AddElementTag`, `AddRelTag`, `$tags=` | ❌ | Destaque com `UpdateElementStyle`/`UpdateRelStyle` |
| Sprites (`$sprite`, `person`, `img:`) | ❌ | Não há ícones |
| `$link`, `?type` exibido | ❌ | Mova o tipo/origem para a descrição |
| `Lay_U/Up/D/Down/L/R`, `Lay_Distance` | ❌ | Posicione pela **ordem** das declarações |
| `LAYOUT_TOP_DOWN/LEFT_RIGHT/LANDSCAPE/AS_SKETCH` | ❌ | Direção sai da ordem; use `Rel_U/D/L/R` por aresta |
| `Boundary_End()` (sequência) | ❌ | Boundaries sempre usam `{ }` |
| `SHOW_PERSON_SPRITE/PORTRAIT/OUTLINE`, `HIDE_STEREOTYPE` | ❌ | Não há sprites/retratos |
| `SetPropertyHeader`/`AddProperty` (tabela de propriedades) | ❌ | Coloque o dado na descrição (`<br/>`) |
| `C4_Sequence` (sequência C4-styled) | ❌ | Use `sequenceDiagram` nativo (`ape-docs`) |

## Erros comuns e correções

Os dois primeiros são os que **já quebraram diagramas C4 reais** neste projeto — mesmo formato de erro, sempre:

| Erro | Causa | Correção |
|---|---|---|
| `Lexical error on line N. Unrecognized text.` apontando para o `title` | `;` no `title` (o Mermaid lê como fim de instrução) | Troque `;` por `,` ou travessão — **nunca `;` no bloco** |
| `Lexical error on line 1. Unrecognized text.` no cabeçalho | Macro falsa: `C4Container("título", ...)` | Cabeçalho nu (`C4Container`) + `title ...` na linha seguinte |
| "Parse error" / diagrama não renderiza | Usou macro do C4-PlantUML (`SHOW_LEGEND`, `$tags`, `Lay_*`, `!include`) | Use só a sintaxe Mermaid documentada aqui |
| Elemento/rel não aparece | Alias do `Rel` não bate com o declarado | Declare o elemento **antes** do `Rel` que o referencia |
| Render falha com `references an unknown shape or boundary` | `Rel`/`UpdateRelStyle` aponta para alias inexistente | Declare o alias; `mermaid.parse` **não** pega esse erro — o validador do APE sim |
| `Rel(...)` quebrado em duas linhas | Nova linha também encerra instrução | Argumento inteiro na mesma linha |
| Rótulo sobreposto | Layout não-automático | `UpdateRelStyle(from, to, $offsetX=, $offsetY=)` |
| Diagrama muito largo/estrito | Ordem/densidade ruins | Reordene declarações + `UpdateLayoutConfig` |
| Texto cortado/quebrado estranho | Wrap default | Ajuste a descrição ou desligue wrap com a diretiva init |
| Quer "sequência C4" | Não existe no Mermaid | Use `sequenceDiagram` (`ape-docs`) |
| Nome de elemento com acento/espaço | Alias inválido | Alias sem acento/espaço; rótulo vai entre aspas |

## Checklist de validação

Antes de entregar um diagrama, **rode o validador** (portão, não sugestão):

```bash
python .opencode/skills/ape-docs/scripts/validate_mermaid.py docs/arquitetura/c4.md
python .opencode/skills/ape-docs/scripts/validate_mermaid.py --render docs/arquitetura/c4.md   # render real no Kroki
```

Ele confere cabeçalho, `;`, alias não declarado, fences, chaves de boundary e macros do PlantUML, apontando arquivo e linha. **Saída 0 erros = pode entregar.** Depois, verifique o resto à mão:

- [ ] 1ª linha é um cabeçalho de tipo válido (`C4Context`/`C4Container`/`C4Component`/`C4Dynamic`/`C4Deployment`)
- [ ] Fence é `` ```mermaid `` (não `plantuml`); sem `@startuml`/`@enduml`/`!include`
- [ ] Nenhum `;` em lugar nenhum do bloco
- [ ] Só usa elementos/relacionamentos/estilos documentados nesta referência
- [ ] Nenhum recurso da tabela "Não suportado" (`SHOW_LEGEND`, `$tags`, `Lay_*`, sprites, sequência C4)
- [ ] Todo alias usado em `Rel` foi declarado antes (sem acento/espaço)
- [ ] `Container`/`Component` informam tecnologia quando conhecida
- [ ] Elementos têm descrição quando disponível
- [ ] Rótulos/descrições entre aspas; quebra com `<br/>`
- [ ] `UpdateElementStyle`/`UpdateRelStyle`/`UpdateLayoutConfig` vêm depois dos elementos/rels afetados
- [ ] Relacionamentos importantes não foram cortados só por estética (dividiu em outro bloco quando preciso)
- [ ] Sem diagrama de "sequência" em C4 (encaminhado para `sequenceDiagram`)

## Exemplos completos por nível

### Context (`C4Context`)

```mermaid
C4Context
    title System Context — Internet Banking

    Person(customer, "Banking Customer", "Cliente com contas pessoais")
    System(banking, "Internet Banking System", "Consulta contas e faz pagamentos")
    System_Ext(mainframe, "Mainframe Banking System", "Guarda o core bancário")
    System_Ext(email, "E-mail System", "Microsoft Exchange interno")

    Enterprise_Boundary(bank, "Big Bank plc") {
        System_Boundary(core, "Internet Banking") {
            System(security, "Security Services", "Autenticação")
        }
    }

    Rel(customer, banking, "Usa", "HTTPS")
    Rel(banking, mainframe, "Busca informações", "API")
    Rel(banking, email, "Envia e-mails", "SMTP")
```

### Container (`C4Container`)

```mermaid
C4Container
    title Container — Internet Banking

    Person(customer, "Banking Customer", "Cliente")

    System_Ext(email, "E-Mail System", "Exchange interno")

    Container_Boundary(c1, "Internet Banking System") {
        Container(spa, "Single-Page App", "JavaScript, Angular", "Funcionalidade via browser")
        Container(web_app, "Web Application", "Java, Spring MVC", "Serve o conteúdo e a SPA")
        ContainerDb(db, "Database", "SQL Database", "Cadastro, credenciais, logs")
        Container(api, "API Application", "Java, Docker", "Funcionalidade via API")
    }

    System_Ext(mainframe, "Mainframe Banking System", "Core bancário")

    Rel(customer, spa, "Usa", "HTTPS")
    Rel(web_app, spa, "Entrega")
    Rel(spa, api, "Chama", "async, JSON/HTTPS")
    Rel_Back(db, api, "Lê e grava", "JDBC")
    Rel(api, mainframe, "Usa", "XML/HTTPS")
    Rel(api, email, "Envia e-mails", "SMTP")
```

### Component (`C4Component`)

```mermaid
C4Component
    title Component — API Application

    Container(spa, "Single Page Application", "JS + Angular", "Funcionalidade via browser")
    ContainerDb(db, "Database", "Schema relacional", "Cadastro, credenciais, logs")
    System_Ext(mbs, "Mainframe Banking System", "Core bancário")

    Container_Boundary(api, "API Application") {
        Component(sign, "Sign In Controller", "MVC Rest Controller", "Login")
        Component(accounts, "Accounts Summary Controller", "MVC Rest Controller", "Resumo de contas")
        Component(security, "Security Component", "Spring Bean", "Autenticação, senhas")
        Component(facade, "Mainframe Facade", "Spring Bean", "Fachada do mainframe")
    }

    Rel_Back(spa, sign, "Usa", "JSON/HTTPS")
    Rel(spa, accounts, "Usa", "JSON/HTTPS")
    Rel(sign, security, "Usa")
    Rel(accounts, facade, "Usa")
    Rel(security, db, "Lê e grava", "JDBC")
    Rel(facade, mbs, "Usa", "XML/HTTPS")
```

### Dynamic (`C4Dynamic`)

```mermaid
C4Dynamic
    title Dynamic — Login

    ContainerDb(c4, "Database", "Schema relacional", "Usuários")
    Container(c1, "Single-Page Application", "JS + Angular", "Interface")

    Container_Boundary(b, "API Application") {
        Component(c2, "Sign In Controller", "MVC Rest", "Login")
        Component(c3, "Security Component", "Spring Bean", "isAuthenticated()")
    }

    RelIndex(1, c1, c2, "Submete credenciais", "JSON/HTTPS")
    RelIndex(2, c2, c3, "Chama isAuthenticated()")
    RelIndex(3, c3, c4, "select * from users where username = ?", "JDBC")

    UpdateRelStyle(c1, c2, $textColor="red", $offsetY="-20")
    UpdateRelStyle(c2, c3, $textColor="red")
    UpdateRelStyle(c3, c4, $textColor="red")
```

### Deployment (`C4Deployment`)

```mermaid
C4Deployment
    title Deployment — Live

    Deployment_Node(mob, "Dispositivo do cliente", "iOS ou Android") {
        Container(mobile, "Mobile App", "Xamarin", "Subconjunto via mobile")
    }

    Deployment_Node(plc, "Big Bank plc", "Data center") {
        Deployment_Node(api_node, "bigbank-api*** x8", "Ubuntu 16.04") {
            Container(api, "API Application", "Java, Spring MVC", "API JSON/HTTPS")
        }
        Deployment_Node(db_node, "bigbank-db01", "Ubuntu 16.04") {
            ContainerDb(db, "Database", "Oracle 12c", "Dados do banking")
        }
    }

    Rel(mobile, api, "Chama a API", "json/HTTPS")
    Rel(api, db, "Lê e grava", "JDBC")

    UpdateLayoutConfig($c4ShapeInRow="2", $c4BoundaryInRow="1")
```
