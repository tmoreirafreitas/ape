# Estratégia de Testes

A estratégia combina testes unitários (rápidos, isolados) e testes de integração (comportamento real do Dapper, provedor e transações). Mocks não são suficientes para validar semântica transacional.

## Princípios

- **Unidade valida lógica e contratos**: QueryModel, builders, invariantes do DbContextSession, comportamento do filtro/caso de uso com dublês adequados.
- **Integração valida realidade**: SQL real, mapeamento Dapper, transações, constraints, isolamento, commit/rollback efetivos.
- **Teste acompanha a regra**: cada invariante/restrição importante deve ter teste ou verificação automatizada correspondente.

## 1. QueryModel

### Cobertura obrigatória

| Cenário | Tipo | O que validar |
|---|---|---|
| Construção válida | Unit | `OperationName`, `Sql`, `Parameters`, `Next` inicial. |
| Validação de argumentos | Unit | Nome/SQL vazios lançam exceção. |
| Encadeamento | Unit | `Then` retorna raiz, encadeia no tail, preserva ordem. |
| Autoencadeamento | Unit | Encadear a si mesmo é rejeitado. |
| Cadeia não executa | Unit | Criar/encadear não toca banco; sem dependências de infra. |
| Ordem de execução | Unit/Integration | Executor percorre na ordem. |
| Interrupção por falha | Integration | Falha na primeira/segunda impede próximas. |

### Exemplo de teste unitário

```csharp
[Fact]
public void Then_ShouldPreserveOrder()
{
    var first = new QueryModel("Op1", "SQL1");
    var second = new QueryModel("Op2", "SQL2");
    var third = new QueryModel("Op3", "SQL3");

    first.Then(second).Then(third);

    first.Next.Should().BeSameAs(second);
    second.Next.Should().BeSameAs(third);
    third.Next.Should().BeNull();
}
```

## 2. DbContextSession

### Cobertura obrigatória

| Cenário | Tipo | O que validar |
|---|---|---|
| Begin abre conexão e cria transação | Integration | `HasActiveTransaction` true, owner válido. |
| Commit por proprietário | Integration | Dados persistidos; estado limpo. |
| Rollback por proprietário | Integration | Dados revertidos; estado limpo. |
| Commit por não proprietário | Unit/Integration | Lança; transação permanece ativa. |
| Rollback por não proprietário | Unit/Integration | Lança; transação permanece ativa. |
| Duas transações simultâneas | Unit/Integration | Segundo begin lança. |
| Finalização duplicada | Unit/Integration | Segundo commit/rollback lança. |
| Finalizar sem transação | Unit | Lança erro de estado. |
| Dispose com transação pendente | Integration | Rollback de segurança; recursos liberados. |
| Exceção no commit | Integration | Estado limpo; exceção propagada; persistência não confirmada. |
| Limpeza de estado | Unit/Integration | Após finalizar/dispose, sem owner stale. |

> Semântica transacional deve ser validada com banco real ou equivalente compatível. SQLite em memória pode ter comportamento diferente; prefira o provedor alvo.

## 3. Repositórios

### Cobertura obrigatória

| Cenário | Tipo | O que validar |
|---|---|---|
| Execução Dapper | Integration | SQL executa e afeta/retorna dados esperados. |
| Propagação de CancellationToken | Unit/Integration | `OperationCanceledException` ou cancelamento respeitado. |
| Compartilhamento de transação | Integration | Operações na mesma transação veem estado e fazem rollback juntas. |
| Materialização | Integration | Entidade/DTO hidratado corretamente, incluindo relacionamentos quando aplicável. |
| Múltiplos resultados | Integration | `QueryMultiple` lê result sets na ordem correta. |
| Cadeia dependente | Integration | Passo controlado usa resultado intermediário corretamente. |

### Observação sobre mocks

Mocks de `IDbConnection` podem verificar chamada, mas não provam SQL correto, mapeamento, transação ou comportamento do provedor. Use mocks apenas para testes unitários de orquestração; use banco real para persistência.

## 4. Action Filter

### Cobertura obrigatória

| Cenário | Tipo | O que validar |
|---|---|---|
| POST/PUT/PATCH/DELETE sem transação ativa | Unit/Integration | Filtro inicia, commita se sucesso. |
| GET/HEAD/OPTIONS | Unit | Filtro não inicia transação. |
| Transação já ativa (caso de uso dono) | Unit/Integration | Filtro não inicia, não commita, não faz rollback. |
| Exceção não tratada na action | Unit/Integration | Filtro faz rollback da transação própria. |
| Exceção tratada | Unit | Seguir política definida; geralmente não rollback automático se ação tratou. Documentar. |
| Falha no commit | Unit | Loga, tenta rollback seguro, propaga. |
| Falha no rollback | Unit | Loga e propaga. |
| CancellationToken | Unit | `RequestAborted` propagado para begin/commit/rollback. |

### Teste unitário do filtro

Para unitários, pode-se usar dublê de `IDbContextSession` que registre chamadas e simule estados. O objetivo é verificar propriedade e decisões, não SQL.

## 5. Casos de uso

### Cobertura obrigatória

| Cenário | Tipo | O que validar |
|---|---|---|
| Transação própria | Integration | Inicia, executa, commita; atomicidade entre repositórios. |
| Transação herdada do filtro | Integration | Usa transação ativa; não finaliza. |
| Falha intermediária com tx própria | Integration | Rollback desfaz todas operações. |
| Falha intermediária com tx herdada | Integration | Caso de uso não finaliza; filtro/owner externo decide conforme contrato. |
| Integração externa antes da persistência | Unit/Integration | Chamada externa ocorre fora da transação de banco. |
| Cancelamento | Unit/Integration | `CancellationToken` propagado; estado consistente. |

## 6. Integração com banco real

Preferir Testcontainers ou ambiente equivalente com o provedor alvo. A suíte deve:

- Subir banco na versão usada pelo projeto.
- Aplicar migrations/scripts de schema.
- Isolar dados por teste (transação + rollback, truncate, ou banco efêmero).
- Não apontar para base de desenvolvimento.

Se o projeto já usa base réplica `<projeto>_test` conforme padrão APE, seguir esse padrão. O essencial é: banco real, descartável, isolado.

## 7. Verificações estáticas/arquiteturais

Além de testes, validar por revisão e, quando possível, testes arquiteturais:

- Builders não referenciam Dapper execution/DbContextSession.
- Casos de uso não referenciam Dapper/SQL.
- Repositórios não contêm literais SQL (exceto se projeto justificar, mas regra padrão é não).
- Filtro/contexto registrados como Scoped.

## Checklist de entrega

- [ ] Invariantes do DbContextSession cobertas.
- [ ] Filtro cobre escrita, leitura, tx herdada e falhas.
- [ ] Casos de uso cobrem tx própria e herdada.
- [ ] Repositórios testados com banco real quando validam SQL/mapeamento/transação.
- [ ] CancellationToken coberto.
- [ ] Não há dependência exclusiva de mocks para semântica transacional.
