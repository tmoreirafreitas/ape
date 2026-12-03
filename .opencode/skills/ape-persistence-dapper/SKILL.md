---
name: ape-persistence-dapper
description: Especialista em persistência .NET com Dapper no APE, baseado no Intent-Based Dapper Repository Pattern. Use para projetar, implementar, refatorar ou revisar persistência com Dapper — QueryModel, Query Builders orientados à intenção, repositórios executores, DbContextSession, transações explícitas, action filter transacional e testes de persistência. Ative quando o usuário mencionar Dapper, SQL com Dapper, QueryModel, query builder, transação explícita com Dapper, repositório Dapper, ou quando o projeto usar Dapper para acesso a dados. Delegada pela `ape-backend-csharp` quando Dapper for a especialidade de persistência selecionada.
---

# APE — Persistência com Dapper

## Finalidade

Formalizar e aplicar o **Intent-Based Dapper Repository Pattern**: persistência em .NET com Dapper baseada em separação entre definição e execução de SQL, operações declaradas por intenção, encadeamento por `QueryModel` e gerenciamento transacional com propriedade explícita.

Esta skill orienta análise, implementação, refatoração e validação. Ela não é apenas geradora de código: antes de alterar, inspecione a arquitetura existente, respeite convenções do projeto e valide aderência técnica.

## Quando ativar

- Criar ou alterar persistência com Dapper em projeto .NET.
- Definir `QueryModel`, Query Builders, repositórios executores ou `DbContextSession`.
- Implementar gerenciamento transacional com Dapper em ASP.NET Core.
- Revisar segurança SQL, confiabilidade transacional, observabilidade ou testes de persistência Dapper.
- Integrar Dapper com EF Core no mesmo projeto, quando houver justificativa.

## Princípios arquiteturais

| Princípio | O que significa | Como validar |
|---|---|---|
| **Intent over Implementation** | Operações expressam finalidade de negócio (`CreateOrderWithAudit`), não mecânica genérica (`Insert`). | Nomes de método/comando revelam intenção; não há `ExecuteSql`, `RunQuery` genéricos sem contexto. |
| **Definition over Execution** | Query Builders definem SQL/parâmetros; `QueryModel` representa operação/cadeia; repositórios executam; `DbContextSession` controla conexão/transação. | SQL está em builder; execução Dapper está em repositório; estado transacional está no contexto. |
| **Explicit Transaction Ownership** | Toda transação tem responsável único. Só quem iniciou confirma ou desfaz. | `Begin/Commit/Rollback` exigem identidade de proprietário; filtro não finaliza transação de caso de uso. |
| **Persistence Boundary** | SQL, materialização e hidratação pertencem à infraestrutura de persistência. | Casos de uso não chamam Dapper, não montam SQL, não recebem `IDbConnection`. |
| **Simplicidade arquitetural** | SOLID pragmático, KISS, YAGNI. Sem abstrações sem necessidade demonstrável. | Cada componente tem motivo claro; não há framework interno ou generic repository escondendo Dapper sem ganho. |

## Fluxo de execução

```text
Endpoint → Action Filter → Caso de Uso → Repositório → Query Builder → QueryModel → Dapper → DbContextSession
```

- **Endpoint**: recebe requisição, delega ao caso de uso; sem SQL, sem transação manual desnecessária.
- **Action Filter**: em verbos de escrita, pode iniciar transação automática **apenas se não houver uma ativa**; finaliza somente a que iniciou.
- **Caso de Uso**: orquestra regra de negócio; pode iniciar transação própria quando precisar de atomicidade explícita; não conhece Dapper.
- **Repositório**: obtém `QueryModel` do builder, executa com Dapper, propaga `CancellationToken`, passa `_context.Transaction`, hidrata/materializa.
- **Query Builder**: define SQL parametrizado e parâmetros; retorna `QueryModel`; não executa.
- **QueryModel**: carrega `OperationName`, `Sql`, `Parameters`, `Next`; encadeia com `Then(...)`; não executa.
- **DbContextSession**: detém `IDbConnection`, `IDbTransaction?`, propriedade e invariantes transacionais.

## Componentes obrigatórios

### QueryModel

