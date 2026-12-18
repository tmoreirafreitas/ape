# Consultas, Tracking e Paginação

> Desempenho: orçamento de round-trips, eliminação de N+1, batching, evidências e critérios de aceite em [performance.md](performance.md). As regras desta referência continuam normativas e valem junto com aquelas.

## Intenção sobre mecanismo

O contrato do repositório expressa **negócio**, não LINQ:

- Método nomeado pela intenção: `ListOpenAppointmentsAsync(patientId, page, ct)`, `GetByIdAsync(id, ct)`, `ExistsWithEmailAsync(email, ct)`. O chamador não sabe se por trás há `Where`, `Include` ou projeção.
- **Nunca** expor `Expression<Func<T, bool>> predicate`, `IQueryable<T>` ou `DbSet<T>` no contrato. Predicado vazado = quem chama compõe SQL disfarçado de LINQ, ignora paginação/tracking da fronteira e acopla o caso de uso ao EF.
- Parâmetros do contrato são primitivos, VOs, ids e filtros tipados (`record` de filtro quando cresce) — nunca delegates de consulta.
- **Sem `GenericRepository<T>` indiscriminado**: um repositório genérico com `GetAll(predicate)`, `Update(entity)` escondendo o tracker por trás de uma interface única é exatamente o antipadrão que esta skill proíbe. Um repositório por raiz de agregado, com os métodos que o agregado precisa.

## Tracking: decidir por finalidade

| Finalidade da consulta | Tracking | Por quê |
|---|---|---|
| Compor DTO de leitura/resposta da API | `AsNoTracking()` + projeção `Select()` | Não materializa agregado, não polui o tracker, SQL enxuto |
| Consulta informativa (existe? conta? exibe?) sem alteração posterior | `AsNoTracking()` | Idem; sem custo de change detection |
| Recuperar agregado para alterar/invariante e persistir | **tracking** (padrão, sem `AsNoTracking`) | O EF precisa detectar a mudança e gravar no `SaveChanges` |
| Grafo lido e depois comparado/consolidado na mesma sessão | `AsNoTrackingWithIdentityResolution()` | Deduplica instâncias do grafo sem tracking; uso pontual e justificável |

Regras que decorrem da tabela:

- A consulta destinada à composição de DTOs para a API **usa `AsNoTracking()`** — sem exceção por "talvez precise depois": precisou, é outra consulta com tracking e outra intenção no contrato.
- Filtros, ordenação e projeções acontecem **no banco, antes da materialização**. Trazer a tabela e filtrar em memória (`ToList()` no meio da cadeia) é defeito de performance e de intenção.
- Identity map: dentro da mesma sessão, buscar o mesmo agregado duas vezes devolve a **mesma instância** já rastreada (com alterações pendentes dela). Quem ignora isso "atualiza" um objeto e lê o objeto velho da sessão — em caso de uso de escrita, ou reutilize a instância rastreada ou use sessão nova de forma deliberada.
- `Entry(...)`, `State`, `Attach`, `Reload` são API da infraestrutura: vivem nos repositórios/Unit of Work e nunca chegam ao domínio nem à aplicação.

## Projeções

- Projetar com `Select()` para o DTO/record de leitura recuperando **somente os campos necessários**. Projeção para DTO não usa tracking nem materializa a entidade.
- Método não traduzível pelo provedor dentro de projeção final vira avaliação em cliente silenciosa no EF Core: o resultado sai certo e o custo explode. Em consulta crítica, confira o SQL gerado (log de comandos em dev ou `ToQueryString()` em teste de diagnóstico) — tradução conferida é parte da definição de pronta.
- Projeção não é muleta de paginação: página se resolve no banco com `Skip`/`Take` depois de filtrar e ordenar (ver Paginação).

## Include e N+1

