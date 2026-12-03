# Exemplos Completos

Os exemplos abaixo usam APIs reais do .NET e Dapper. Adapte namespace, provider SQL, tipos e convenções ao projeto existente. O SQL está escrito em estilo PostgreSQL quando usa `RETURNING`; para SQL Server use `OUTPUT INSERTED...`; para outros provedores, ajuste conforme suporte.

## Scaffolding comum

```csharp
// Domain/Application contracts (simplificados)
public sealed record Order(Guid Id, Guid CustomerId, decimal TotalAmount, string Status, DateTimeOffset CreatedAt);
public sealed record CreateOrderCommand(Guid OrderId, Guid CustomerId, decimal TotalAmount);

public interface IOrderRepository
{
    Task<Order?> GetByIdAsync(Guid orderId, CancellationToken ct);
    Task CreateAsync(Order order, CancellationToken ct);
    Task CreateWithAuditAsync(Order order, CancellationToken ct);
}

public interface IOrderAuditRepository
{
    Task AddAsync(Guid orderId, string action, CancellationToken ct);
}
```

```csharp
// Infrastructure/Persistence/Dapper/QueryModel.cs
public sealed class QueryModel
{
    public QueryModel(string operationName, string sql, object? parameters = null)
    {
        if (string.IsNullOrWhiteSpace(operationName)) throw new ArgumentException("OperationName is required.", nameof(operationName));
        if (string.IsNullOrWhiteSpace(sql)) throw new ArgumentException("Sql is required.", nameof(sql));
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
        if (ReferenceEquals(this, next)) throw new InvalidOperationException("A QueryModel cannot be chained to itself.");
        var tail = this;
        while (tail.Next is not null) tail = tail.Next;
        tail.Next = next;
        return this;
    }
}
```

```csharp
// Infrastructure/Persistence/Dapper/IDbContextSession.cs
public readonly record struct TransactionOwnership(Guid Value)
{
    public static TransactionOwnership New() => new(Guid.NewGuid());
    public static TransactionOwnership None => default;
    public bool IsNone => Value == Guid.Empty;
}

public interface IDbContextSession : IAsyncDisposable
{
    IDbConnection Connection { get; }
    IDbTransaction? Transaction { get; }
    bool HasActiveTransaction { get; }
    Task<TransactionOwnership> BeginTransactionAsync(CancellationToken ct = default);
    Task CommitAsync(TransactionOwnership ownership, CancellationToken ct = default);
    Task RollbackAsync(TransactionOwnership ownership, CancellationToken ct = default);
}
```

> A implementação de referência do `DbContextSession` está em [transaction-management.md](transaction-management.md).

## 1. Consulta simples

### Query Builder

```csharp
public static class OrderQueries
{
    public static QueryModel GetOrderById(Guid orderId) => new(
        operationName: "Orders/GetOrderById",
        sql: """
            SELECT id, customer_id, total_amount, status, created_at
            FROM orders
            WHERE id = @OrderId;
            """,
        parameters: new { OrderId = orderId });
}
```

### Repositório

```csharp
using Dapper;

public sealed class OrderRepository : IOrderRepository
{
    private readonly IDbContextSession _context;

    public OrderRepository(IDbContextSession context) => _context = context;

    public async Task<Order?> GetByIdAsync(Guid orderId, CancellationToken ct)
    {
        var query = OrderQueries.GetOrderById(orderId);
        var command = new CommandDefinition(
            query.Sql,
            query.Parameters,
            transaction: _context.Transaction,
            cancellationToken: ct);

        var row = await _context.Connection.QuerySingleOrDefaultAsync<OrderRow>(command);
        return row is null ? null : row.ToDomain();
    }

    // outros métodos omitidos por brevidade
    public Task CreateAsync(Order order, CancellationToken ct) => throw new NotImplementedException();
    public Task CreateWithAuditAsync(Order order, CancellationToken ct) => throw new NotImplementedException();

    private sealed record OrderRow(Guid Id, Guid Customer_Id, decimal Total_Amount, string Status, DateTimeOffset Created_At)
    {
        public Order ToDomain() => new(Id, Customer_Id, Total_Amount, Status, Created_At);
    }
}
```