- Propriedades: `OperationName`, `Sql`, `Parameters`, `Next`.
- Encadeamento fluente por `Then(...)`, preservando ordem.
- Sem execução SQL, sem conexão/transação, sem materialização, sem regra de negócio, sem delegates de execução.
- Avaliar imutabilidade/proteção contra mutação acidental após construção, mantendo simplicidade.
- Cadeia é sequencial e compartilha conexão/transação; falha interrompe. Não presumir que valor gerado pelo banco em uma operação esteja disponível como parâmetro da próxima sem estratégia explícita (CTE, `OUTPUT`/`RETURNING`, ou execução sequencial controlada no repositório).

Detalhes: [references/query-model.md](references/query-model.md).

### Query Builders orientados à intenção

- Classe dedicada por agregado/contexto de persistência; métodos estáticos ou estrutura equivalente.
- Cada método = uma intenção; retorna `QueryModel`; centraliza SQL e parâmetros.
- Pode compor operações por encadeamento, mas não executa, não conhece repositório/conexão/transação, não materializa.
- Parametrização obrigatória para valores dinâmicos. Identificadores SQL dinâmicos (tabela/coluna) não são parâmetros — só com whitelist/validação explícita.

Detalhes: [references/query-model.md](references/query-model.md).

### DbContextSession

- Responsável por conexão e ciclo de vida transacional, compartilhado por requisição (`Scoped`).
- Expõe `IDbConnection`, `IDbTransaction?`, `HasActiveTransaction`, `BeginTransaction`, `Commit`, `Rollback`, `DisposeAsync`.
- Propriedade explícita: identificador/token de proprietário ou mecanismo equivalente seguro e compreensível.
- Invariantes obrigatórias: sem duas transações simultâneas no mesmo contexto; sem assumir transação ativa de terceiro; commit/rollback só pelo proprietário; sem finalização duplicada; validar estado antes de finalizar; descarte adequado; limpar estado interno após finalização; consistente diante de exceções; não é mecanismo concorrente.
- Propriedade lógica é diferente de transação aninhada. Não implementar nested transactions sem necessidade real e semântica formal.

Detalhes: [references/transaction-management.md](references/transaction-management.md).

### Repositórios executores

- Injetam `DbContextSession`; obtêm `QueryModel` dos builders; não constroem SQL nem `QueryModel`.
- Executam com Dapper, propagam `CancellationToken`, passam `_context.Transaction`.
- Hidratação/materialização fica no repositório. Para multi-resultado, mapear explicitamente.
- Métodos conforme necessidade: `ExecuteAsync`, `QueryAsync<T>`, `QueryFirstOrDefaultAsync<T>`, `QuerySingleOrDefaultAsync<T>`, `QueryMultipleAsync`.
- Para cadeias com dependência de resultado intermediário, o repositório pode executar passos controladamente; não empurrar essa orquestração para o `QueryModel`.

Detalhes: [references/architecture.md](references/architecture.md).

### Action Filter transacional

- Gerencia transações automáticas em POST, PUT, PATCH, DELETE.
- Implementar como `IAsyncActionFilter` (envolve execução da action e captura exceção no pipeline de action; permite decidir commit/rollback com base no resultado da action). Documentar limitação: falhas após a action (serialização de resposta, result filters posteriores, escrita da resposta) podem ocorrer depois do commit — avaliar middleware/UnitOfWork se o projeto exigir semântica mais ampla.
- Nunca assumir propriedade de transação iniciada pelo caso de uso. Confirmar somente transação própria ainda ativa. Rollback em exceção não tratada. Tratar falha em commit/rollback. Respeitar `CancellationToken`.
- Registrar filtro e contexto como `Scoped`. Nunca `Singleton` ou `Transient`.

Detalhes: [references/transaction-management.md](references/transaction-management.md).

### Gerenciamento transacional por caso de uso

- Caso de uso pode iniciar transação própria para atomicidade entre múltiplos repositórios/operações.
- Fluxo: verificar transação ativa; iniciar se necessário e registrar propriedade; executar; commit no sucesso; rollback na falha; respeitar transação externa; propagar `CancellationToken`.
- Se transação for externa, o caso de uso não finaliza. Se for própria, finaliza em `try/catch/finally` ou padrão equivalente seguro.

Detalhes: [references/transaction-management.md](references/transaction-management.md).

## Regras obrigatórias