- `Include()`/`ThenInclude()` só para navegações que o caso de uso realmente lê ou que a invariante exige. `Include` indiscriminado (grafo inteiro "por garantia") infla SQL, materializa coleções inúteis e é bloqueante em revisão.
- Coleções relacionadas necessárias ao agregado entram pelo repositório da raiz — nunca navegando de um agregado para o objeto de outro agregado (referência entre agregados é por identidade; ver `../../ape-arquitetura/references/implementing-ddd.md`).
- Várias coleções no mesmo nível num único `Include` multiplicam linhas (explosão cartesiana) e duplicam a raiz na materialização: use `AsSplitQuery()` quando houver mais de uma coleção independente, ou consultas separadas por intenção.
- `Include` filtrado (`.Include(x => x.Items.Where(...))`, EF Core 5+) quando só um subconjunto da coleção interessa.
- **N+1**: não habilite lazy-loading proxies por reflexo (`UseLazyLoadingProxies`/pacote de proxies não é mecanismo padrão). Carregamento implícito ao acessar navegação fora do repositório esconde consultas, quebra sob `AsNoTracking`/sessão encerrada e torna o custo invisível na intenção. Carregue explicitamente no repositório, por projeção ou `Include` deliberado.
- **Nunca consulte dentro de laço** (`foreach`/`Select` assíncrono sobre a lista) para buscar item, pai, filho, existência ou contagem: colete os ids e faça uma consulta em lote (`Contains`/join/`GroupBy`), respeitando o limite de lote do projeto, ou projete o relacionamento na consulta original. Mais de um comando por item de lista = N+1 até prova em contrário.
- Detecção prática de N+1: ligar o log de comandos em dev/teste ou interceptar comandos (`DbCommandInterceptor`) e contar comandos por operação; a prova de ausência é o teste de integração em que o total de comandos não cresce com a quantidade de itens retornados (ver [performance.md](performance.md) e [testing-strategy.md](testing-strategy.md)).

## Cardinalidade: escolher o operador certo

| Operador | Uso | Observação |
|---|---|---|
| `FirstOrDefaultAsync` | 0..1, primeiro aceitável quando há vários | Bom para busca por filtro não único |
| `SingleOrDefaultAsync` | 0..1, erro se houver mais de um | Use quando unicidade é esperada — a exceção vira bug visível, não dado errado silencioso |
| `SingleAsync` | exatamente 1 | Falha explícita se ausente ou duplicado |
| `AnyAsync` | só existência | Não materializa nada; para checagens de duplicidade/existência |
| `CountAsync`/`LongCountAsync` | contagem no banco | Base do `TotalCount` da paginação, com os mesmos filtros |

## Paginação — `PagedList<T>`

Toda consulta de listagem é paginada, com **tamanho padrão de 10 registros**. O repositório devolve `PagedList<T> : List<T>` já materializada (só a página), nunca `IQueryable` nem lista aberta ao chamador:

```csharp
public sealed class PagedList<T>(
    IReadOnlyList<T> items,
    int count,
    int pageNumber,
    int pageSize) : List<T>(items ?? throw new ArgumentNullException(nameof(items)))
{
    public int TotalCount { get; } =
        count >= 0 ? count : throw new ArgumentOutOfRangeException(nameof(count));

    public int PageNumber { get; } =
        pageNumber > 0 ? pageNumber : throw new ArgumentOutOfRangeException(nameof(pageNumber));

    public int PageSize { get; } =
        pageSize > 0 ? pageSize : throw new ArgumentOutOfRangeException(nameof(pageSize));

    public int TotalPages => (int)Math.Ceiling(TotalCount / (double)PageSize);
    public bool HasPreviousPage => PageNumber > 1;
    public bool HasNextPage => PageNumber < TotalPages;
}
```

> Adapte o corpo ao padrão de validação do projeto (primary constructor, guard clauses, `ArgumentOutOfRangeException` etc.); o **contrato** — assinatura, validações, metadados — é o normativo.

Regras de aplicação no repositório:

- **Filtrar e ordenar antes** de `Skip()`/`Take()`. Paginar sem `OrderBy` é resultado não determinístico entre páginas.
- **Ordenação determinística**, com critério de desempate (tipicamente o id como última chave): duas páginas nunca podem repetir nem pular registro porque o banco reordenou empates.
- `count` é a contagem **com os mesmos filtros, independentemente da página** — duas consultas no banco (count + página), ambas traduzidas; nada de contar a lista materializada.
- Projetar na consulta da página (`AsNoTracking()` + `Select()` para DTO) quando a listagem serve à API; agregar com tracking só quando a intenção é alterar a página inteira (raro — e nesse caso paginar agregado rastreado é decisão a justificar).
- Listagem ilimitada é proibida; exceção só justificada e aprovada pelo usuário (ex.: exportação interna com teto próprio), registrada no contrato do método.

Exemplo de intenção paginada (detalhes completos em [examples.md](examples.md)):

