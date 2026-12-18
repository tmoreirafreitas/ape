# Transações, Unit of Work e Concorrência

> Desempenho: orçamento de round-trips, batching e evidências em [performance.md](performance.md). Transação não é mecanismo de redução de round-trips; consistência, atomicidade e concorrência prevalecem sobre desempenho.

## O modelo do EF: `SaveChanges` é a fronteira atômica

Um `SaveChangesAsync` consolida **todas** as mudanças rastreadas do `DbContext` numa única transação do provedor (uma transação por contexto por chamada): ou grava tudo, ou não grava nada. É essa a unidade de trabalho do EF — e é por isso que o desenho desta skill tem um único ponto de commit por caso de uso.

- Repositórios preparam o tracker (consultas com tracking, `Add`, `AddRange`, `Remove`, `RemoveRange`, alterações) e **não** chamam `SaveChangesAsync`.
- O `EfUnitOfWork.CommitAsync` chama `SaveChangesAsync` uma vez, no fim do caso de uso (ver [architecture.md](architecture.md)). Várias escritas do caso de uso são agrupadas nesse **único commit** — nunca `SaveChangesAsync` por item em laço.
- Leitura nunca commita: caso de uso somente-leitura não chama Unit of Work.

Exceção consciente: `ExecuteUpdateAsync`/`ExecuteDeleteAsync` e SQL via `FromSql` executam **na hora**, fora desse ponto único. Se entrarem num fluxo que precisa de atomicidade com o restante, o fluxo precisa da transação explícita abaixo — ou o desenho documenta por que a execução imediata basta. Silenciosamente misturar os dois modelos é o erro que esta seção existe para evitar.

## Transação explícita: quando abrir, quem finaliza

Abra transação explícita (`await using var tx = await context.Database.BeginTransactionAsync(ct)`) apenas quando:

- o caso de uso precisa de **mais de um `SaveChanges`** atômico entre si (raro — reveja se a fronteira está errada antes);
- operações não rastreadas (`ExecuteUpdate`, `FromSql`, escrita por outro componente) precisam participar da mesma atomicidade;
- integração com outro mecanismo sobre a **mesma conexão/transação** exige (ver coexistência com Dapper em [architecture.md](architecture.md)).

Regras:

- **Quem iniciou, finaliza.** O participante que encontra transação corrente (`context.Database.CurrentTransaction is not null`) apenas executa — jamais commita ou faz rollback da transação alheia. Commit em `try`, rollback em `catch` com rethrow, `DisposeAsync` garante o rollback de segurança se o caminho normal falhar.
- **Sem transação aninhada.** Não há suporte a nested transactions/savepoints por padrão: segunda abertura na mesma instância de contexto é erro de desenho. Savepoint só com semântica formal por provedor e testes específicos — nunca por analogia com "transação lógica" de outra stack.
- Transação explícita **não** multiplica o escopo: continua valendo um agregado por transação (abaixo) e a proibição de transação aberta durante integração externa.
- Filtro/middleware transacional automático (padrão comum no Dapper desta suíte) **não** se transpõe para o EF sem redesenho: no EF, o commit é o `SaveChanges` do Unit of Work no fim do caso de uso; abrir transação no pipeline HTTP sem `SaveChanges` correspondente dentro dela é cerimônia vazia. Se o projeto adotar fronteira transacional no pipeline, ela é decisão registrada com a semântica de quem commita o quê — espelhando a propriedade explícita, não copiando o mecanismo.

## Escopo transacional

- Respeite os limites dos agregados e do caso de uso conforme a arquitetura definida. Vale a regra tática da suíte: **um agregado por transação** quando estabelecida pelo projeto (ver `../../ape-arquitetura/references/implementing-ddd.md` — transação modificando dois agregados é apontamento de revisão).
- Não crie transações desnecessárias (transação explícita para um único `SaveChanges` é ruído) nem fragmente operações que exigem atomicidade (dois `SaveChanges` para um fato de negócio + seu outbox é inconsistência desenhada).
- **Nunca transação aberta durante integração externa demorada** (HTTP a terceiro, fila, SMTP): locks longos, timeout e pool esgotado. Ordem segura: integração que pode preceder → valida → transação curta de persistência → efeitos colaterais pós-commit (ou outbox, abaixo). A mesma regra vale para o `SaveChanges`: ele acontece no fim, não no meio da chamada externa.

## Outbox na mesma transação

Quando o caso de uso publica evento/mensagem como consequência do fato persistido: grave o dado de negócio **e** o registro outbox no mesmo `SaveChanges` (mesma transação, mesmo commit); um worker publica depois do commit (ver `../../ape-arquitetura/references/implementing-ddd.md` — evento publicado direto de dentro da transação é apontamento de revisão).

Outbox não é obrigatório para todo fluxo: adote onde a consistência banco↔mensageria for requisito demonstrável, não por reflexo.

## Concorrência otimista

