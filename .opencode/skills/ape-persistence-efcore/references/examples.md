# Exemplos Completos

Os exemplos usam APIs reais do EF Core (8/9/10) com Npgsql/PostgreSQL. Adapte namespace, provedor, nomes de tabela/coluna e convenções ao projeto existente — em projeto vigente, a convenção do código (ex.: getters `DbSet` confinados à infraestrutura) vence o estilo dos exemplos, sem nunca vazar EF para fora da infraestrutura.

## Scaffolding comum

```csharp
// Domain (sem nenhum atributo/tipo de EF)
public sealed class Order
{
    private readonly List<OrderItem> _items = [];

    private Order() { } // EF

    public Order(Guid id, Guid customerId)
    {
        Id = id;
        CustomerId = customerId;
        Status = OrderStatus.Pending;
    }

    public Guid Id { get; private set; }
    public Guid CustomerId { get; private set; }
    public OrderStatus Status { get; private set; }
    public decimal TotalAmount { get; private set; }
    public DateTimeOffset CreatedAt { get; private set; }

    public IReadOnlyCollection<OrderItem> Items => _items;

    public void AddItem(Guid productId, int quantity, decimal unitPrice)
    {
        if (quantity <= 0) throw new ArgumentOutOfRangeException(nameof(quantity));
        _items.Add(new OrderItem(Guid.NewGuid(), Id, productId, quantity, unitPrice));
        TotalAmount += quantity * unitPrice;
    }

    public void Confirm() => Status = OrderStatus.Confirmed;
}

public sealed class OrderItem(Guid id, Guid orderId, Guid productId, int quantity, decimal unitPrice)
{
    public Guid Id { get; internal set; } = id;
    public Guid OrderId { get; internal set; } = orderId;
    public Guid ProductId { get; } = productId;
    public int Quantity { get; } = quantity;
    public decimal UnitPrice { get; } = unitPrice;
}

public enum OrderStatus { Pending, Confirmed, Cancelled }
```

```csharp
// Application: contratos internos (sem EF)
public sealed record OrderSummary(Guid Id, string Status, decimal TotalAmount);

public interface IOrderRepository
{
    Task<Order?> GetByIdAsync(Guid orderId, CancellationToken ct);
    Task<PagedList<OrderSummary>> ListByCustomerAsync(
        Guid customerId, int pageNumber, int pageSize, CancellationToken ct);
    Task<bool> ExistsAsync(Guid orderId, CancellationToken ct);
    Task AddAsync(Order order, CancellationToken ct);
}

public interface IUnitOfWork
{
    Task CommitAsync(CancellationToken ct);
}
```

## 1. DbContext, factory design-time e DI

```csharp
// Infrastructure/Persistence/AppDbContext.cs
public sealed class AppDbContext(DbContextOptions<AppDbContext> options) : DbContext(options)
{
    // Sem propriedades DbSet: repositórios acessam via Set<T>().
    protected override void OnModelCreating(ModelBuilder modelBuilder) =>
        modelBuilder.ApplyConfigurationsFromAssembly(typeof(AppDbContext).Assembly);
}

// Infrastructure/Persistence/AppDbContextFactory.cs (somente tempo de design)
public sealed class AppDbContextFactory : IDesignTimeDbContextFactory<AppDbContext>
{
    public AppDbContext CreateDbContext(string[] args)
    {
        var connectionString =
            Environment.GetEnvironmentVariable("APP_CONNECTIONSTRING")
            ?? "Host=localhost;Port=5432;Database=app_dev;Username=app;Password=app";

        var options = new DbContextOptionsBuilder<AppDbContext>()
            .UseNpgsql(connectionString)
            .Options;

        return new AppDbContext(options);
    }
}
```

```csharp
// Infrastructure/DependencyInjection.cs (composition root)
services.AddDbContext<AppDbContext>(options =>
    options.UseNpgsql(configuration.GetConnectionString("App")));

services.AddScoped<IOrderRepository, EfOrderRepository>();
services.AddScoped<IUnitOfWork, EfUnitOfWork>();
```

`AddDbContext` registra Scoped. Nunca Singleton, nunca instância compartilhada entre requisições ou threads.

## 2. Mapeamento (`IEntityTypeConfiguration<T>`)

