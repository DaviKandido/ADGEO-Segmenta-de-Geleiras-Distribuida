# ADGEO Segmentação de Gelerias Distribuida:

**Para rodar em dois ou mais PCs na mesma rede**, abra o [guia de rede local](REDE_LOCAL.md).

**Para um paso passo mais detalhado de como executar a aplicação**, abra o [guia de teste](/ADGEO_Entrega2/README.md).

Ele inclui a configuração dos IPs, o teste de comunicação, a demonstração e o
benchmark da Entrega 2. O arquivo `config/cluster.lan.json` de cada pasta contém
IPs de exemplo. Substitua-os antes de iniciar os nós.

Cada pasta é um projeto independente com código executável, testes, evidências,
instruções e artigo SBC com fonte LaTeX.

| Item                              | Entrega 1                                 | Entrega 2                                      |
| --------------------------------- | ----------------------------------------- | ---------------------------------------------- |
| RPC gRPC / Protobuf               | Sim                                       | Mantido                                        |
| Eleição manual em anel LCR        | Sim                                       | Mantida                                        |
| Tiles, costura e métricas globais | Sim                                       | Mantidos                                       |
| Jobs                              | Em memória no líder atual                 | Persistidos e replicados                       |
| Após queda do líder               | Eleição; cliente envia novo job           | Eleição; eleito retoma job replicado           |
| Tratamento de falhas              | Prazos, tentativas e sucessor alternativo | Acrescenta retomada e repetição idempotente    |
| Comparação de desempenho          | Não faz parte da etapa                    | Benchmark local versus peers locais ou em rede |

As instalações podem usar ambientes virtuais
separados. Os dois projetos usam o módulo Python `adgeo`, com versões diferentes
do serviço

A primeira entrega não inclui `ReplicateJob`. A segunda inclui essa
operação e a persistência dos trabalhos.

Os relatórios foram revisados tecnicamente pelos autores.
Não foram fornecidos os pesos treinados ou a base real; os experimentos usam dados/pesos artificiais e CPU. O código para carregar o modelo real está incluído.