- Quando definida para o agregado, configure o token no mapeamento: coluna `version`/`rowversion` do provedor ou o token do próprio provedor (ex.: `xmin` do Postgres via Npgsql, configurado como propriedade sombra `IsRowVersion()`). Token é parte do mapeamento, decidido com a `ape-database` — nunca campo solto sem configuração.
- Duas escritas concorrentes: a segunda recebe `DbUpdateConcurrencyException` no `SaveChanges`. Trate explicitamente: conflito vira erro tipado/estado de negócio conforme o projeto (ex.: HTTP 409) — **nunca** sobrescrever a alteração de terceiro, nunca retry cego recarregando e regravando por cima.
- Para tratar, o `EfUnitOfWork` pode traduzir a exceção de concorrência para o erro tipado do caso de uso, como traduz violações de constraint previsíveis — sem vazar o detalhe do provedor para a API (ver [architecture.md](architecture.md)). Recarregar a entidade (`Entry(...).ReloadAsync()`) é API de infraestrutura, dentro da fronteira.
- Sem token definido para o agregado, a última escrita vence silenciosamente: se duas escritas concorrentes importam para aquele invariante, ausência de token é defeito de desenho a apontar, não detalhe de implementação.

## Falhas de constraint previsíveis

O banco é a última garantia de unicidade/integridade — corridas que a verificação antecipada não cobre (dois cadastros com o mesmo e-mail único ao mesmo tempo) fecham na constraint, não na aplicação:

- Violações **previsíveis e de negócio** (única `ux_...`, FK ausente em recurso referenciado) são traduzidas pelo `EfUnitOfWork` para o erro tipado correspondente; o `SaveChanges` aborta a transação inteira (rollback implícito do provedor) — nenhuma escrita parcial do caso de uso sobrevive.
- Qualquer outra `DbUpdateException` é falha técnica: embrulhe na exceção técnica do projeto e suba para o tratamento único da API. Não invente erro de negócio para exceção que você não reconhece.
- Nome de constraint e SQLSTATE são detalhe de infraestrutura: não aparecem em contrato, DTO nem mensagem para o cliente.

## Execution strategy e retry

- Com a execution strategy de retry habilitada (ex.: `EnableRetryOnFailure` do provedor, padrão em alguns providers), o EF pode **repetir a unidade inteira**: operações dentro dela devem ser retomáveis — daí a forma `executionStrategy.ExecuteAsync(async () => { ... })` com transação explícita interna quando o projeto adota retry.
- **Retry só onde a repetição é idempotente.** Chamada externa, envio de e-mail ou incremento não idempotente dentro da unidade retomável é duplicação desenhada. Sem avaliação de idempotência, retry está proibido — esta skill não introduz resiliência por reflexo.
- Não presumir a strategy do provedor: confira a configuração do projeto e registre a decisão (com ou sem retry, e por quê).

## Nível de isolamento

- O default do provedor (em geral `READ COMMITTED`) atende o caso comum. Nível explícito (`BeginTransactionAsync(IsolationLevel...)`) só com justificativa técnica concreta e teste de integração cobrindo o cenário — isolamento mais forte troca contenção por bloqueio/serialização e filas de deadlock.
- Deadlock/serialization failure é falha tratável quando o nível escolhido os produz previsivelmente: trate no ponto certo (retry idempotente avaliado ou erro tipado), nunca engolindo exceção.

## Sessão: uma instância, uma operação por vez

- `DbContext` é Scoped por requisição/operação e **não thread-safe**: nada de `Task.WhenAll` consultando no mesmo contexto, nada de sessão compartilhada entre requests ou entre threads.
- Paralelismo legítimo (consultas independentes, processamento em lote): instâncias separadas por unidade de trabalho — `IDbContextFactory<TContext>` quando o desenho exige criação fora do escopo HTTP (workers, background). Cada instância tem seu tracker e sua transação; consolidação entre elas é desenho explícito, não acidente.
- Descarte: o container descarta o `DbContext` Scoped ao fim do escopo; código de infraestrutura não segura referência além da operação.

## Checklist transacional

- [ ] Um `SaveChangesAsync` por caso de uso via Unit of Work; repositórios não commitam; escritas em lote no tracker, nenhum `SaveChanges` por item.
- [ ] Transação explícita só nos casos justificados; quem inicia finaliza; sem aninhamento; participante não finaliza transação alheia.
- [ ] Um agregado por transação onde a regra vale; fato + outbox no mesmo commit quando há publicação.
- [ ] Nenhuma integração externa demorada com transação/`SaveChanges` pendente.
- [ ] Concorrência otimista configurada onde definida; conflito tratado explicitamente, sem sobrescrita nem retry cego.
- [ ] Violações previsíveis traduzidas para erro tipado; demais falhas técnicas sobem como técnicas.
- [ ] Retry/execution strategy só com unidade retomável e idempotência avaliada; isolamento explícito só justificado e testado.
- [ ] Nenhum uso concorrente da mesma instância; paralelismo com contextos/factory deliberados.
