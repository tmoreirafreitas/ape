# QueryModel e Query Builders

## QueryModel

`QueryModel` representa uma operação SQL definida, mas não executada. Ele é o contrato entre definição (builder) e execução (repositório).

### Contrato

```csharp
namespace MyApp.Infrastructure.Persistence.Dapper;

public sealed class QueryModel
{
    public QueryModel(string operationName, string sql, object? parameters = null)
    {
        if (string.IsNullOrWhiteSpace(operationName))
            throw new ArgumentException("OperationName is required.", nameof(operationName));
        if (string.IsNullOrWhiteSpace(sql))
            throw new ArgumentException("Sql is required.", nameof(sql));

        OperationName = operationName;
        Sql = sql;
        Parameters = parameters;
    }

    public string OperationName { get; }
    public string Sql { get; }
    public object? Parameters { get; }
    public QueryModel? Next { get; private set; }

    public QueryModel Then(QueryModel next)
    {
        ArgumentNullException.ThrowIfNull(next);
        if (ReferenceEquals(this, next))
            throw new InvalidOperationException("A QueryModel cannot be chained to itself.");

        var tail = this;
        while (tail.Next is not null)
            tail = tail.Next;

        tail.Next = next;
        return this;
    }
}
```

### Decisões e razões

- **`sealed` + setters privados**: reduz mutação acidental. Simplicidade primeiro; imutabilidade total com reconstrução de cadeia é possível, mas adiciona complexidade. A proteção mínima aqui evita alteração externa de `Next`.
- **`OperationName` obrigatório**: nome semântico para logs, tracing e APM. Padronizar como `Context/Intent` ou `Intent` consistente no projeto (ex.: `Orders/CreateOrder`).
- **`Parameters` como `object?`**: compatível com Dapper (objetos anônimos, `DynamicParameters`, dicionários). Não impor abstração própria sem necessidade.
- **Sem delegates/funcs de execução**: o modelo não executa; evita esconder lógica e acoplamento.
- **Sem conexão/transação/materialização**: essas responsabilidades pertencem ao contexto/repositório.

### Semântica de encadeamento

| Aspecto | Regra | Por quê | Como validar |
|---|---|---|---|
| Ordem | Execução sequencial, na ordem encadeada. | Operações compostas dependem de previsibilidade. | Teste unitário verifica ordem de visita/execução. |
| Falha | Exceção interrompe a cadeia; operações seguintes não executam. | Evita efeitos parciais invisíveis. | Teste de integração/unitário com falha na 1ª/2ª operação. |
| Contexto | Mesma `IDbConnection` e `IDbTransaction` para toda a cadeia. | Atomicidade e consistência. | Repositório passa `_context.Connection` e `_context.Transaction` em cada comando. |
| Resultados intermediários | Não presumir disponibilidade automática como parâmetros da próxima operação. | `Parameters` é definido na construção; Dapper não retroalimenta valores gerados. | Para dependência, usar CTE/`OUTPUT`/`RETURNING` ou execução controlada pelo repositório. |
| Parâmetros estáticos | Parâmetros são avaliados no momento da construção do `QueryModel`. | Evita mágica e estado oculto. | Revisão de código: não há callbacks/lazy evaluation. |

### Quando NÃO encadear

Não use cadeia quando a próxima operação depende de valor gerado pelo banco e o provedor/consulta não suporta composição segura em uma única instrução. Nesse caso, o repositório executa passos sequenciais controlados, mantendo a mesma transação.

## Query Builders orientados à intenção

Query Builders centralizam SQL e parâmetros. Eles tornam a intenção explícita e evitam SQL espalhado.

### Regras

- **Fazer**: método por intenção; nome semântico; SQL parametrizado; retornar `QueryModel`; compor com `Then` quando fizer sentido.
- **Não fazer**: executar SQL; injetar `DbContextSession`; acessar repositório; materializar entidade; conter regra de negócio; concatenar valores dinâmicos.
- **Por quê**: definição é testável, rastreável e revisável sem infraestrutura.
- **Validar**: busca por `QueryAsync/ExecuteAsync/Connection/Transaction` em builders deve retornar vazio.

### Identificadores dinâmicos

Valores de dados são parâmetros. Identificadores SQL (tabela, coluna, direção de ordenação) **não** podem ser parametrizados pelo Dapper. Se houver necessidade real:

```csharp
private static readonly IReadOnlyDictionary<string, string> SortColumns =
    new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase)
    {
        ["createdAt"] = "created_at",
        ["total"] = "total_amount"
    };

public static QueryModel ListOrders(string sortBy, bool desc)
{
    if (!SortColumns.TryGetValue(sortBy, out var column))
        throw new ArgumentOutOfRangeException(nameof(sortBy), "Invalid sort column.");

    var direction = desc ? "DESC" : "ASC";
    var sql = $"""
        SELECT id, customer_id, total_amount, created_at
        FROM orders
        ORDER BY {column} {direction}, id ASC
        LIMIT @Limit OFFSET @Offset;
        """;
    // ... parameters for Limit/Offset
}
```

A whitelist é obrigatória. Sem whitelist, há risco de SQL Injection por identificador.

### Exemplo: builder estático

```csharp
public static class OrderQueries
{
    public static QueryModel GetOrderById(Guid orderId) => new(
        operationName: "Orders/GetOrderById",
        sql: """
            SELECT o.id, o.customer_id, o.total_amount, o.status, o.created_at
            FROM orders o
            WHERE o.id = @OrderId;
            """,
        parameters: new { OrderId = orderId });

    public static QueryModel CreateOrder(Guid orderId, Guid customerId, decimal totalAmount) => new(
        operationName: "Orders/CreateOrder",
        sql: """
            INSERT INTO orders (id, customer_id, total_amount, status, created_at)
            VALUES (@OrderId, @CustomerId, @TotalAmount, @Status, @CreatedAt);
            """,
        parameters: new
        {
            OrderId = orderId,
            CustomerId = customerId,
            TotalAmount = totalAmount,
            Status = "Created",
            CreatedAt = DateTimeOffset.UtcNow
        });

    public static QueryModel CreateOrderAudit(Guid orderId, string action, DateTimeOffset occurredAt) => new(
        operationName: "Orders/CreateOrderAudit",
        sql: """
            INSERT INTO order_audit (order_id, action, occurred_at)
            VALUES (@OrderId, @Action, @OccurredAt);
            """,
        parameters: new { OrderId = orderId, Action = action, OccurredAt = occurredAt });

    public static QueryModel CreateOrderWithAudit(Guid orderId, Guid customerId, decimal totalAmount)
    {
        var now = DateTimeOffset.UtcNow;
        return CreateOrder(orderId, customerId, totalAmount)
            .Then(CreateOrderAudit(orderId, "Created", now));
    }
}
```

> Observação: o exemplo usa parâmetros estáticos definidos na construção. Se a auditoria precisasse de ID gerado pelo banco na primeira operação, não encadear com parâmetro desconhecido; usar `RETURNING`/`OUTPUT` em instrução única composta ou execução controlada pelo repositório.

## Padrões por tipo de operação

### SELECT

Retorna `QueryModel`; repositório decide `QueryAsync`, `QueryFirstOrDefaultAsync` ou `QuerySingleOrDefaultAsync`.

### INSERT/UPDATE/DELETE

Retorna `QueryModel`; repositório usa `ExecuteAsync`. Para retorno de dados gerados, incluir `RETURNING`/`OUTPUT` quando suportado e usar método de query apropriado.

### Operação composta

Encadear com `Then(...)` apenas quando operações forem independentes em parâmetros ou compostas na mesma instrução SQL compatível.

### Múltiplos resultados

Builder define SQL com múltiplos `SELECT`s; repositório executa com `QueryMultipleAsync` e mapeia explicitamente.

### Dependente de valor gerado pelo banco

Preferências, nesta ordem, conforme suporte e clareza:
1. **Instrução única composta** (CTE, `OUTPUT`, `RETURNING`) — mantém atomicidade e evita ida-e-volta.
2. **Execução sequencial controlada no repositório** — mesma transação, captura resultado e passa para próxima operação.
3. **Evitar** solução que inventa binding mágico no `QueryModel`.

## Checklist

- [ ] Método tem nome de intenção.
- [ ] SQL usa parâmetros para valores dinâmicos.
- [ ] Identificador dinâmico, se existir, passa por whitelist.
- [ ] Builder não executa SQL nem acessa infraestrutura.
- [ ] Cadeia não depende de resultado intermediário invisível.
- [ ] `OperationName` é estável e útil para observabilidade.
