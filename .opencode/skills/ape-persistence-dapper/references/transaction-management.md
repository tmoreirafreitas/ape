# Gerenciamento Transacional

## DbContextSession

`DbContextSession` é o componente de infraestrutura que centraliza conexão e transação por escopo de requisição/execução. Ele torna a propriedade transacional explícita.

### Contrato sugerido

```csharp
public interface IDbContextSession : IAsyncDisposable
{
    IDbConnection Connection { get; }
    IDbTransaction? Transaction { get; }
    bool HasActiveTransaction { get; }

    Task<TransactionOwnership> BeginTransactionAsync(
        CancellationToken cancellationToken = default);

    Task CommitAsync(
        TransactionOwnership ownership,
        CancellationToken cancellationToken = default);

    Task RollbackAsync(
        TransactionOwnership ownership,
        CancellationToken cancellationToken = default);
}

public readonly record struct TransactionOwnership(Guid Value)
{
    public static TransactionOwnership New() => new(Guid.NewGuid());
    public static TransactionOwnership None => default;
    public bool IsNone => Value == Guid.Empty;
}
```

O token de propriedade pode ser `Guid`, objeto opaco, ou outro identificador. O importante é ser inequívoco, comparável e impossível de adivinhar/acidentalmente reutilizar.

### Implementação de referência

```csharp
using System.Data;
using System.Data.Common;

public sealed class DbContextSession : IDbContextSession
{
    private readonly DbConnection _connection;
    private DbTransaction? _transaction;
    private TransactionOwnership _owner = TransactionOwnership.None;
    private bool _completed;

    public DbContextSession(DbConnection connection)
    {
        _connection = connection ?? throw new ArgumentNullException(nameof(connection));
    }

    public IDbConnection Connection => _connection;
    public IDbTransaction? Transaction => _transaction;
    public bool HasActiveTransaction => _transaction is not null;

    public async Task<TransactionOwnership> BeginTransactionAsync(
        CancellationToken cancellationToken = default)
    {
        if (_transaction is not null)
            throw new InvalidOperationException("A transaction is already active in this session.");

        if (_connection.State != ConnectionState.Open)
            await _connection.OpenAsync(cancellationToken);

        _transaction = await _connection.BeginTransactionAsync(cancellationToken);
        _owner = TransactionOwnership.New();
        _completed = false;
        return _owner;
    }

    public async Task CommitAsync(
        TransactionOwnership ownership,
        CancellationToken cancellationToken = default)
    {
        EnsureCanFinalize(ownership);

        try
        {
            await _transaction!.CommitAsync(cancellationToken);
            _completed = true;
        }
        finally
        {
            await CleanupTransactionAsync();
        }
    }

    public async Task RollbackAsync(
        TransactionOwnership ownership,
        CancellationToken cancellationToken = default)
    {
        EnsureCanFinalize(ownership);

        try
        {
            await _transaction!.RollbackAsync(cancellationToken);
            _completed = true;
        }
        finally
        {
            await CleanupTransactionAsync();
        }
    }

    public async ValueTask DisposeAsync()
    {
        if (_transaction is not null)
        {
            if (!_completed)
            {
                try
                {
                    await _transaction.RollbackAsync();
                }
                catch
                {
                    // Dispose must not throw; rollback failure is logged by caller/filter when possible.
                }
            }

            await CleanupTransactionAsync();
        }

        await _connection.DisposeAsync();
    }

    private void EnsureCanFinalize(TransactionOwnership ownership)
    {
        if (ownership.IsNone)
            throw new ArgumentException("Ownership token is required.", nameof(ownership));
        if (_transaction is null)
            throw new InvalidOperationException("No active transaction to finalize.");
        if (_completed)
            throw new InvalidOperationException("Transaction has already been finalized.");
        if (_owner != ownership)
            throw new InvalidOperationException("Only the transaction owner can finalize this transaction.");
    }

    private async Task CleanupTransactionAsync()
    {
        if (_transaction is not null)
        {
            await _transaction.DisposeAsync();
            _transaction = null;
        }

        _owner = TransactionOwnership.None;
        _completed = false;
    }
}
```

### Invariantes

