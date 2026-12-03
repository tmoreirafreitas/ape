# Arquitetura e Componentes

## Visão geral

O Intent-Based Dapper Repository Pattern separa claramente:

| Componente | Responsabilidade | Não faz |
|---|---|---|
| Query Builder | Define SQL e parâmetros por intenção | Não executa, não abre conexão, não materializa |
| QueryModel | Representa operação e encadeamento | Não executa, não conhece infra, não tem regra de negócio |
| Repositório | Executa QueryModel com Dapper e materializa | Não constrói SQL/QueryModel, não decide regra de negócio |
| DbContextSession | Gerencia conexão, transação e propriedade | Não executa SQL de negócio, não é concorrente |
| Action Filter | Inicia/finaliza transação automática própria em escrita | Não finaliza transação de terceiros |
| Caso de Uso | Orquestra negócio e atomicidade de aplicação | Não conhece Dapper/SQL/IDbConnection |

## Fluxo detalhado

```text
HTTP Request
  -> Endpoint/Controller (valida entrada, delega)
  -> Action Filter (POST/PUT/PATCH/DELETE: inicia tx própria se não houver ativa)
    -> Caso de Uso (opcionalmente inicia tx própria; orquestra)
      -> Repositório (obtém QueryModel do builder)
        -> Query Builder (retorna QueryModel)
      -> Repositório (executa com Dapper usando DbContextSession)
        -> DbContextSession (Connection + Transaction)
    -> Caso de Uso (commit/rollback se for dono)
  -> Action Filter (commit/rollback se for dono)
HTTP Response
```

## Fronteiras

### Casos de uso / aplicação

- Podem depender de interfaces de repositório definidas na camada interna, conforme arquitetura do projeto.
- Não podem depender de `SqlConnection`, `IDbConnection`, `Dapper`, `QueryModel` concreto de infraestrutura, ou SQL strings.
- Podem controlar transação por meio de abstração de unidade transacional/contexto, desde que a abstração não vaze detalhes do Dapper.

### Infraestrutura de persistência

- Contém builders, QueryModel, DbContextSession, repositórios concretos, mapeamentos/hidratação Dapper.
- Conhece o provedor de banco e suas particularidades (`RETURNING`, `OUTPUT`, tipos, paginação).

### API/Host

- Configura DI (`Scoped`), registra filtro, configura observabilidade/telemetria.
- Não contém SQL.

## Repositórios executores

### Responsabilidades

- Obter `QueryModel` do Query Builder.
- Escolher método Dapper adequado.
- Passar `Connection`, `Transaction`, `commandTimeout` quando aplicável, e `CancellationToken`.
- Materializar entidades/DTOs de persistência conforme contrato do repositório.
- Controlar execução sequencial quando a cadeia exigir resultado intermediário.

### Métodos Dapper

| Método | Uso | Observação |
|---|---|---|
| `ExecuteAsync` | INSERT/UPDATE/DELETE sem retorno de linhas | Retorna linhas afetadas; útil para validar expectativa quando aplicável. |
| `QueryAsync<T>` | listas | Materializa coleção; cuidado com paginação e volume. |
| `QueryFirstOrDefaultAsync<T>` | 0..1 registro, primeiro se houver | Bom para buscas por filtro não-único onde primeiro é aceitável. |
| `QuerySingleOrDefaultAsync<T>` | 0..1 registro, erro se mais de um | Use quando unicidade é esperada. |
| `QuerySingleAsync<T>` | exatamente 1 | Falha explícita se ausente/duplicado. |
| `QueryMultipleAsync` | múltiplos result sets | `await using` no `GridReader`; consumir na ordem definida. |

### Propagação de CancellationToken

Dapper aceita `CommandDefinition`, que suporta `CancellationToken`:

```csharp
var command = new CommandDefinition(
    query.Sql,
    query.Parameters,
    transaction: _context.Transaction,
    cancellationToken: cancellationToken);

return await _context.Connection.QueryAsync<OrderRow>(command);
```

Propagar o token do endpoint/caso de uso até o repositório. Não ignorar token silenciosamente.

### Execução de QueryModel encadeado

Para cadeias simples, iterar nós em ordem:

```csharp
private async Task ExecuteChainAsync(QueryModel query, CancellationToken ct)
{
    for (var current = query; current is not null; current = current.Next)
    {
        var command = new CommandDefinition(
            current.Sql,
            current.Parameters,
            _context.Transaction,
            cancellationToken: ct);

        await _context.Connection.ExecuteAsync(command);
    }
}
```

Para cadeias com dependência de valor gerado pelo banco, **não** usar esse loop cego. O repositório deve executar o passo que gera valor, capturar o resultado e construir/executar o próximo comando explicitamente.

### Hidratação

- Hidratação de entidades pertence ao repositório/infra.
- Pode usar `splitOn`, multi-mapping, `QueryMultiple`, ou mapeamento manual.
- Não expor modelos de linha/DTOs Dapper para domínio se o projeto usa domínio rico; converter explicitamente.
- Em projetos simples/camadas, manter consistência com o padrão existente.

## Observabilidade

- **OperationName**: vem do `QueryModel`. Usar nome estável, sem dados variáveis.
- **Logs estruturados**: incluir `operation`, `elapsedMs`, `rows`, `transactionOwner`, `correlationId/traceId` quando disponível.
- **Sensibilidade**: nunca logar valores de parâmetros sensíveis (senha, token, documento, cartão). Se necessário, logar apenas nomes de parâmetros ou contagem.
- **OpenTelemetry/APM**: criar span/atividade por operação de persistência quando o projeto já usa OTel/APM. Nomear span com `OperationName`; anexar tags seguras (`db.system`, `db.operation`, `db.name` conforme convenção). Não incluir SQL bruto com dados sensíveis se política do projeto restringir.

## Compatibilidade e coexistência com EF Core

Quando o projeto usa EF Core e Dapper:

- Definir claramente qual mecanismo atende cada caso. Não duplicar responsabilidade sem justificativa.
- `ape-persistence-efcore` rege EF Core; `ape-persistence-dapper` rege Dapper.
- Compartilhamento de conexão/transação entre EF Core e Dapper só quando tecnicamente seguro e explicitamente configurado (mesma conexão, mesma transação, mesmo provedor). Não presumir compartilhamento automático.
- Avaliar nível de isolamento, enlistamento e ciclo de vida do contexto EF Core antes de combinar.
- Se houver risco de inconsistência, preferir boundary claro por caso de uso.

## Decisões técnicas a registrar

Ao implementar, registre quando aplicável:

- Provedor de banco e recursos usados (`OUTPUT`, `RETURNING`, CTE, paginação).
- Estratégia de propriedade transacional (token/owner id).
- Tipo de filtro (`IAsyncActionFilter`) e limitações aceitas.
- Estratégia de integração externa (antes da transação / outbox).
- Convenções de `OperationName` e observabilidade.
