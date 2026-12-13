# Entrega 1: escopo e defesa

Requisitos selecionados: RPC por gRPC e eleição de líder manual em anel LCR.
A divisão espacial e o cálculo das métricas pertencem ao problema computacional.

Fluxo: cliente envia cena ao líder; líder divide e distribui tiles; workers
devolvem probabilidades; líder costura e calcula métricas. Heartbeats detectam
suspeita; Election e Coordinator circulam entre sucessores do anel.

O teste de eleição demonstra que outro nó passa a coordenar novos trabalhos.
A recuperação automática de um trabalho em andamento é uma extensão da entrega 2.
Timeout não prova falha; esta eleição não resolve partições da rede.

Distribuição de responsabilidades, com teoria e implementação compartilhadas em cada dupla:

- Bruno e João: teoria, implementação e testes de tiles, costura e métricas.
- Gabriel Valedo e Davi: teoria RPC, contrato, cliente/servidor e integração U-Net.
- Vitor e Welbert: teoria LCR, anel lógico, heartbeat e demonstração da eleição.

Todos os integrantes devem
explicar a diferença entre treinamento e inferência, média de probabilidades e
média de métricas, eleição de coordenador e recuperação do estado de um job.

O relatório tem limite de quatro páginas, sem capa separada. A logo consta no
cabeçalho do artigo. A autoria e a reescrita final são responsabilidade do grupo.
