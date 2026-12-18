# Estratégia de Testes

Esta referência detalha **o que provar** sobre a persistência EF nos testes. A estratégia geral (pirâmide, banco real, dados de teste, mocks) é da `ape-testes-backend` — ela governa; aqui ficam os cenários específicos do EF Core. Em caso de conflito desta referência com a `ape-testes-backend` ou com a constituição do projeto, valem a constituição e a skill de testes.

> Desempenho: orçamento de round-trips, eliminação de N+1 e evidências em [performance.md](performance.md). Os cenários de contagem de comandos abaixo tornam essas regras verificáveis em integração.

## Princípios

- **Unidade valida lógica e contratos**: `PagedList<T>`, validações de argumento, tradução de exceções do Unit of Work com dublês de `DbContext` quando viável, invariantes de domínio.
- **Integração valida realidade**: tradução SQL, mapeamento, constraints, tracking, transações, concorrência e migrations — só com o provedor real.
- **Provedor em memória não prova comportamento relacional**: EF InMemory (e SQLite no lugar de Postgres/SQL Server) não têm as mesmas constraints, tipos, isolamento nem tradução. Usá-los como "teste de integração" é bloqueante em revisão quando Docker está disponível. SQLite só é o alvo quando o projeto realmente roda em SQLite.

## 1. `PagedList<T>` e contratos de leitura

| Cenário | Tipo | O que validar |
|---|---|---|
| Construção válida | Unit | `TotalCount`, `PageNumber`, `PageSize`, `TotalPages`, `HasPreviousPage`, `HasNextPage` coerentes |
| Argumentos inválidos | Unit | itens nulos, contagem negativa, página/tamanho ≤ 0 lançam |
| Página além do fim | Unit/Integração | lista vazia com metadados corretos (`TotalPages` da contagem total) |
| Paginação no banco | Integração | página 2 retorna o segundo bloco **sem repetir nem pular** registros — ordenação determinística com desempate; provar com volume > página |
| Projeção de DTO | Integração | campos retornados são só os do DTO; entidade não materializada não é requisito observável — o SQL enxuto é conferido em revisão/dev |

## 2. Mapeamentos

| Cenário | Tipo | O que validar |
|---|---|---|
| Modelo construído | Integração | schema aplicado bate com a configuração: tabela, colunas `snake_case`, tipos/precisão, nulabilidade |
| Defaults do banco | Integração | valor omitido na inserção recebe o default do provedor (ex.: `created_at` `now()`) |
| Conversões | Integração | enum/VO gravam e relêem no formato persistido (texto, não inteiro ordinal, quando decidido) |
| Unicidade | Integração | segundo insert violando `ux_...` falha com a constraint certa |
| FK e `OnDelete` | Integração | pai com filho: delete segue a regra mapeada (`Restrict` bloqueia; cascata dentro do agregado remove as partes) |
| Check constraints | Integração | valor fora da faixa/fato caracterizado falha no banco, não só na aplicação |
| Identidade externa | Integração | `ValueGeneratedNever` (PK = FK): inserir sem gerar id próprio; id duplicado da âncora falha |

## 3. Repositórios e tracking

