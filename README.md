# APE — Agentic Pair Engineering

![APE — Agentic Pair Engineering](docs/images/ape-overview.png)

**Engenharia de software colaborativa entre humanos e agentes de Inteligência Artificial.**

O APE é uma metodologia de engenharia de software inspirada em Extreme Programming (XP), orientada por Vertical Slice (História do Usuário HU), governança arquitetural e desenvolvimento incremental.

Seu propósito é ampliar a capacidade do engenheiro de software por meio da colaboração com agentes de IA especializados, preservando a autoridade humana sobre as decisões e priorizando qualidade, simplicidade, manutenibilidade e evolução contínua.

O APE não é apenas uma coleção de skills ou um agente de programação. É uma abordagem estruturada para conduzir o ciclo de engenharia de software, desde a descoberta do problema até a entrega e evolução do sistema.

## Origem

O APE nasceu como um fork do projeto [e-fast-ai](https://github.com/RAFAEL-SILVASOUZA/e-fast-ai), de Rafael Silva Souza.

A partir da estrutura original, o projeto evoluiu com novas especializações, aprimoramentos nas skills existentes e uma reorganização da orquestração, dando origem a uma metodologia própria.

Entre as principais evoluções estão:

- Separação entre orquestração arquitetural e orquestração de implementação.
- Constitution como fonte normativa das regras de engenharia do projeto.
- Descoberta funcional e geração de backlog a partir de narrativas.
- Especificação progressiva de histórias de usuário.
- Desenvolvimento orientado a Vertical Slice (História do Usuário HU).
- Especialização das responsabilidades de persistência, segurança, testes e revisão.
- Governança humana sobre decisões de negócio, arquitetura e tecnologia.

O projeto reconhece sua origem e preserva os créditos correspondentes ao trabalho original.

## O que é o APE?

O APE (Agentic Pair Engineering) é uma metodologia de desenvolvimento colaborativo entre engenheiros de software e agentes de IA especializados.

Sua proposta é combinar a capacidade analítica e decisória humana com a capacidade de execução, pesquisa e processamento dos agentes.

O engenheiro permanece responsável pelas decisões. Os agentes atuam como colaboradores especializados, capazes de analisar problemas, apresentar alternativas, questionar inconsistências, estruturar soluções e executar atividades sob orientação humana.

O resultado esperado é um processo de engenharia incremental, rastreável e orientado à entrega contínua de valor.

## Princípios fundamentais

| Princípio | Descrição |
|---|---|
| Human in the Loop | O usuário é a autoridade final sobre decisões de negócio, arquitetura e tecnologia. |
| Vertical Slice (História do Usuário HU) | O desenvolvimento é organizado em entregas verticais de valor, atravessando as camadas necessárias. |
| Qualidade desde a construção | Testes, revisão e conformidade fazem parte do desenvolvimento, não são etapas opcionais posteriores. |
| Evolução incremental | Arquitetura, documentação e implementação evoluem conforme as necessidades do produto. |
| Responsabilidades especializadas | Cada skill possui uma responsabilidade delimitada e uma fonte de conhecimento própria. |
| Governança explícita | As decisões aprovadas e as restrições do projeto são documentadas e respeitadas. |

### Autoridade decisória

A IA pode analisar, questionar, identificar riscos e sugerir alternativas, mas não possui autoridade para decidir pelo usuário.

Isso se aplica especialmente a:
- Requisitos e regras de negócio.
- Linguagens e tecnologias.
- Arquitetura e padrões.
- Banco de dados.
- Ferramentas e infraestrutura.
- Alterações de escopo.

**A IA recomenda. O usuário decide.**

## O ciclo APE

O processo de engenharia é organizado em cinco etapas complementares.

### 1. Descobrir

Compreender o problema, o contexto, os atores e os objetivos do produto.

A skill `ape-backlog` recebe ideias, narrativas ou especificações completas, conduz entrevistas para esclarecer necessidades e organiza as capacidades identificadas em histórias de usuário.

**Resultado:** `docs/produto/backlog.md`.

### 2. Especificar

Transformar as histórias do backlog em especificações funcionais suficientemente completas para orientar o desenvolvimento.

A skill `ape-story` enriquece as histórias com requisitos aplicáveis, regras de negócio, critérios de aceitação, plano de execução, fora de escopo e sugestões.

**Resultado:** histórias individualizadas e rastreáveis por ID, como `HU-001-nome-da-funcionalidade.md`.

### 3. Arquitetar

Consolidar o conhecimento do produto e as decisões aprovadas pelo usuário em uma estrutura arquitetural coerente.

O `ape-blueprint` coordena as especialidades necessárias para produzir e manter:

- Visão do sistema.
- Arquitetura de software.
- Architecture Decision Records (ADRs).
- Modelagem de dados (MER/DER).
- Fluxos de negócio.
- Glossário.
- Regras de negócio consolidadas.
- Documentação de segurança e demais aspectos transversais.

**Resultado:** documentação arquitetural complementar, rastreável e alinhada às decisões aprovadas.

### 4. Desenvolver

Implementar as histórias por meio de squads de desenvolvimento especializadas.

O `pair` coordena as atividades de backend, frontend, persistência, infraestrutura e testes, utilizando o backlog, as histórias, a constituição e a documentação arquitetural como referências.

O desenvolvimento acontece em fatias verticais, priorizando entregas funcionais e demonstráveis. Cada fatia é um comportamento construído em ciclos curtos de TDD — um teste que falha (RED), depois o mínimo para passar (GREEN) — e a refatoração acontece na fase de revisão, não durante a implementação.

**Resultado:** incrementos de software implementados e testados.

### 5. Evoluir

Validar as entregas, realizar revisões, obter feedback e atualizar o backlog conforme as necessidades identificadas.

O ciclo se repete continuamente, permitindo que o produto e sua arquitetura evoluam sem exigir que todo o sistema esteja especificado e implementado antecipadamente.

## Fluxo de trabalho

O fluxo representa as relações entre os artefatos e as responsabilidades dos agentes. Backlog e histórias são acionados manualmente, enquanto os orquestradores coordenam suas respectivas atividades.

```mermaid
flowchart TD
    A["Ideia / Narrativa"] --> B["ape-backlog"]
    B --> C["backlog.md"]
    C --> D["ape-story"]
    D --> E["HU-XXX.md"]

    U["Decisões e diretrizes do usuário"] --> AC["ape-constitution"]
    AC --> K["constitution.md"]

    E --> F["ape-blueprint"]
    U --> F
    K --> F

    F --> G["ADRs / MER-DER / Fluxos / Visão"]

    C --> P["ape-pair"]
    E --> P
    G --> P
    K --> P

    P --> Q["Squads de implementação"]
    Q --> R["Testes / Code Review"]
    R --> S["Entrega"]
    S --> T["Feedback e evolução"]
    T --> C

    K -.-> B
    K -.-> D
```

### Entradas e responsabilidades

| Artefato | Finalidade |
|---|---|
| `constitution.md` | Define as regras, restrições e padrões que o projeto deve obedecer. |
| `backlog.md` | Representa as capacidades do sistema que precisam ser construídas. |
| `HU-XXX.md` | Especifica individualmente uma história de usuário. |
| Decisões do usuário | Determinam escolhas de negócio, arquitetura e tecnologia. |
| Documentação arquitetural | Consolida as decisões e modelos que orientam a construção do sistema. |

A arquitetura não é uma etapa de autorização para começar a desenvolver tudo. Ela pode evoluir incrementalmente, acompanhando as necessidades das histórias selecionadas.

## Orquestradores

O APE possui dois orquestradores independentes, com responsabilidades distintas.

| Orquestrador | Responsabilidade |
|---|---|
| `ape-blueprint` | Coordena as squads responsáveis pela arquitetura, modelagem, decisões e documentação do sistema. |
| `pair` | Coordena as squads responsáveis pela implementação, testes, revisão e entrega do software. |

Os orquestradores delegam atividades às skills especialistas, consolidam os resultados e verificam sua conformidade com as regras do projeto.

Nenhum deles substitui a autoridade decisória do usuário.

## Skills do APE

O APE utiliza skills especializadas, organizadas por responsabilidade. Cada conhecimento deve possuir um lugar definido, evitando duplicações e conflitos de atribuição.

### Orquestração e especificação

| Skill | Responsabilidade |
|---|---|
| `ape-blueprint` | Orquestração arquitetural: ADRs, visão, modelagem, fluxos e documentação do sistema. |
| `pair` | Orquestração das squads de implementação e entrega de software. |
| `ape-backlog` | Descoberta funcional, entrevistas e organização das capacidades em histórias verticais. |
| `ape-story` | Enriquecimento individual das histórias com especificações e critérios de aceitação. |

`ape-backlog` e `ape-story` são ferramentas atômicas, acionadas manualmente pelo usuário, e não fazem parte da execução automática dos orquestradores.

### Arquitetura, governança e documentação

| Skill | Responsabilidade |
|---|---|
| `ape-arquitetura` | Arquitetura de software, DDD e decisões arquiteturais. |
| `ape-c4` | Modelagem e documentação da arquitetura utilizando C4. |
| `ape-constitution` | Constituição de engenharia e governança das regras do projeto. |
| `ape-database` | Modelagem de dados, schema e decisões relacionadas aos bancos de dados. |
| `ape-seguranca` | Segurança, autenticação, autorização, vulnerabilidades e proteção de dados. |
| `ape-docs` | Documentação técnica, fluxos, glossário e documentação viva do sistema. |

### Backend e persistência

| Skill | Especialidade |
|---|---|
| `ape-backend-csharp` | C# / .NET / ASP.NET Core. |
| `ape-backend-java` | Java e ecossistema Spring. |
| `ape-backend-node` | Node.js e TypeScript. |
| `ape-backend-python` | Python e frameworks backend. |
| `ape-persistence-efcore` | Persistência, repositories, consultas e Entity Framework Core. |
| `ape-persistence-dapper` | Persistência com Dapper, QueryModel, Query Builders orientados à intenção e transações explícitas. |

### Frontend

| Skill | Especialidade |
|---|---|
| `ape-frontend-angular` | Angular e seu ecossistema. |
| `ape-frontend-react` | React e seu ecossistema. |

### Qualidade, infraestrutura e entrega

| Skill | Responsabilidade |
|---|---|
| `ape-testes-backend` | Estratégia, execução e qualidade dos testes backend (antipadrões de teste). |
| `ape-testes-frontend` | Estratégia, execução e qualidade dos testes frontend. |
| `ape-code-review` | Revisão de código, arquitetura, segurança e qualidade; conduz a refatoração. |
| `ape-docker` | Containers, ambientes e infraestrutura local. |
| `ape-git` | Versionamento, branches, commits e integração de código. |
| `skill-creator` | Criação e manutenção de skills especializadas. |

## Constitution — Governança do projeto

A `constitution.md` é a principal referência normativa do APE dentro de cada projeto.

Ela estabelece as regras que todo o desenvolvimento deve obedecer, independentemente da linguagem, arquitetura ou tecnologia escolhida.

Pode conter, entre outras diretrizes:

- Princípios arquiteturais.
- Padrões de codificação.
- Requisitos mínimos de cobertura de testes.
- Limites de complexidade e duplicação.
- Convenções de nomenclatura.
- Práticas de segurança.
- Regras de persistência.
- Critérios de qualidade.
- Restrições específicas do projeto.

A constituição não é apenas uma referência para revisão: suas regras devem orientar a construção desde a primeira linha de código.

Qualquer conflito entre uma atividade solicitada e uma regra estabelecida deve ser identificado e apresentado ao usuário, nunca resolvido por violação silenciosa.

## Modelo de execução

A execução acontece por meio da colaboração entre os orquestradores e as skills especialistas.

**ape-blueprint**
- Analisa o contexto arquitetural.
- Identifica as especialidades necessárias.
- Delega atividades às skills correspondentes.
- Consolida e verifica os artefatos produzidos.

**ape-pair**
- Analisa a história e suas dependências.
- Planeja a implementação incremental em fatias verticais.
- Delega atividades às squads especialistas.
- Integra backend, frontend e persistência.
- Exige o ciclo RED→GREEN por fatia e coordena testes e revisão.
- Verifica a entrega e apresenta evidências.

Cada skill executa sua responsabilidade específica e devolve resultados que podem ser avaliados pelo orquestrador.

Quando o ambiente não oferece suporte a subagentes, o mesmo processo pode ser conduzido pelo agente principal, respeitando as mesmas responsabilidades e verificações.

## Resultados esperados

A aplicação da metodologia busca proporcionar:

- Entregas incrementais e utilizáveis.
- Arquitetura evolutiva e documentada.
- Maior rastreabilidade entre requisitos, decisões e código.
- Qualidade e conformidade contínuas.
- Redução de complexidade desnecessária.
- Melhor aproveitamento da capacidade dos agentes.
- Maior colaboração e produtividade.
- Evolução sustentável do software.

## Instalação e utilização

### Instalação

A instalação das skills APE é realizada manualmente neste momento. Até a disponibilização de uma CLI própria para instalação e gerenciamento das skills, siga os passos abaixo.

Copie a pasta `.opencode/` deste repositório para a raiz do seu projeto. Depois, conforme a ferramenta utilizada:

- **Claude Code** → renomeie a pasta para `.claude`. Pronto.
- **opencode** → utilize a pasta `.opencode/` como está. Curiosidade útil: o opencode também lê skills de `.claude/skills/`, então a pasta renomeada para `.claude` funciona nas duas ferramentas ao mesmo tempo, é o nome recomendado se você alterna entre elas.

A instalação contém somente skills, sem agentes ou configurações adicionais. Tudo roda no agente da sua conversa.

> **Nota:** Este procedimento é provisório. Uma CLI dedicada para instalação e gerenciamento das skills APE será disponibilizada futuramente.

### Utilização

Após a instalação, para utilizar o framework:

1. Prepare a constituição de engenharia do projeto.
2. Utilize `ape-backlog` para iniciar a descoberta e organização do produto.
3. Utilize `ape-story` para especificar as histórias.
4. Utilize `ape-blueprint` para estruturar a documentação arquitetural.
5. Utilize `ape-pair` para orquestrar a implementação.

## Filosofia

O APE parte de uma premissa simples: agentes de IA devem ampliar a capacidade de engenharia, não substituir a capacidade de decisão do engenheiro.

A metodologia busca estabelecer uma relação de colaboração em que humanos definem objetivos, tomam decisões e governam o projeto, enquanto agentes especializados ajudam a analisar, estruturar, implementar e validar soluções.

Não se busca automatizar indiscriminadamente todas as atividades, mas organizar a colaboração para que cada participante contribua onde possui maior capacidade.

**Engenharia colaborativa. Inteligência ampliada. Evolução contínua.**

---

## Origem e créditos

O APE é derivado do projeto [e-fast-ai](https://github.com/RAFAEL-SILVASOUZA/e-fast-ai), de Rafael Silva Souza.

O projeto original serviu como base para a estrutura inicial de skills e orquestração. O APE incorpora modificações, especializações e uma metodologia própria de engenharia de software.

Os créditos, avisos de autoria e obrigações de licença do projeto original devem ser preservados conforme os termos aplicáveis.

## Contribuições

Contribuições são bem-vindas, especialmente aquelas que aprimorem:

- A metodologia e seus princípios.
- A qualidade e especialização das skills.
- Os mecanismos de orquestração.
- A rastreabilidade e a governança.
- A documentação e os exemplos de utilização.

Toda contribuição deve respeitar a filosofia de responsabilidades delimitadas, simplicidade pragmática e autoridade decisória humana.
