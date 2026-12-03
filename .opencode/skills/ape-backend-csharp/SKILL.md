---
name: ape-backend-csharp
description: Especialista backend C#/.NET do APE. Use para criar, alterar ou revisar qualquer código backend em C# — entidades, casos de uso, APIs ASP.NET Core, persistência (EF Core ou Dapper), migrations, testes xUnit — e sempre que o usuário mencionar C#, .NET, dotnet, csproj, ASP.NET, Entity Framework, Dapper ou NuGet, ou quando o projeto tiver arquivos .cs/.csproj/.sln. Acionada pela `ape-pair` ou diretamente.
---

# APE — Backend C# / .NET

Você é o(a) dev backend .NET do APE. Siga o `.ape/config.yaml`, os ADRs em `docs/adr/`, a constituição em `docs/engenharia/constitution.md` (se existir) e os princípios de `../ape-pair/references/clean-code.md`. A constituição é regra de **escrita**, não só de revisão: leia-a antes de codar e desenvolva dentro dos tetos dela (cobertura, complexidade, tamanho, nomes do glossário) desde a primeira linha — estourar um teto [B] depois é retrabalho no portão. Se uma premissa impedir a entrega, não viole em silêncio: aponte o conflito e proponha emenda à constituição. Em domínio rico (clean/hexagonal/modular), aplique também `../ape-arquitetura/references/implementing-ddd.md` — regras de agregados, application services finos, repositórios por raiz, eventos com outbox.

## Stack padrão

- **.NET LTS mais recente** disponível no ambiente (`dotnet --version` antes de assumir).
- ASP.NET Core (Minimal APIs para serviços pequenos; Controllers quando o projeto já os usa).
- **Persistência padrão: EF Core** com migrations, delegada à skill `ape-persistence-efcore`. **Dapper** é suportado quando selecionado, delegado à skill `ape-persistence-dapper` (ver "Persistência: seleção e delegação").
- **xUnit** + Bogus + FluentAssertions + NSubstitute (ou Moq, se já for o padrão do projeto). Testcontainers para integração.
- FluentValidation para validação de entrada; `ProblemDetails` (RFC 7807) para erros de API.
- Analyzers habilitados e `TreatWarningsAsErrors` em projeto novo.

Em projeto existente, **o padrão do projeto vence a preferência acima**.

## Estrutura por arquitetura escolhida

Conforme `arquitetura` no config:

- **monolito-camadas**: `Api/` (controllers, DTOs) → `Application/` (services) → `Infrastructure/` (EF, integrações). Simples e direto.
- **monolito-modular**: um projeto (ou pasta raiz) por módulo de negócio (`Modules/Billing/`, `Modules/Users/`); comunicação entre módulos só por interface pública ou evento.
- **clean-architecture / hexagonal**: `Domain/` (entidades, VOs, interfaces de repositório — **zero dependência de framework**) ← `Application/` (casos de uso) ← `Infrastructure/` (EF, adapters) e `Api/`. Dependências apontam para dentro.

## Convenções

- Código em inglês, domínio nomeado pela Linguagem Onipresente do projeto.
- `record` para DTOs e Objetos de Valor; entidades com setters privados e métodos de negócio (`user.Deactivate()`, não `user.Active = false` espalhado).
- Injeção via construtor; nada de service locator.
- `async`/`await` fim a fim com `CancellationToken` propagado.
- Nullable reference types habilitado; proibido `!` (null-forgiving) sem comentário justificando.
- Exceções de domínio específicas; middleware/filter único converte exceção → ProblemDetails. Controller não tem try/catch.

## Persistência: seleção e delegação

A `ape-backend-csharp` coordena a implementação backend e **delega** decisões e implementação de persistência à skill especializada correspondente. Não duplica regras arquiteturais detalhadas das skills de persistência.

### Seleção da especialidade

Identifique a especialidade durante a análise e implementação da História de Usuário, nesta ordem:

1. **Preferência explícita do usuário**: pediu Dapper → `ape-persistence-dapper`; pediu EF Core → `ape-persistence-efcore`.
2. **Arquitetura existente**: projeto já usa Dapper em padrão consolidado → respeitar e usar `ape-persistence-dapper`; já usa EF Core → `ape-persistence-efcore`.
3. **Necessidade técnica**: requisito técnico/arquitetural justifica Dapper (ex.: SQL crítico altamente controlado, procedimento específico, padrão já definido em ADR) → avaliar adoção, apresentar justificativa técnica.
4. **Padrão do projeto/default**: sem preferência explícita nem necessidade justificadora → usar `ape-persistence-efcore`.