| Cenário | Tipo | O que validar |
|---|---|---|
| Consulta por intenção | Integração | dados retornados corretos sob filtro real (inclusive resultado vazio → `null`/lista vazia conforme o contrato) |
| Cardinalidade | Integração | `SingleOrDefault` com duplicado lança (unicidade esperada quebrada é bug visível); `Any` não materializa |
| Tracking para escrita | Integração | carregar agregado, invocar método de negócio, commitar via Unit of Work, reler em **nova sessão** e conferir o estado persistido |
| `AsNoTracking`/projeção | Integração | DTO correto; mutação no objeto retornado **não** persiste após commit (não estava rastreado) |
| Sem N+1/inflate | Integração | listagem com relacionamentos retorna conjunto correto sem duplicar raiz (explosão cartesiana) quando há coleções |
| Sem N+1 (comandos) | Integração | contador de comandos (`DbCommandInterceptor`): listas com quantidades diferentes de itens retornados (ex.: página de 5 e de 20) executam a **mesma** quantidade de comandos; nenhum comando cresce por item |
| Orçamento de round-trips | Integração | leitura simples = 1 comando; listagem paginada sem relacionamento = 2 (`count` + página, mesmos filtros); dentro do orçamento definido para o caso de uso |
| Lote de escrita único | Integração | inserir/alterar/remover N itens no mesmo caso de uso chama `SaveChanges` **uma vez** via Unit of Work, sem commit por item; número de comandos SQL pode variar com *batching* do provedor (medir se requisito numérico) |
| SQL enxuto | Integração/Revisão | SQL conferido (`ToQueryString`/log de comandos) projeta só colunas necessárias, filtra/ordena/pagina no banco e não materializa coleção para operar em memória |
| `CancellationToken` | Integração/Unit | cancelamento interrompe a operação (`OperationCanceledException` ou término sem escrita parcial) |
| `ExecuteUpdate`/`ExecuteDelete` | Integração | só onde o desenho usa: linhas afetadas conferidas; 0 linhas quando a regra depende disso vira o erro esperado, não sucesso silencioso |

Mocks de `DbSet`/repositório verificam orquestração de caso de uso, **não** provam tradução SQL, mapeamento nem tracking. Não substitua o banco real por mock quando o comportamento sob teste é do EF ou do provedor.

## 4. Unit of Work, transações e concorrência

| Cenário | Tipo | O que validar |
|---|---|---|
| Commit único | Integração | várias escritas do caso de uso persistem juntas ou nenhuma (falha no meio não deixa escrita parcial) |
| Rollback por exceção | Integração | exceção de negócio no meio: nada do que o caso de uso preparou foi persistido |
| Violação previsível de constraint | Integração | corrida/segundo insert: erro **tipado** chega ao chamador (não `DbUpdateException` crua), estado limpo |
| Falha técnica não reconhecida | Integração/Unit | exceção vira falha técnica do projeto; não é traduzida para erro de negócio inventado |
| Transação explícita (quando existe) | Integração | commit/rollback da transação própria; participante não finaliza transação alheia |
| Concorrência otimista | Integração | duas sessões leem o mesmo agregado; a primeira grava; a segunda recebe `DbUpdateConcurrencyException` (ou o erro tipado dela) e o dado de terceiro não é sobrescrito |
| Integração externa fora da transação | Integração | chamada externa ocorre antes do commit/depois dele (outbox) — provar pela ordem dos efeitos, não por mock de `SaveChanges` |

> Concorrência e tradução de constraint só são prováveis com duas sessões reais contra o provedor real. Teste unitário com dublê pode verificar que o `EfUnitOfWork` traduz a exceção certa; não prova que o provedor a lança.

## 5. Migrations

| Cenário | Tipo | O que validar |
|---|---|---|
| Banco vazio sobe do zero | Integração | todas as migrations aplicadas em sequência (`MigrateAsync`) resultam no schema esperado |
| Migration nova sobre schema anterior | Integração | aplicar até a anterior, semear dado representativo, aplicar a nova: dados existentes tratados conforme a decisão (default/backfill) |
| Rollback | Integração | `database update <anterior>` reverte e o schema volta ao estado anterior quando o Down existe |
| Modelo × snapshot | Integração | nenhuma mudança pendente não gerada (ex.: `Database.HasPendingModelChanges()` quando disponível na versão do EF do projeto) — modelo e snapshot em sincronia |
| Revisão do gerado | Revisão | Up/Down lidos integralmente na implementação (ver [mapping-and-migrations.md](mapping-and-migrations.md)) — teste não substitui leitura do diff destrutivo |

## 6. Setup de integração com banco real

Duas formas aceitas (detalhe e preferência na `ape-testes-backend` — base réplica `<projeto>_test` no Docker ou Testcontainers efêmero com **a mesma versão** do provedor do ambiente). Em ambas:

- Aplicar schema com **`Database.MigrateAsync()`** (ou o equivalente do pipeline) no início da suíte — nunca `EnsureCreated()`, que gera o schema direto do modelo e pula exatamente as migrations que a suíte deveria validar. Migrar no setup valida a migration a cada execução, de graça.
- Isolar dados por teste (transação com rollback por teste, truncate/Respawn no setup, ou container efêmero por suíte com limpeza entre testes) e **jamais** apontar para a base de desenvolvimento — truncate de teste apaga dev.
- Connection string de teste própria (`appsettings.Testing`/variável `..._TEST`), credenciais descartáveis de teste, nunca secret real.
- Testes independentes de ordem e de estado compartilhado: identificadores únicos por teste quando a suíte roda em paralelo.

Exemplo mínimo de fixture Testcontainers (a forma completa está em [examples.md](examples.md)):

```csharp
public sealed class PostgresFixture : IAsyncLifetime
{
    private readonly PostgreSqlContainer _postgres =
        new PostgreSqlBuilder("postgres:17-alpine").Build();

    public string ConnectionString => _postgres.GetConnectionString();

    public async Task InitializeAsync()
    {
        await _postgres.StartAsync();
        var factory = new VivoraDbContextFactoryLike(ConnectionString);
        await using var context = factory.CreateDbContext();
        await context.Database.MigrateAsync();
    }

    public async Task DisposeAsync() => await _postgres.DisposeAsync();
}
```

## 7. Verificações arquiteturais

Além de testes de comportamento, a fronteira se prova por construção e por teste de arquitetura:

- Domínio/aplicação sem referência a `Microsoft.EntityFrameworkCore` (teste de arquitetura ou verificação de dependências do projeto).
- `DbContext`, `DbSet`, `IQueryable`, `EntityEntry` só aparecem em arquivos da infraestrutura — busca textual no diff não encontra uso fora dela.
- Repositórios não chamam `SaveChangesAsync` (está no Unit of Work); expedientes de execução imediata (`ExecuteUpdate`) só nos pontos justificados.
- Contexto registrado Scoped (`AddDbContext`), nunca Singleton nem instância compartilhada.
- Lazy loading proxies sem uso (`UseLazyLoadingProxies` ausente); nenhum pacote novo de bulk/proxy/performance adicionado sem justificativa e aprovação explícita.
- `EnableSensitiveDataLogging()` nunca habilitado em produção; contador/log de comandos só em dev/teste conforme a constituição e a `ape-seguranca`.

## 8. Desempenho, round-trips e N+1 — como provar

- **Prova determinística, não por tempo**: a evidência de ausência de N+1 e de orçamento de round-trips é a **contagem de comandos** interceptados na operação, comparada entre tamanhos diferentes de resultado (ex.: página de 5 e página de 20 itens) — o total deve permanecer o mesmo. Asserção de tempo não entra como teste unitário/portão (é instável); benchmark de tempo, quando necessário, roda em ambiente controlado e é anexado como evidência.
- **Orçamento por operação**: documente no teste/caso de uso o número esperado (ex.: listagem paginada sem relacionamento = 2 comandos: `count` + página; leitura simples = 1; escrita = 1 chamada a `SaveChangesAsync`). Relacionamentos explícitos podem somar comandos justificados (ex.: `AsSplitQuery` para coleções independentes) — o esperado é o mesmo independentemente do número de itens retornados.
- **Lote de escrita**: teste de integração prova que N inserções/atualizações/remoções do caso de uso passam por **um** `SaveChangesAsync` (e não um por item). O número exato de comandos SQL de um lote varia com o *batching* do provedor e sua configuração; meça quando o requisito for numérico, sem presumir.
- **SQL conferido**: em consulta crítica, conferir `ToQueryString()`/log de comandos (apenas em dev/teste) para confirmar que filtro, ordenação, projeção, contagem e paginação estão no banco e que não há avaliação em cliente inesperada.