### Caso de uso e endpoint

```csharp
public sealed class GetOrderByIdUseCase
{
    private readonly IOrderRepository _orders;
    public GetOrderByIdUseCase(IOrderRepository orders) => _orders = orders;

    public async Task<Order?> HandleAsync(Guid id, CancellationToken ct)
        => await _orders.GetByIdAsync(id, ct);
}

[ApiController]
[Route("api/orders")]
public sealed class OrdersController : ControllerBase
{
    [HttpGet("{id:guid}")]
    public async Task<IActionResult> GetById(
        Guid id,
        [FromServices] GetOrderByIdUseCase useCase,
        CancellationToken ct)
    {
        var order = await useCase.HandleAsync(id, ct);
        return order is null ? NotFound() : Ok(order);
    }
}
```

## 2. Consulta com hidratação de entidades relacionadas

### Query Builder

```csharp
public static class OrderQueries
{
    public static QueryModel GetOrderWithItems(Guid orderId) => new(
        operationName: "Orders/GetOrderWithItems",
        sql: """
            SELECT o.id, o.customer_id, o.total_amount, o.status, o.created_at,
                   i.id, i.order_id, i.product_id, i.quantity, i.unit_price
            FROM orders o
            LEFT JOIN order_items i ON i.order_id = o.id
            WHERE o.id = @OrderId;
            """,
        parameters: new { OrderId = orderId });
}
```

### Repositório (multi-mapping Dapper)

```csharp
public async Task<OrderDetails?> GetWithItemsAsync(Guid orderId, CancellationToken ct)
{
    var query = OrderQueries.GetOrderWithItems(orderId);
    var command = new CommandDefinition(query.Sql, query.Parameters, _context.Transaction, cancellationToken: ct);

    var lookup = new Dictionary<Guid, OrderDetailsBuilder>();

    await _context.Connection.QueryAsync<OrderRow, OrderItemRow, OrderDetailsBuilder>(
        command,
        (order, item) =>
        {
            if (!lookup.TryGetValue(order.Id, out var builder))
            {
                builder = OrderDetailsBuilder.From(order);
                lookup.Add(order.Id, builder);
            }

            if (item is not null && item.Id != Guid.Empty)
                builder.AddItem(item);

            return builder;
        },
        splitOn: "id");

    return lookup.Values.SingleOrDefault()?.Build();
}
```

A hidratação ocorre no repositório. O caso de uso recebe o modelo de domínio/DTO definido pelo contrato, não `GridReader` nem tipos do Dapper.

## 3. Inserção simples

### Query Builder

```csharp
public static QueryModel CreateOrder(Order order) => new(
    operationName: "Orders/CreateOrder",
    sql: """
        INSERT INTO orders (id, customer_id, total_amount, status, created_at)
        VALUES (@Id, @CustomerId, @TotalAmount, @Status, @CreatedAt);
        """,
    parameters: new
    {
        order.Id,
        order.CustomerId,
        order.TotalAmount,
        order.Status,
        order.CreatedAt
    });
```

### Repositório

```csharp
public async Task CreateAsync(Order order, CancellationToken ct)
{
    var query = OrderQueries.CreateOrder(order);
    var command = new CommandDefinition(query.Sql, query.Parameters, _context.Transaction, cancellationToken: ct);
    await _context.Connection.ExecuteAsync(command);
}
```

## 4. Operação encadeada

### Query Builder

```csharp
public static QueryModel CreateOrderAudit(Guid orderId, string action, DateTimeOffset occurredAt) => new(
    operationName: "Orders/CreateOrderAudit",
    sql: """
        INSERT INTO order_audit (order_id, action, occurred_at)
        VALUES (@OrderId, @Action, @OccurredAt);
        """,
    parameters: new { OrderId = orderId, Action = action, OccurredAt = occurredAt });

public static QueryModel CreateOrderWithAudit(Order order)
{
    return CreateOrder(order)
        .Then(CreateOrderAudit(order.Id, "Created", order.CreatedAt));
}
```

