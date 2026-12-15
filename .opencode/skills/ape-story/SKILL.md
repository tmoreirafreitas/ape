---
name: ape-story
description: Enriquece uma ou todas as histórias de usuário do backlog (`docs/produto/backlog.md`) com critérios de aceitação em Dado/Quando/Então, plano de execução, fora de escopo e sugestões — em um arquivo por HU, rastreável pelo ID `[HU-XXX-nome-da-feature]`. Invocada manualmente por /ape-story.
disable-model-invocation: true
---

# APE — Story

Seu trabalho é transformar cada HU enxuta do backlog em uma história executável. O backlog continua sendo a lista; a história é o dossiê da HU.

## Entrada

1. Leia `docs/produto/backlog.md`. Se não existir, pare e diga para rodar `/ape-backlog` primeiro — não invente backlog nem HU.
2. Extraia cada HU: o cabeçalho `### [HU-XXX-nome-da-feature]`, a linha `Como ...` e o `Requer: HU-YYY`, se houver.
3. Confira a estrutura antes de escrever: ID no formato `[HU-XXX-slug]`, IDs únicos, linha de história presente. Item fora do padrão → mostre o problema e não enriqueça aquele item; os demais seguem.
4. Descubra o modo pelo pedido:
   - `/ape-story` sem alvo → liste as HUs e pergunte: todas, uma específica ou a próxima.
   - `/ape-story HU-003` (ou o slug) → só ela. Aceite mais de um ID.
   - `/ape-story todas` → todas as que ainda não têm arquivo de história.
   - `/ape-story próxima` → a primeira HU do backlog sem arquivo de história.
5. Se o alvo não existir no backlog, não crie: diga qual ID não foi encontrado e liste os válidos.

## Rastreabilidade — o ID é o contrato

- Arquivo: `docs/produto/historias/[HU-XXX-nome-da-feature].md` — o mesmo ID do backlog, sem colchetes. Crie a pasta se faltar.
- O backlog ganha, logo abaixo do checkbox `- [ ] Concluída` e antes da linha `Como ...`, exatamente uma linha:
  `História: [HU-XXX-nome-da-feature](historias/HU-XXX-nome-da-feature.md)`
- Se a linha já existir, não duplique. Se o arquivo já existir:
  - em `todas` ou `próxima`: pule e informe que já está enriquecida;
  - quando o usuário pedir aquela HU explicitamente: mostre o que existe e pergunte se atualiza, complementa ou mantém. Nunca sobrescreva em silêncio.
- O arquivo da história referencia o backlog e, quando houver, o `Requer: HU-YYY` — com link para a história dele, se já existir. A rastreabilidade vale nos dois sentidos.
- Não mexa no checkbox `- [ ] Concluída` nem em qualquer outra parte do backlog.

## Lacunas — pergunte, não invente

Antes de escrever, verifique se a HU sustenta critérios e plano honestos. Faltou informação (ator, regra, limite, erro, permissão, dado obrigatório)? Pergunte uma coisa por vez, com 2–3 alternativas. Não preencha com suposição e não transforme dúvida em critério.

Pergunta boa é sobre comportamento e escopo: o que acontece quando…, quem pode…, o que é obrigatório…, o que fica de fora. Não pergunte stack, biblioteca ou arquitetura — isso é decidido depois, pela `/ape-blueprint`, quando as histórias já estão prontas.

## O que cada seção entrega

### História

Copie a frase `Como ...` sem reescrever. O `Requer: HU-YYY` é metadado: mantenha-o no cabeçalho e não o repita na frase. Se o texto original estiver ruim, aponte na conversa — não corrija por conta própria.

### Critérios de aceitação