| # | Invariante | Por quê | Como validar |
|---|---|---|---|
| 1 | Não permitir duas transações simultâneas no mesmo contexto. | Evita ambiguidade de propriedade e estado. | Teste unitário: segundo `Begin` lança. |
| 2 | Não permitir que outro consumidor assuma transação ativa. | Propriedade explícita evita commit/rollback indevido. | `Begin` não retorna owner existente; owners diferentes não finalizam. |
| 3 | Impedir commit por não proprietário. | Quem não abriu não conhece o boundary transacional. | Teste: owner inválido lança. |
| 4 | Impedir rollback por não proprietário. | Mesma razão do commit. | Teste: owner inválido lança. |
| 5 | Impedir finalização duplicada. | Duplo commit/rollback gera estado inconsistente. | Teste: segundo commit/rollback lança ou é bloqueado. |
| 6 | Validar estado antes de finalizar. | Evita NRE e comportamento indefinido. | Teste: finalizar sem transação ativa lança. |
| 7 | Garantir descarte adequado. | Evita leak de conexão/transação. | Teste de integração: conexão liberada; dispose idempotente. |
| 8 | Limpar estado interno após finalização. | Permite uso correto e evita owner stale. | Após commit/rollback, `HasActiveTransaction` é false e `_owner` limpo. |
| 9 | Consistente diante de exceções. | Falhas não podem corromper estado. | Simular exceção no commit; garantir cleanup no `finally`. |
| 10 | Não é mecanismo de execução concorrente. | Uma conexão/transação não é thread-safe para uso paralelo arbitrário. | Não compartilhar contexto entre requests; não executar operações paralelas no mesmo contexto. |

### Propriedade lógica vs transações aninhadas

- **Propriedade lógica**: quem chamou `BeginTransactionAsync` recebe o token e é o único autorizado a finalizar. Outros participantes usam a transação existente.
- **Transação aninhada**: semântica de savepoint/nested transaction depende do provedor e do driver. Não implementar por padrão. Se necessário, definir contrato explícito (`BeginSavepoint`, `RollbackToSavepoint`), comportamento por provedor e testes específicos.

### Observações de implementação

- `DbConnection` concreta permite `OpenAsync`/`BeginTransactionAsync` assíncronos reais. `IDbConnection` não expõe esses métodos; prefira depender de `DbConnection` na implementação concreta e expor `IDbConnection` se necessário.
- Se o projeto precisar suportar `IsolationLevel`, adicione overload explícito; não esconda default perigoso.
- Em `DisposeAsync`, rollback automático só como rede de segurança; o caminho normal deve finalizar explicitamente.

## Action Filter transacional

### Objetivo

Para endpoints de escrita (POST, PUT, PATCH, DELETE), abrir transação automaticamente quando não houver uma ativa, e finalizar apenas a transação que o filtro iniciou.

### Escolha: `IAsyncActionFilter`

**Por que `IAsyncActionFilter`**: envolve a execução da action. O filtro consegue iniciar antes de `next()`, inspecionar `ActionExecutedContext.Exception`, saber se a exceção foi tratada, e decidir commit/rollback no boundary da action. É simples e cobre o caso comum.

**Limitação**: o commit ocorre após a action, mas antes de etapas posteriores do pipeline (execução de result filters, serialização/formatação de resposta, escrita no body em alguns cenários). Uma falha posterior pode ocorrer com transação já commitada. Se o projeto exigir commit apenas após resultado HTTP produzido com sucesso, avaliar `IAsyncResultFilter`, middleware com buffering/controle cuidadoso, ou padrão UnitOfWork no boundary adequado — cada alternativa tem trade-offs próprios.

**Por que não assumir `IAsyncResultFilter` como padrão aqui**: ele não captura naturalmente o mesmo boundary de exceção da action da forma mais direta para este padrão; a escolha deve ser explícita e documentada. O importante é não tratar o retorno da action como resposta HTTP concluída.

### Implementação de referência

```csharp
using Microsoft.AspNetCore.Mvc.Filters;

public sealed class TransactionActionFilter : IAsyncActionFilter
{
    private readonly IDbContextSession _session;
    private readonly ILogger<TransactionActionFilter> _logger;

    public TransactionActionFilter(IDbContextSession session, ILogger<TransactionActionFilter> logger)
    {
        _session = session;
        _logger = logger;
    }

    public async Task OnActionExecutionAsync(
        ActionExecutingContext context,
        ActionExecutionDelegate next)
    {
        var method = context.HttpContext.Request.Method;
        var isWrite = HttpMethods.IsPost(method)
            || HttpMethods.IsPut(method)
            || HttpMethods.IsPatch(method)
            || HttpMethods.IsDelete(method);

        if (!isWrite)
        {
            await next();
            return;
        }

        var ct = context.HttpContext.RequestAborted;
        TransactionOwnership ownership = TransactionOwnership.None;
        var startedByFilter = false;

        if (!_session.HasActiveTransaction)
        {
            ownership = await _session.BeginTransactionAsync(ct);
            startedByFilter = true;
        }

        var executed = await next();

        if (!startedByFilter)
            return;

        if (executed.Exception is not null && !executed.ExceptionHandled)
        {
            await SafeRollbackAsync(ownership, ct, executed.Exception);
            return;
        }

        if (_session.HasActiveTransaction)
        {
            try
            {
                await _session.CommitAsync(ownership, ct);
            }
            catch (Exception ex)
            {
                _logger.LogError(ex, "Failed to commit transaction started by filter.");
                await SafeRollbackAsync(ownership, CancellationToken.None, ex);
                throw;
            }
        }
    }

    private async Task SafeRollbackAsync(
        TransactionOwnership ownership,
        CancellationToken ct,
        Exception reason)
    {
        if (!_session.HasActiveTransaction)
            return;

        try
        {
            await _session.RollbackAsync(ownership, ct);
        }
        catch (Exception rollbackEx)
        {
            _logger.LogError(rollbackEx, "Failed to rollback transaction after failure: {Reason}", reason.Message);
            throw;
        }
    }
}
```