```csharp
// Infrastructure/Persistence/Configurations/OrderConfiguration.cs
internal sealed class OrderConfiguration : IEntityTypeConfiguration<Order>
{
    public void Configure(EntityTypeBuilder<Order> builder)
    {
        builder.ToTable("orders", t => t.HasCheckConstraint("ck_orders_total_non_negative", "total_amount >= 0"));

        builder.HasKey(o => o.Id);
        builder.Property(o => o.Id).HasColumnName("id").ValueGeneratedNever();
        builder.Property(o => o.CustomerId).HasColumnName("customer_id");
        builder.Property(o => o.Status).HasColumnName("status").HasConversion<string>();
        builder.Property(o => o.TotalAmount).HasColumnName("total_amount").HasPrecision(18, 2);
        builder.Property(o => o.CreatedAt).HasColumnName("created_at").HasDefaultValueSql("now()");

        builder.HasMany(o => o.Items)
            .WithOne()
            .HasForeignKey(i => i.OrderId)
            .HasConstraintName("fk_order_items_orders")
            .OnDelete(DeleteBehavior.Cascade); // item é parte interna: morre com a raiz

        // Token de concorrência otimista (Postgres/xmin via Npgsql).
        builder.Property<uint>("xmin").IsRowVersion();
    }
}

internal sealed class OrderItemConfiguration : IEntityTypeConfiguration<OrderItem>
{
    public void Configure(EntityTypeBuilder<OrderItem> builder)
    {
        builder.ToTable("order_items");
        builder.HasKey(i => i.Id);
        builder.Property(i => i.Id).HasColumnName("id").ValueGeneratedNever();
        builder.Property(i => i.OrderId).HasColumnName("order_id");
        builder.Property(i => i.ProductId).HasColumnName("product_id");
        builder.Property(i => i.Quantity).HasColumnName("quantity");
        builder.Property(i => i.UnitPrice).HasColumnName("unit_price").HasPrecision(18, 2);
        builder.HasIndex(i => i.OrderId).HasDatabaseName("ix_order_items_order_id");
    }
}
```

Após configurar, gere e **revise integralmente** a migration (ver [mapping-and-migrations.md](mapping-and-migrations.md)):

```bash
dotnet ef migrations add CreateOrders --project src/Infrastructure
dotnet ef database update --project src/Infrastructure
```

## 3. Repositório: leitura com tracking para escrita

```csharp
// Infrastructure/Persistence/EfOrderRepository.cs
internal sealed class EfOrderRepository(AppDbContext context) : IOrderRepository
{
    public Task<Order?> GetByIdAsync(Guid orderId, CancellationToken ct) =>
        context.Set<Order>().FirstOrDefaultAsync(o => o.Id == orderId, ct);

    public Task<bool> ExistsAsync(Guid orderId, CancellationToken ct) =>
        context.Set<Order>().AnyAsync(o => o.Id == orderId, ct);

    public async Task AddAsync(Order order, CancellationToken ct) =>
        await context.Set<Order>().AddAsync(order, ct);
}
```

Tracking é o padrão aqui porque quem lê esse agregado vai mutá-lo pela raiz (`AddItem`, `Confirm`) e o Unit of Work grava a mudança detectada.

## 4. Listagem paginada com projeção (sem tracking)

```csharp
public async Task<PagedList<OrderSummary>> ListByCustomerAsync(
    Guid customerId, int pageNumber, int pageSize, CancellationToken ct)
{
    var query = context.Set<Order>()
        .AsNoTracking()
        .Where(o => o.CustomerId == customerId);

    var count = await query.CountAsync(ct);

    var items = await query
        .OrderByDescending(o => o.CreatedAt)
        .ThenBy(o => o.Id) // desempate: paginação determinística
        .Skip((pageNumber - 1) * pageSize)
        .Take(pageSize)
        .Select(o => new OrderSummary(o.Id, o.Status.ToString(), o.TotalAmount))
        .ToListAsync(ct);

    return new PagedList<OrderSummary>(items, count, pageNumber, pageSize);
}
```

Filtro, ordenação, contagem e projeção acontecem no banco; `items` contém só a página. Cardinalidade nula (cliente sem pedidos) devolve página vazia com `TotalCount = 0` — não exceção.

## 5. Unit of Work com tradução de falhas previsíveis

```csharp
// Infrastructure/Persistence/EfUnitOfWork.cs
internal sealed class EfUnitOfWork(AppDbContext context) : IUnitOfWork
{
    public async Task CommitAsync(CancellationToken ct)
    {
        try
        {
            await context.SaveChangesAsync(ct);
        }
        catch (DbUpdateConcurrencyException)
        {
            // Alguém gravou o mesmo agregado antes: conflito tem nome de negócio,
            // nunca sobrescrita silenciosa nem detalhe do provedor na API.
            throw new OrderConcurrencyConflictException();
        }
        catch (DbUpdateException ex) when (IsUniqueViolation(ex))
        {
            throw new DuplicateOrderException(ex);
        }
    }

    private static bool IsUniqueViolation(DbUpdateException ex) =>
        ex.InnerException is PostgresException { SqlState: "23505" };
}
```

