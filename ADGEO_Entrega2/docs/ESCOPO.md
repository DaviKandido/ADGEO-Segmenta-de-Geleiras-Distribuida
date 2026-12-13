# Parte 2: extensão implementada

Esta versão é executável de forma independente e mantém tiles, gRPC e eleição
em anel da primeira etapa. Acrescenta tratamento de falhas e análise de desempenho.

Tratamento de falhas: deadlines de RPC, tentativa em outro worker, sucessor
alternativo, nova eleição, cópia da entrada antes de confirmar a submissão,
persistência de jobs, cache por conteúdo/modelo e costura idempotente.

A demonstração encerra o líder com o job em execução e verifica que o eleito
retoma a mesma entrada e produz a máscara esperada. Também interrompe um worker.
O teste de reinício confere a disponibilidade do resultado salvo em disco.

O benchmark compara a mesma U-Net completa localmente e em três processos gRPC,
com três repetições, aquecimento e uma thread de CPU por processo. São imagens
sintéticas e pesos artificiais; o objetivo é medir custo de execução e comunicação.
Os números não representam qualidade de segmentação ou escala em rede física.

A replicação é básica, controlada pela aplicação: a entrada precisa de ao menos
uma confirmação adicional antes do aceite e resultados concluídos não são
substituídos por entradas atrasadas. Não há consenso por maioria nem proteção
geral contra partições. A retomada exige uma cópia disponível no eleito; nós que
estavam offline durante uma submissão não sincronizam automaticamente o histórico.

Distribuição de responsabilidades, com teoria e implementação compartilhadas:
Bruno/João (tiles, costura e métricas); Gabriel Valedo/Davi
(gRPC, Protobuf e U-Net); Vitor/Welbert (eleição, heartbeat e troca de coordenador).
Na segunda etapa, essas frentes se conectam na reexecução de tiles, na transmissão
do estado dos jobs e na eleição após falhas. A análise de desempenho relaciona
os custos da inferência, da comunicação e da coordenação.


