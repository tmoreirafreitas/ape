# Antipadrões de qualidade de testes

Critério único de qualidade para `ape-testes-backend`, `ape-testes-frontend` e `ape-code-review`. Cada seção traz o que evitar, a **fonte de verdade** que torna o teste confiável e o **indicador** que denuncia o problema. Ferramentas, thresholds e convenções vêm da constituição do projeto; aqui só mora o critério.

## 1. Acoplamento de implementação

**Princípio:** o teste exercita comportamento e contrato observáveis pela interface pública (endpoint, caso de uso exposto, tela) — nunca a estrutura interna.

Evite:
- Dublê de colaborador **interno** (classe, serviço, repositório do próprio projeto) que não é fronteira real de dependência.
- Teste direto de método privado. Se ele parece precisar de teste próprio, ou já é coberto pelo comportamento público, ou é um conceito que merece virar unidade pública.
- Verificar o resultado por **canal lateral**: `SELECT` direto no banco, leitura de campo interno ou de cache quando a interface pública expõe o efeito (um `GET`, uma listagem). Consulta direta ao banco só é legítima quando o objeto do teste é a persistência em si (mapeamento, constraint, migration) e nenhuma interface pública a expõe.
- Depender de ordem interna de chamadas, nomes de classes internas, número de métodos invocados.

Exceção: quando o efeito **é** a chamada à fronteira externa (e-mail enviado, mensagem publicada), a asserção sobre o dublê dessa fronteira é o comportamento.

**Indicador:** o teste falha depois de uma refatoração que não mudou o comportamento. O defeito está no teste — corrija-o para observar comportamento; não desfaça a refatoração.

## 2. Teste tautológico

**Princípio:** o resultado esperado vem de fora da implementação. Expectativa que reproduz a lógica do código passa por definição e nunca acusa divergência.

Evite:
- `expect(add(a, b)).toBe(a + b)` — a fórmula do código reescrita no teste.
- Esperado calculado com a mesma função, constante, mapper ou regra de produção importada pelo teste.
- Snapshot gerado a partir da própria saída e aceito sem leitura.

Fontes de verdade aceitas:
- **Literal comprovado**: valor calculado à mão (`add(2, 3)` → `5`).
- **Exemplo resolvido** de um critério de aceitação ou de uma especificação funcional.
- **Contrato documentado** (OpenAPI, RFC, documentação do domínio).
- **Regra de negócio estabelecida** (história, glossário, constituição): o `0.10` do desconto aparece literal no teste.

**Indicador:** não existe defeito plausível na implementação que faça o teste falhar. Teste de sanidade: troque a implementação por uma versão errada plausível — o teste precisa vermelhar.

## 3. Desvio simulado (mock drift)

**Princípio:** o dublê representa o que a dependência real faz — não o que o código sob teste precisa que ela faça.

Evite dublê que:
- retorne valor impossível na dependência real (`null` onde ela garante coleção vazia; status, campo ou enum inexistente);
- lance exceção que a dependência nunca lança;
- reproduza contrato inexistente (método, endpoint ou campo inventado);
- introduza comportamento artificial só para o teste passar.

Fontes de verdade aceitas para o comportamento simulado:
- resposta real **gravada** (fixture capturada);
- documentação oficial da dependência;
- **tipos e contratos** da dependência (OpenAPI, schema, tipos do SDK) — dublê tipado pelo contrato, não `any`/`dynamic`;
- **teste de contrato**;
- exemplo de integração comprovadamente válido.

Fidelidade verificada: quando o dublê codifica um comportamento relevante da dependência, um teste de **contrato** (ou de integração contra sandbox/real) confirma que a dependência de fato se comporta assim e roda quando o contrato muda. Registre no teste a origem do comportamento simulado (nome da fixture, contrato, documento).

**Indicador:** a dependência muda e a suíte continua verde com a integração quebrada; ou o dublê exige um comportamento que você não consegue apontar em nenhuma fonte.

## 4. Fatiamento horizontal

**Princípio:** o conhecimento sobre a solução nasce durante a construção. Teste escrito antes dele compromete-se com um comportamento imaginado.

Evite:
- escrever a suíte completa de uma funcionalidade e só depois implementar;
- testar estrutura interna antes de entender o comportamento necessário;
- escrever todos os testes de uma camada antes de avançar para a próxima;
- antecipar cenários de funcionalidades ainda não desenvolvidas.

Pratique **fatias verticais**: uma fatia é um comportamento observável que atravessa as fronteiras envolvidas (tela → API → caso de uso → banco). Um teste representativo da fatia, observado falhar, depois o mínimo para passar; o que se aprendeu define a próxima fatia. Listar os comportamentos de uma HU como mapa é planejamento; **escrever** os testes é um por vez.

O nível do teste da fatia é o que prova o comportamento com o menor acoplamento: regra pura → unidade; fiação, persistência e contrato de erro → integração; promessa feita a outro sistema → contrato. Teste de unidade de uma invariante entra quando a regra surge numa fatia — não como bateria planejada da camada de domínio.

**Indicador:** mais de um teste vermelho ao mesmo tempo (além do da fatia atual); testes para comportamento que ninguém pediu ainda; camada inteira testada antes de a seguinte existir. A orquestração das fatias é da `ape-pair`.

## O teste detecta comportamento incorreto?

Um teste verde só vale se puder ficar vermelho pelo motivo certo.

- **Teste nascido antes do código:** o RED observado (falha por ausência do comportamento, não por erro de montagem) é a prova.
- **Teste escrito depois** (legado, caracterização, bug sem teste): quebre o comportamento de propósito, ou use mutação se a constituição/stack tiver instrumento, e confirme a falha; restaure em seguida.
- **Asserção relevante:** verifica o resultado que importa (payload, estado resultante, mensagem visível), não só "não lançou", "status 200" ou "não é nulo". Um conceito por teste.