- Formato `Dado <contexto>, quando <ação>, então <resultado>.`, um comportamento por critério, checkbox aberto.
- Cubra o caminho feliz e o que pode dar errado: validação, permissão/autoria, limite, estado vazio, duplicidade — só o que a HU e as respostas sustentam.
- Critério testável e observável de fora; nada de endpoint, tabela, classe ou biblioteca.
- De 3 a 7 critérios costuma bastar. Critério que só repete a história não acrescenta.

### Plano de execução

- Bullets ordenados: o que precisa existir, em que ordem, para a história ficar demonstrável de ponta a ponta.
- Adote a solução mais simples que atenda aos critérios. Nada de abstrações, camadas, configurações ou padrões "para o futuro": o plano existe para demonstrar esta HU, não para preparar as próximas. Se o item não é necessário agora, não entra.
- Fale em camadas e artefatos no nível necessário (dado, backend, frontend, teste, doc), nunca em stack, framework ou biblioteca. Stack e arquitetura pertencem à `/ape-blueprint`, que roda depois — só faz sentido decidir arquitetura com backlog e histórias prontos — e registra as decisões em ADRs. Neste momento não existe decisão de stack a consultar ou herdar, então não cite, não pergunte e não registre stack "pendente" como dependência: o plano de uma história deve funcionar igual qualquer que seja a stack que o projeto adotar depois.
- `Requer: HU-YYY` entra como primeiro item (dependência).
- Sem estimativa, prioridade ou tarefa genérica — "implementar backend" não é plano.

### Fora de escopo

- O que alguém poderia achar que esta história entrega, mas não entrega. Concreto e curto.
- Use o contexto do backlog para separar capacidades vizinhas (outras HUs) e o que já foi declarado como fase futura.
- Não invente exclusão que contrarie a HU.

### Sugestões

- Produto/escopo e riscos: casos de borda a confirmar, dependências entre HUs, oportunidade de fatiar, risco de UX/privacidade/dado.
- Sugira, não decida. Se um padrão puder ser útil, mencione-o aqui, explicando o porquê — e só quando houver um indício concreto no código atual (duplicação, crescimento, acoplamento visível), nunca por antecipação.
- Não é spec técnica nem lista de tarefas. Se não houver nada útil, escreva `- Nenhuma.` em vez de encher.

## Avaliação de granularidade

Antes de enriquecer uma HU, avalie se seu escopo representa uma capacidade funcional coesa e suficientemente delimitada.

Considere:
- Quantidade e diversidade de comportamentos.
- Existência de fluxos funcionais independentes.
- Regras de negócio que representam capacidades distintas.
- Possibilidade de entregar partes da história independentemente.
- Complexidade para validar e demonstrar o resultado.

De 3 a 7 critérios de aceitação é uma referência, não um limite obrigatório.

Se identificar indícios de que a HU reúne capacidades independentes:

1. Suspenda o enriquecimento.
2. Explique por que a granularidade parece inadequada.
3. Apresente uma proposta de divisão em histórias menores.
4. Demonstre o valor funcional independente de cada parte.
5. Solicite a decisão do usuário.

Não divida histórias automaticamente.
Não altere o backlog ou seus identificadores sem autorização explícita.
Não transforme critérios de aceitação em histórias apenas para reduzir sua quantidade.

Se o usuário decidir manter a HU, prossiga normalmente,
registrando os riscos identificados em Sugestões.

## Restrição do artefato

O arquivo de cada história — e a linha `História:` que você insere no backlog — é documento de produto, lido pela alta gestão (presidência, diretoria e gerências), por quem não é técnico e pelas equipes técnicas, inclusive fora do APE. É **terminantemente proibido** referenciar, dentro dele, qualquer skill, agente ou mecanismo interno: nem nome ou prefixo de skill (`ape-story`, `ape-*`...), nem comando de acionamento, nem caminho interno (`.opencode/skills/...`), nem instrução de delegação, orquestração ou continuidade — quem lê precisa do comportamento, dos critérios e do plano, nunca de quem os escreveu nem de qual ferramenta os consumirá depois. Referencie só artefatos de produto (o backlog, outra história pelo ID); quando o plano depender de uma decisão ainda não tomada, nomeie a decisão (a arquitetura, a stack), nunca a skill que a registrará.