> O `when` com SQLSTATE é a forma enxuta; projetos podem preferir traduzir em tipos de erro do Result da aplicação e mapear o nome da constraint violada para o erro de negócio exato — o contrato é o mesmo: violação previsível vira erro tipado, o resto sobe como falha técnica.

Uso pelo caso de uso:

```csharp
public async Task HandleAsync(ConfirmOrderCommand cmd, CancellationToken ct)
{
    var order = await _orders.GetByIdAsync(cmd.OrderId, ct)
        ?? throw new OrderNotFoundException(cmd.OrderId);

    order.Confirm();               // invariante da raiz, não setter espalhado
    await _unitOfWork.CommitAsync(ct); // um SaveChanges por caso de uso
}
```

## 6. Criação com auditoria na mesma transação (outbox)

Repositórios só preparam o tracker; um commit grava fato + registro de auditoria/outbox juntos:

```csharp
public async Task HandleAsync(CreateOrderCommand cmd, CancellationToken ct)
{
    var order = new Order(cmd.OrderId, cmd.CustomerId);
    order.AddItem(cmd.ProductId, cmd.Quantity, cmd.UnitPrice);

    await _orders.AddAsync(order, ct);
    await _audit.AddAsync(cmd.OrderId, "Created", DateTimeOffset.UtcNow, ct);
    // ou: context.Set<OutboxMessage>().Add(...) — fato e outbox no mesmo SaveChanges

    await _unitOfWork.CommitAsync(ct); // tudo ou nada; publicação externa é pós-commit
}
```

Se a auditoria dependesse de id gerado pelo banco, aqui ela simplesmente não depende: a identidade é fornecida pela aplicação (`ValueGeneratedNever`) antes do flush. Para identidade gerada pelo provedor, leia o valor após `SaveChanges` (ou nos próximos passos do mesmo caso de uso, pós-commit do primeiro bloco) — nunca tente adivinhar o valor dentro do tracker.

Transação explícita só quando o fluxo cruza fronteiras que um `SaveChanges` não cobre:

```csharp
await using var tx = await context.Database.BeginTransactionAsync(ct);
try
{
    await context.Set<Order>().ExecuteUpdateAsync( // executa já, sem tracker
        s => s.SetProperty(o => o.Status, OrderStatus.Cancelled), ct);
    await unitOfWork.CommitAsync(ct);
    await tx.CommitAsync(ct);
}
catch
{
    await tx.RollbackAsync(ct);
    throw;
}
```

Quem iniciou (`BeginTransactionAsync` deste escopo) finaliza. Participantes que apenas executam sobre a transação corrente jamais commitam/rollbackam transação alheia.

## 7. Teste de integração: paginação e unicidade com banco real

```csharp
public sealed class OrdersPersistenceTests(PostgresFixture fixture) : IClassFixture<PostgresFixture>
{
    [Fact]
    public async Task ListByCustomer_SecondPage_DoesNotRepeatOrSkip()
    {
        var options = new DbContextOptionsBuilder<AppDbContext>()
            .UseNpgsql(fixture.ConnectionString)
            .Options;

        await using var seed = new AppDbContext(options);
        var customerId = Guid.NewGuid();
        for (var i = 0; i < 15; i++)
            seed.Set<Order>().Add(new Order(Guid.NewGuid(), customerId));
        await seed.SaveChangesAsync();

        await using var read = new AppDbContext(options);
        var repo = new EfOrderRepository(read);

        var page1 = await repo.ListByCustomerAsync(customerId, pageNumber: 1, pageSize: 10, default);
        var page2 = await repo.ListByCustomerAsync(customerId, pageNumber: 2, pageSize: 10, default);

        page1.Should().HaveCount(10);
        page2.Should().HaveCount(5);
        page2.TotalCount.Should().Be(15);
        page1.Select(o => o.Id).Intersect(page2.Select(o => o.Id)).Should().BeEmpty();
    }
}
```

A fixture sobe o Postgres (mesma versão do ambiente) e aplica `Database.MigrateAsync()` — nunca `EnsureCreated()`. Detalhes e cenários completos em [testing-strategy.md](testing-strategy.md).

## 8. Caso de uso não conhece EF — verificação rápida por revisão

```text
grep "EntityFrameworkCore|DbContext|IQueryable|SaveChanges" src/Application src/Domain
→ nenhum resultado. SaveChanges vive só no EfUnitOfWork (infraestrutura);
  casos de uso falam com IOrderRepository e IUnitOfWork.
```