### Repositório

```csharp
public async Task CreateWithAuditAsync(Order order, CancellationToken ct)
{
    var query = OrderQueries.CreateOrderWithAudit(order);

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

A cadeia compartilha a mesma conexão e transação. Se a auditoria falhar, a transação do owner deve ser revertida.

## 5. Persistência envolvendo múltiplos repositórios

```csharp
public sealed class ConfirmOrderUseCase
{
    private readonly IDbContextSession _session;
    private readonly IOrderRepository _orders;
    private readonly IInventoryRepository _inventory;
    private readonly IOrderAuditRepository _audits;

    public ConfirmOrderUseCase(
        IDbContextSession session,
        IOrderRepository orders,
        IInventoryRepository inventory,
        IOrderAuditRepository audits)
    {
        _session = session;
        _orders = orders;
        _inventory = inventory;
        _audits = audits;
    }

    public async Task HandleAsync(ConfirmOrderCommand cmd, CancellationToken ct)
    {
        var startedHere = !_session.HasActiveTransaction;
        var ownership = startedHere
            ? await _session.BeginTransactionAsync(ct)
            : TransactionOwnership.None;

        try
        {
            await _orders.MarkConfirmedAsync(cmd.OrderId, ct);
            await _inventory.ReserveAsync(cmd.OrderId, cmd.Items, ct);
            await _audits.AddAsync(cmd.OrderId, "Confirmed", ct);

            if (startedHere)
                await _session.CommitAsync(ownership, ct);
        }
        catch
        {
            if (startedHere && _session.HasActiveTransaction)
                await _session.RollbackAsync(ownership, ct);
            throw;
        }
    }
}
```

Todos os repositórios recebem o mesmo `IDbContextSession` (Scoped) e usam `_context.Transaction`. Se o caso de uso herdou transação, ele não finaliza.

## 6. Caso de uso com transação própria

```csharp
public sealed class TransferBalanceUseCase
{
    private readonly IDbContextSession _session;
    private readonly IAccountRepository _accounts;

    public TransferBalanceUseCase(IDbContextSession session, IAccountRepository accounts)
    {
        _session = session;
        _accounts = accounts;
    }

    public async Task HandleAsync(Guid fromId, Guid toId, decimal amount, CancellationToken ct)
    {
        var ownership = await _session.BeginTransactionAsync(ct);

        try
        {
            await _accounts.DebitAsync(fromId, amount, ct);
            await _accounts.CreditAsync(toId, amount, ct);
            await _session.CommitAsync(ownership, ct);
        }
        catch
        {
            if (_session.HasActiveTransaction)
                await _session.RollbackAsync(ownership, ct);
            throw;
        }
    }
}
```

Use esse formato quando o caso de uso precisa ser dono explícito da atomicidade. Se houver chance de transação externa já ativa, prefira o padrão "startedHere" do exemplo 5.

## 7. Caso de uso com transação iniciada pelo filtro

### Endpoint

```csharp
[ApiController]
[Route("api/orders")]
public sealed class OrdersController : ControllerBase
{
    [HttpPost]
    public async Task<IActionResult> Create(
        [FromBody] CreateOrderRequest request,
        [FromServices] CreateOrderUseCase useCase,
        CancellationToken ct)
    {
        var command = new CreateOrderCommand(Guid.NewGuid(), request.CustomerId, request.TotalAmount);
        await useCase.HandleAsync(command, ct);
        return CreatedAtAction(nameof(GetById), new { id = command.OrderId }, null);
    }
}
```

### Filtro (registrado globalmente)

```csharp
public sealed class TransactionActionFilter : IAsyncActionFilter
{
    private readonly IDbContextSession _session;
    private readonly ILogger<TransactionActionFilter> _logger;

    public TransactionActionFilter(IDbContextSession session, ILogger<TransactionActionFilter> logger)
    {
        _session = session;
        _logger = logger;
    }