### Regras do filtro

- Verificar transação ativa antes de iniciar.
- Registrar que a transação foi iniciada pelo filtro.
- Nunca assumir propriedade de transação do caso de uso.
- Confirmar somente transação própria ainda ativa.
- Rollback em exceções não tratadas.
- Respeitar `RequestAborted`/`CancellationToken`.
- Tratar falhas em commit e rollback com log e propagação adequada.
- Não usar para GET/HEAD/OPTIONS por padrão.

### Registro DI

```csharp
builder.Services.AddScoped<DbContextSession>();
builder.Services.AddScoped<IDbContextSession>(sp => sp.GetRequiredService<DbContextSession>());
builder.Services.AddScoped<TransactionActionFilter>();

builder.Services.AddControllers(options =>
{
    options.Filters.Add<TransactionActionFilter>();
});
```

`Scoped` é obrigatório. `Singleton` causaria compartilhamento de conexão/transação entre requests (grave). `Transient` quebraria o compartilhamento dentro da mesma request.

## Casos de uso com transação própria

Use transação própria quando o caso de uso precisa garantir atomicidade entre múltiplas operações/repositórios independentemente do filtro, ou quando executado fora do pipeline HTTP.

```csharp
public sealed class CreateOrderUseCase
{
    private readonly IDbContextSession _session;
    private readonly IOrderRepository _orders;
    private readonly IOrderAuditRepository _audits;

    public CreateOrderUseCase(
        IDbContextSession session,
        IOrderRepository orders,
        IOrderAuditRepository audits)
    {
        _session = session;
        _orders = orders;
        _audits = audits;
    }

    public async Task HandleAsync(CreateOrderCommand cmd, CancellationToken ct)
    {
        var startedHere = !_session.HasActiveTransaction;
        var ownership = startedHere
            ? await _session.BeginTransactionAsync(ct)
            : TransactionOwnership.None;

        try
        {
            await _orders.CreateAsync(cmd.Order, ct);
            await _audits.AddAsync(cmd.Order.Id, "Created", ct);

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

### Regras

- Se iniciou, finaliza. Se herdou, não finaliza.
- Não capturar exceção para engolir; rollback quando dono e rethrow.
- Em cenários onde commit falha, considerar se rollback ainda é possível/relevante; logar com contexto.

## Integrações externas

Transações não devem ficar abertas durante chamadas externas demoradas sem justificativa. Risco: locks longos, timeout, pool esgotado, indisponibilidade em cascata.

### Estratégia preferencial

1. Executar integrações externas que podem ser feitas antes da persistência, quando a regra de negócio permitir.
2. Abrir transação curta apenas para persistência.
3. Após commit, executar efeitos colaterais não transacionais ou publicar eventos via Outbox.

### Outbox

Use Outbox quando precisar de consistência entre persistência no banco e publicação em mensageria. O caso de uso grava o dado de negócio e o registro outbox na mesma transação; um worker publica depois.

Outbox não é obrigatório para todos os cenários. Não adotar por padrão onde uma estratégia mais simples for suficiente.

### Atributo de exclusão do filtro

Pode existir opt-out do filtro automático (ex.: `[SkipTransaction]`) somente com justificativa técnica clara: endpoint de streaming, operação longa com integração externa, ou controle transacional totalmente manual. Documentar o motivo e o risco.

## Checklist transacional

- [ ] `DbContextSession` é `Scoped` e não usado concorrentemente.
- [ ] Toda finalização verifica proprietário.
- [ ] Filtro não finaliza transação herdada.
- [ ] Caso de uso não finaliza transação herdada.
- [ ] Commit/rollback têm tratamento de falha e log.
- [ ] Integrações externas demoradas estão fora da transação.
- [ ] Sem transação aninhada implícita.