```csharp
public async Task<PagedList<OrderSummary>> ListAsync(
    Guid customerId, int pageNumber, int pageSize, CancellationToken ct)
{
    var query = _context.Set<Order>()
        .AsNoTracking()
        .Where(o => o.CustomerId == customerId);

    var count = await query.CountAsync(ct);

    var items = await query
        .OrderByDescending(o => o.CreatedAt)
        .ThenBy(o => o.Id) // desempate determinístico
        .Skip((pageNumber - 1) * pageSize)
        .Take(pageSize)
        .Select(o => new OrderSummary(o.Id, o.Status, o.TotalAmount))
        .ToListAsync(ct);

    return new PagedList<OrderSummary>(items, count, pageNumber, pageSize);
}
```

## Operações em massa sem tracking

`ExecuteUpdateAsync`/`ExecuteDeleteAsync` (EF Core 7+) executam no banco sem materializar nem rastrear — adequados a atualização/remoção condicionada em massa onde carregar agregados é desperdício:

- Retornam linhas afetadas: confira o esperado quando a regra depende disso (0 linhas pode ser erro de negócio, não sucesso silencioso).
- **Bypassam invariantes de domínio, eventos e o change tracker**: só valem onde a regra explicitamente dispensa carregar o agregado (ex.: expirar tokens vencidos). Se a operação precisa de comportamento da entidade, carregue a entidade.
- Executam **imediatamente**, fora do ponto único de commit do Unit of Work: dentro de um caso de uso transacional, use a transação explícita ou documente por que a execução imediata é segura (ver [transaction-management.md](transaction-management.md)).

## SQL bruto (`FromSql`)

EF Core parametriza automaticamente as consultas LINQ. SQL manual é a exceção, e a regra é a mesma da persistência segura:

- Preferir `FromSqlInterpolated($"... {valor} ...")` — o EF parametriza os valores interpolados. **`FromSqlRaw` com entrada externa concatenada é bloqueante** (injeção de SQL), mesmo "só em relatório interno".
- Valor de dado é sempre parâmetro. Identificador dinâmico (coluna, ordenação) **não** é parametrizável: só com whitelist estrita de valores permitidos, validada antes de montar o comando (mesma regra do SQL com Dapper).
- Componha SQL manual dentro do repositório de infraestrutura — caso de uso não conhece SQL nem `FromSql`.

## Cancelamento, concorrência e sessão

- Toda operação async propaga o `CancellationToken` do chamador até o EF (`FirstOrDefaultAsync(..., ct)`, `ToListAsync(ct)` etc.). Token engolido = requisição cancelada continuando a escrever no banco.
- **Nunca duas operações concorrentes na mesma instância de `DbContext`** (ex.: `Task.WhenAll` com consultas sobre o mesmo contexto): o EF não suporta e o resultado é exceção ou estado corrompido. Consultas paralelas legítimas exigem contextos separados — ver [transaction-management.md](transaction-management.md).
- Não compartilhar a instância entre requisições (registro Scoped; ver [architecture.md](architecture.md)).

## Checklist de consultas

- [ ] Contrato por intenção; sem `Expression`, `IQueryable`, `DbSet` ou `GenericRepository` vazados.
- [ ] Tracking decidido pela finalidade (`AsNoTracking`+projeção para leitura/DTO; tracking só para alterar o agregado).
- [ ] Filtro, ordenação, projeção e paginação resolvidos no banco; SQL conferido em consulta crítica.
- [ ] `Include` mínimo e deliberado; sem lazy loading implícito; N+1 investigado e provado ausente quando aparece comando por item.
- [ ] Paginação padrão 10, ordenação determinística com desempate, count com os mesmos filtros.
- [ ] Cancelamento: `CancellationToken` propagado; nenhuma operação concorrente sobre a mesma instância.
- [ ] `ExecuteUpdate`/`ExecuteDelete`/`FromSql` só onde justificados, com os riscos registrados.
- [ ] Nenhuma consulta por item em laço; carregamento em lote por ids com limite e contagem de comandos que não cresce com a quantidade de itens retornados.
- [ ] Escritas agrupadas no tracker e consolidadas em um único `SaveChangesAsync` por caso de uso via Unit of Work; operações em massa com linhas afetadas/atomicidade tratadas (ver [performance.md](performance.md)).