    public async Task OnActionExecutionAsync(ActionExecutingContext context, ActionExecutionDelegate next)
    {
        var method = context.HttpContext.Request.Method;
        var isWrite = HttpMethods.IsPost(method) || HttpMethods.IsPut(method)
            || HttpMethods.IsPatch(method) || HttpMethods.IsDelete(method);
        if (!isWrite) { await next(); return; }

        var ct = context.HttpContext.RequestAborted;
        TransactionOwnership ownership = TransactionOwnership.None;
        var startedByFilter = false;

        if (!_session.HasActiveTransaction)
        {
            ownership = await _session.BeginTransactionAsync(ct);
            startedByFilter = true;
        }

        var executed = await next();
        if (!startedByFilter) return;

        if (executed.Exception is not null && !executed.ExceptionHandled)
        {
            if (_session.HasActiveTransaction)
                await _session.RollbackAsync(ownership, ct);
            return;
        }

        if (_session.HasActiveTransaction)
            await _session.CommitAsync(ownership, ct);
    }
}
```

### Caso de uso

```csharp
public sealed class CreateOrderUseCase
{
    private readonly IDbContextSession _session;
    private readonly IOrderRepository _orders;

    public CreateOrderUseCase(IDbContextSession session, IOrderRepository orders)
    {
        _session = session;
        _orders = orders;
    }

    public async Task HandleAsync(CreateOrderCommand cmd, CancellationToken ct)
    {
        var startedHere = !_session.HasActiveTransaction;
        var ownership = startedHere ? await _session.BeginTransactionAsync(ct) : TransactionOwnership.None;

        try
        {
            var order = new Order(cmd.OrderId, cmd.CustomerId, cmd.TotalAmount, "Created", DateTimeOffset.UtcNow);
            await _orders.CreateAsync(order, ct);

            if (startedHere)
                await _session.CommitAsync(ownership, ct);
        }
        catch
        {
            if (startedHere && _session.HasActiveTransaction)
                await _session.RollbackAsync(ownership, ct);
            throw;
        }
    }
}
```

Neste cenário, o filtro inicia a transação e o caso de uso herda. O caso de uso não finaliza; o filtro finaliza.

## 8. Integração externa antes da persistência

```csharp
public sealed class PayOrderUseCase
{
    private readonly IPaymentGateway _gateway; // porta externa
    private readonly IDbContextSession _session;
    private readonly IOrderRepository _orders;

    public PayOrderUseCase(IPaymentGateway gateway, IDbContextSession session, IOrderRepository orders)
    {
        _gateway = gateway;
        _session = session;
        _orders = orders;
    }