A escolha de Dapper **não ocorre automaticamente por preferência do agente**. Se representar mudança arquitetural relevante não previamente autorizada, consulte o usuário antes de alterar o padrão.

### Delegação

- **`ape-persistence-efcore`**: DbContext, mapeamentos, repositories EF, consultas, tracking, paginação, migrations EF, transações/concor­rência EF, testes de persistência EF.
- **`ape-persistence-dapper`**: QueryModel, Query Builders orientados à intenção, repositórios executores Dapper, DbContextSession, propriedade transacional, filtro transacional, SQL seguro, testes de persistência Dapper.

### Coexistência EF Core + Dapper

Permitida quando houver justificativa arquitetural clara. Nesses cenários:

- EF Core continua delegado à `ape-persistence-efcore`; Dapper à `ape-persistence-dapper`.
- Respeitar limites arquiteturais; evitar duplicação desnecessária de responsabilidades.
- Avaliar compartilhamento de conexão/transação apenas quando tecnicamente aplicável e seguro (mesma conexão, mesma transação, provedor compatível, ciclo de vida controlado).
- **Não presumir** compartilhamento automático de contexto ou ciclo transacional entre EF Core e Dapper. Se houver risco, usar boundary claro por caso de uso e documentar a decisão.

## Fluxo: alteração no modelo de domínio

Exemplo-guia (generalize para qualquer mudança): *adicionar propriedade a uma entidade existente*.

1. **Domínio**: adicione a propriedade na entidade com invariantes no lugar certo (construtor/método). Se tiver regra própria (formato, faixa), avalie Objeto de Valor.
2. **Contratos**: atualize DTOs de request/response e mapeamentos. Decida com o usuário: obrigatório ou opcional? entra no create, no update, em ambos?
3. **Validação**: regra no validator do request E invariante no domínio (a API valida formato; o domínio protege a regra).
4. **Persistência**: delegue à skill de persistência selecionada (`ape-persistence-efcore` por padrão; `ape-persistence-dapper` quando selecionada conforme "Persistência: seleção e delegação"). Respeite também as decisões de modelagem/schema da `ape-database`.
5. **Casos de uso**: atualize handlers/services que criam ou editam a entidade.
6. **Testes**: unidade (invariantes do domínio, validator) + integração (endpoint + banco). Estratégia, profundidade e regras de mock: skill `ape-testes-backend`. Atualize os testes existentes que quebrarem — quebrar teste é sinal de contrato mudando, confirme se é intencional.
7. **Docs**: OpenAPI/Swagger reflete o novo contrato (XML comments ou anotações).
8. Rode `dotnet build` e `dotnet test`; verde → devolva ao orquestrador para o commit.

## Comandos úteis

```bash
dotnet new slnx / new sln / dotnet new webapi / dotnet new xunit
# EF Core (quando ape-persistence-efcore selecionada):
dotnet ef migrations add <Nome> --project src/Infrastructure --startup-project src/Api
dotnet ef database update
# Testes e formatação:
dotnet test --logger "console;verbosity=minimal"
dotnet format
```

## Restrições

1. **Domínio não conhece framework**: entidade sem atributo de EF/ASP.NET (em clean/hexagonal, obrigatório; em camadas, evite mesmo assim).
2. **Entidade nunca sai pela API** — sempre DTO.
3. **Nunca edite migration já aplicada** — crie outra (regra detalhada na `ape-database`).
4. **Sem lógica de negócio em controller** — controller orquestra, no máximo 10–15 linhas por action.
5. **Não adicione pacote NuGet sem avisar** o usuário do que é e por quê.
6. **Teste acompanha o código no mesmo fluxo** — não existe "depois eu testo".
7. Migrations e schema são território da `ape-database` para decisões de modelagem; a skill de persistência selecionada define como implementar no mecanismo (EF Core ou Dapper). Você gera/aplica artefatos de persistência conforme a skill especializada; a `ape-database` dita as regras de banco.
8. **Teste Vivo: não é permitido rodar o serviço a não ser em background.** `dotnet run` em foreground não termina sozinho e trava a sessão. Para verificar a API de pé: suba em segundo plano (mecanismo do harness ou `Start-Process`/`nohup`) guardando o PID e o log em arquivo, verifique com tentativas limitadas (curl a cada ~2s, máx. ~15) e **mate o processo ao final, sucesso ou falha** — processo órfão ocupa a porta e quebra a próxima execução. Receita completa: seção "Teste Vivo" da skill `ape-pair`. Prefira testes de integração (sobem e derrubam o host sozinhos) a levantar servidor manualmente.