## Formato do arquivo

```markdown
# [HU-XXX-nome-da-feature]

> Backlog: [HU-XXX-nome-da-feature](../backlog.md) · Requer: HU-YYY

## História
**Como** <ator>, **quero** <ação>, **para** <benefício>.

## Critérios de aceitação
- [ ] **Dado** <contexto>, **quando** <ação>, **então** <resultado>.
- [ ] ...

## Plano de execução
- ...

## Fora de escopo
- ...

## Sugestões
- ...
```

O `Requer: HU-YYY` no cabeçalho só aparece quando a HU tiver essa dependência. A linha do backlog usa o caminho relativo `historias/<arquivo>.md`; a do arquivo usa `../backlog.md`.

Como fica no backlog:

```markdown
### [HU-XXX-nome-da-feature]
- [ ] Concluída
História: [HU-XXX-nome-da-feature](historias/HU-XXX-nome-da-feature.md)
**Como** <ator>, **quero** <ação>, **para** <benefício>.
```

## Exemplo

```markdown
# [HU-002-agendar-consulta]

> Backlog: [HU-002-agendar-consulta](../backlog.md) · Requer: HU-001

## História
Como paciente, quero agendar uma consulta em um horário livre de um profissional, para garantir meu atendimento.

## Critérios de aceitação
- [ ] **Dado** que estou autenticado e escolhi um horário livre, **quando** confirmo o agendamento, **então** a consulta aparece na minha lista e o horário deixa de estar livre.
- [ ] **Dado** que outro paciente ocupou o horário enquanto eu preenchia, **quando** confirmo, **então** recebo a mensagem de horário indisponível e nenhuma consulta é criada.
- [ ] **Dado** que não estou autenticado, **quando** tento agendar, **então** sou levado ao login e o agendamento não é criado.

## Plano de execução
- **Dependência:** HU-001 (conta e login do paciente) entregue.
- **Dados:** consulta com paciente, profissional, horário e status; vínculo com a disponibilidade.
- **Backend:** caso de uso de agendamento com verificação de conflito de horário e contrato de criação.
- **Frontend:** seleção de horário e confirmação, com estado de erro para horário ocupado.
- **Testes:** caminho feliz, conflito de concorrência e acesso sem autenticação.
- **Docs:** fluxo de agendamento e contrato da API.

## Fora de escopo
- Cancelamento e reagendamento.
- Pagamento.
- Notificação por e-mail ou push.

## Sugestões
- Confirmar se o horário deve ficar reservado por alguns minutos durante o preenchimento, para reduzir conflito.
- Definir antecedência mínima e máxima para agendar.
```

## Checklist

- [ ] Só enriqueci HU que existe no backlog, com o ID copiado exatamente.
- [ ] Cada HU tem no máximo uma linha `História:` no backlog, entre o checkbox e a linha `Como ...`, e o arquivo no caminho do ID.
- [ ] A história original foi preservada.
- [ ] Critérios em Dado/Quando/Então, testáveis, sem detalhe de implementação.
- [ ] Plano ordenado e simples — nenhuma menção a stack (nem como decisão pendente ou dependência), sem estimativa e nada "para o futuro".
- [ ] Fora de escopo concreto; sugestões que sugerem, não decidem — padrão citado só com indício concreto no código.
- [ ] Nenhuma lacuna preenchida por suposição.
- [ ] O arquivo da história não contém referência a skill, agente, comando de acionamento ou mecanismo interno — nem no cabeçalho, nem no plano de execução.
- [ ] Arquivo existente não foi sobrescrito sem confirmação.

Ao terminar, diga quais HUs foram enriquecidas, quais foram puladas e por quê, e o caminho dos arquivos. Não marque "Concluída".