Exemplo mínimo de contador de comandos para teste de integração (EF Core 8/9/10, Npgsql):

```csharp
using System.Data.Common;
using Microsoft.EntityFrameworkCore.Diagnostics;

public sealed class CommandCounterInterceptor : DbCommandInterceptor
{
    private int _count;

    public int Count => Volatile.Read(ref _count);

    public void Reset() => Interlocked.Exchange(ref _count, 0);

    public override ValueTask<InterceptionResult<DbDataReader>> ReaderExecutingAsync(
        DbCommand command,
        CommandEventData eventData,
        InterceptionResult<DbDataReader> result,
        CancellationToken cancellationToken = default)
    {
        Interlocked.Increment(ref _count);
        return base.ReaderExecutingAsync(command, eventData, result, cancellationToken);
    }

    public override ValueTask<InterceptionResult<int>> NonQueryExecutingAsync(
        DbCommand command,
        CommandEventData eventData,
        InterceptionResult<int> result,
        CancellationToken cancellationToken = default)
    {
        Interlocked.Increment(ref _count);
        return base.NonQueryExecutingAsync(command, eventData, result, cancellationToken);
    }

    public override ValueTask<InterceptionResult<object>> ScalarExecutingAsync(
        DbCommand command,
        CommandEventData eventData,
        InterceptionResult<object> result,
        CancellationToken cancellationToken = default)
    {
        Interlocked.Increment(ref _count);
        return base.ScalarExecutingAsync(command, eventData, result, cancellationToken);
    }
}
```

Uso no teste (com fixtures e banco real — nunca só InMemory):

```csharp
var counter = new CommandCounterInterceptor();
var options = new DbContextOptionsBuilder<AppDbContext>()
    .UseNpgsql(fixture.ConnectionString)
    .AddInterceptors(counter)
    .Options;

await using var context = new AppDbContext(options);
var repository = new EfOrderRepository(context);

// Mesmo cenário com 5 e com 20 itens na página: N+1 faria o total crescer com os itens.
counter.Reset();
await repository.ListByCustomerAsync(customerId, pageNumber: 1, pageSize: 5, CancellationToken.None);
var smallPageCommands = counter.Count;

counter.Reset();
await repository.ListByCustomerAsync(customerId, pageNumber: 1, pageSize: 20, CancellationToken.None);
var largePageCommands = counter.Count;

largePageCommands.Should().Be(smallPageCommands); // ex.: 2 comandos (count + página) nas duas
```

> O contador deve ser registrado apenas no `DbContextOptions` de teste/dev, nunca como log verboso/sensível em produção. O fixture de banco real e o teste de paginação estão em [examples.md](examples.md); os cenários completos de integração estão na seção 6 desta referência e em [testing-strategy.md](testing-strategy.md).

## Checklist de entrega

- [ ] `PagedList<T>` coberta em unidade (validações/metadados) e em integração (página real sem repetir/pular).
- [ ] Mapeamentos e constraints provados contra o provedor real (unicidade, FK/`OnDelete`, checks, defaults, conversões).
- [ ] Tracking/AsNoTracking provados por releitura em nova sessão; escrita grava via método de negócio da raiz.
- [ ] Unit of Work: commit único, rollback, tradução de violação previsível e de conflito de concorrência cobertos com banco real.
- [ ] Migrations: do zero, sobre schema anterior com dados, e rollback testado onde suportado.
- [ ] Setup usa `MigrateAsync` (nunca `EnsureCreated`), banco real isolado e descartável; nada de EF InMemory como "integração".
- [ ] N+1 provado ausente por contagem de comandos (mesma contagem para páginas de tamanhos diferentes) e orçamento de round-trips respeitado.
- [ ] Lote de escrita coberto: um `SaveChangesAsync` por caso de uso, sem commit por item.
- [ ] SQL de consulta crítica conferido; nenhum log de comando sensível habilitado em produção.