    public async Task HandleAsync(Guid orderId, CancellationToken ct)
    {
        // 1. Chamada externa ANTES de abrir transação de banco.
        var paymentResult = await _gateway.CaptureAsync(orderId, ct);
        if (!paymentResult.Succeeded)
            throw new BusinessException("Payment capture failed.");

        // 2. Transação curta apenas para persistência.
        var startedHere = !_session.HasActiveTransaction;
        var ownership = startedHere ? await _session.BeginTransactionAsync(ct) : TransactionOwnership.None;

        try
        {
            await _orders.MarkPaidAsync(orderId, paymentResult.TransactionId, ct);

            if (startedHere)
                await _session.CommitAsync(ownership, ct);
        }
        catch
        {
            if (startedHere && _session.HasActiveTransaction)
                await _session.RollbackAsync(ownership, ct);
            throw;
        }
    }
}
```

Se a regra de negócio exigir consistência entre banco e mensageria após commit, avaliar Outbox na mesma transação de persistência. Não manter transação aberta enquanto aguarda gateway externo.

## 9. Endpoint excluído justificadamente do filtro

### Justificativa

Endpoint de importação em lote com chamadas externas por item e controle transacional manual por lote. Aplicar transação automática por request inteira seria longo demais e inadequado. O endpoint gerencia transações curtas por unidade de trabalho.

### Atributo/opt-out

```csharp
[AttributeUsage(AttributeTargets.Class | AttributeTargets.Method)]
public sealed class SkipAutomaticTransactionAttribute : Attribute { }
```

No filtro, verificar o atributo:

```csharp
var endpoint = context.ActionDescriptor.EndpointMetadata;
if (endpoint?.Any(m => m is SkipAutomaticTransactionAttribute) == true)
{
    await next();
    return;
}
```

### Endpoint

```csharp
[ApiController]
[Route("api/imports")]
public sealed class ImportsController : ControllerBase
{
    [HttpPost("orders")]
    [SkipAutomaticTransaction] // Justificativa: transações curtas por lote, com integração externa entre lotes.
    public async Task<IActionResult> ImportOrders(
        [FromBody] ImportOrdersRequest request,
        [FromServices] ImportOrdersUseCase useCase,
        CancellationToken ct)
    {
        await useCase.HandleAsync(request, ct);
        return Accepted();
    }
}
```

O opt-out é exceção, não padrão. A justificativa deve ficar documentada no código/revisão.

## 10. Operação dependente de valor gerado pelo banco

Exemplo com PostgreSQL `RETURNING`. Em SQL Server, usar `OUTPUT INSERTED.Id`.

### Builder

```csharp
public static QueryModel CreateOrderReturningId(Guid customerId, decimal totalAmount) => new(
    operationName: "Orders/CreateOrderReturningId",
    sql: """
        INSERT INTO orders (customer_id, total_amount, status, created_at)
        VALUES (@CustomerId, @TotalAmount, 'Created', now())
        RETURNING id;
        """,
    parameters: new { CustomerId = customerId, TotalAmount = totalAmount });

public static QueryModel CreateAuditForOrder(Guid orderId) => new(
    operationName: "Orders/CreateAuditForOrder",
    sql: """
        INSERT INTO order_audit (order_id, action, occurred_at)
        VALUES (@OrderId, 'Created', now());
        """,
    parameters: new { OrderId = orderId });
```

### Repositório (execução controlada)

```csharp
public async Task<Guid> CreateOrderAndAuditAsync(Guid customerId, decimal totalAmount, CancellationToken ct)
{
    var create = OrderQueries.CreateOrderReturningId(customerId, totalAmount);
    var createCmd = new CommandDefinition(create.Sql, create.Parameters, _context.Transaction, cancellationToken: ct);
    var orderId = await _context.Connection.ExecuteScalarAsync<Guid>(createCmd);

    var audit = OrderQueries.CreateAuditForOrder(orderId);
    var auditCmd = new CommandDefinition(audit.Sql, audit.Parameters, _context.Transaction, cancellationToken: ct);
    await _context.Connection.ExecuteAsync(auditCmd);

    return orderId;
}
```

Aqui o `QueryModel` não recebe callback nem valor futuro. O repositório controla a dependência mantendo a mesma transação.

## 11. Consulta com múltiplos resultados

### Builder

```csharp
public static QueryModel GetOrderSummary(Guid orderId) => new(
    operationName: "Orders/GetOrderSummary",
    sql: """
        SELECT id, customer_id, total_amount, status, created_at
        FROM orders WHERE id = @OrderId;

        SELECT id, order_id, product_id, quantity, unit_price
        FROM order_items WHERE order_id = @OrderId;
        """,
    parameters: new { OrderId = orderId });
```

### Repositório

```csharp
public async Task<OrderSummary?> GetSummaryAsync(Guid orderId, CancellationToken ct)
{
    var query = OrderQueries.GetOrderSummary(orderId);
    var command = new CommandDefinition(query.Sql, query.Parameters, _context.Transaction, cancellationToken: ct);

    await using var grid = await _context.Connection.QueryMultipleAsync(command);
    var order = await grid.ReadSingleOrDefaultAsync<OrderRow>();
    if (order is null) return null;

    var items = (await grid.ReadAsync<OrderItemRow>()).AsList();
    return new OrderSummary(order.ToDomain(), items.Select(i => i.ToDomain()).ToList());
}
```

`QueryMultiple` consome result sets na ordem definida. Hidratação permanece na infraestrutura.