### Segurança
- Parametrizar sempre valores dinâmicos. Sem concatenação/interpolação de valor em SQL.
- Identificadores dinâmicos só com whitelist estrita.
- Não logar SQL com parâmetros sensíveis em claro; mascarar/redigir.
- Conexão/transação compartilhada por contexto: sem uso concorrente.

### Confiabilidade
- Propagar `CancellationToken` em operações assíncronas Dapper/caso de uso.
- Tratar exceções preservando consistência transacional.
- Em falha de commit, não presumir sucesso; registrar, propagar e deixar estado claro.
- Descartar recursos (`DisposeAsync`); limpar estado do contexto.
- Não engolir exceção de rollback; se rollback falhar, registrar e propagar exceção relevante.

### Observabilidade
- `OperationName` padronizado e estável, útil para log/APM/trace.
- Logs estruturados com operação, correlação, duração e resultado; sem dados sensíveis.
- Correlacionar com trace/span existente (OpenTelemetry/APM) quando disponível.
- Não criar acoplamento rígido com um vendor de APM; integrar por convenções/abstrações já usadas no projeto.

## Restrições (não fazer)

1. SQL em casos de uso ou serviços de aplicação.
2. SQL ou `QueryModel` construído em repositórios.
3. Query Builders executando SQL.
4. `QueryModel` materializando entidades.
5. Action Filter finalizando transação de terceiros.
6. Caso de uso finalizando transação que não possui.
7. Transação aberta durante integração externa demorada sem justificativa.
8. Contexto/filtro como `Singleton` ou `Transient`.
9. Abstrações escondendo desnecessariamente comportamento real do Dapper.
10. Transações aninhadas sem semântica formal definida.

## Comportamento esperado do agente

1. **Analisar antes de implementar**: arquitetura, convenções, componentes existentes, provedor de banco, compatibilidade.
2. **Identificar reutilização**: `DbContextSession`, filtros, builders, padrões de repositório, testes.
3. **Planejar antes de alterar**: impacto, arquivos, riscos transacionais, migração/refatoração.
4. **Implementar incrementalmente**: preservar contratos existentes; distinguir implementação nova de refatoração.
5. **Criar/atualizar testes**: unitários e integração conforme aplicável.
6. **Validar**: compilação, testes, aderência às restrições.
7. **Reportar**: decisões técnicas, trade-offs, limitações, pontos que dependem do provedor/pipeline/Dapper.

Em projeto existente, não substituir componente funcional sem necessidade demonstrável. Se a decisão for mudança arquitetural relevante não autorizada, consultar o usuário.

## Checklist de aderência

- [ ] SQL apenas em Query Builders; valores dinâmicos parametrizados.
- [ ] `QueryModel` simples, sem execução/materialização/delegates.
- [ ] Repositório executa Dapper e hidrata; não constrói SQL/QueryModel.
- [ ] `DbContextSession` com propriedade explícita e invariantes transacionais.
- [ ] Filtro transacional só finaliza transação própria; `Scoped`.
- [ ] Caso de uso respeita propriedade transacional.
- [ ] Sem transação aberta em integração externa demorada.
- [ ] `CancellationToken` propagado.
- [ ] `OperationName` e logs estruturados sem dados sensíveis.
- [ ] Testes unitários e integração cobrindo cenários transacionais críticos.

## Referências

- [Arquitetura e componentes](references/architecture.md) — responsabilidades, fluxo, repositórios, execução de cadeias, observabilidade e fronteiras.
- [Gerenciamento transacional](references/transaction-management.md) — `DbContextSession`, propriedade, action filter, casos de uso, integrações externas, outbox.
- [QueryModel e Query Builders](references/query-model.md) — contrato, encadeamento, semântica de execução, SQL seguro, exemplos de intenções.
- [Estratégia de testes](references/testing-strategy.md) — cobertura unitária/integração, cenários obrigatórios, limites de mocks.
- [Exemplos completos](references/examples.md) — fluxos ponta a ponta em C# com APIs reais do .NET/Dapper.

## Princípio fundamental

A persistência com Dapper deve tornar a intenção explícita, isolar a execução SQL na infraestrutura, e tratar transações como um recurso com propriedade clara — simples o suficiente para ser compreendida, rigorosa o suficiente para ser confiável.
