# ADGEO distribuído - Computação Distribuída, entrega 2

Esta é a **segunda etapa**, executável de forma independente. Inclui tratamento
de falhas e análise de desempenho, mantendo a arquitetura da primeira entrega.
O artigo de até seis páginas está em `output/pdf/ADGEO_Entrega2.pdf`.
O roteiro de apresentação de dez minutos está em `docs/ESCOPO_E_DEFESA.md`.

Para usar dois ou mais PCs, veja [Em máquinas diferentes](#em-máquinas-diferentes).
Sem `--config`, a demonstração e o benchmark continuam criando três processos locais.

## Análise de desempenho desta etapa

Após instalar o suporte PyTorch, execute o experimento reproduzível:

```powershell
.\.venv\Scripts\python.exe -m scripts.benchmark --backend unet --synthetic-weights --repetitions 3 --output output/tests/benchmark_unet
```

O comando constrói uma U-Net com os canais completos do notebook e pesos
artificiais, aquece as execuções e compara o pipeline local com três processos
gRPC. Faz três repetições com uma thread de CPU por processo e confirma a
igualdade das máscaras. O resultado é `output/tests/benchmark_unet/benchmark.json`.
O tempo distribuído inclui comunicação, replicação, agendamento e espera do
cliente; a inicialização dos processos fica fora da medição.

Para avaliar os pesos treinados, substitua `--synthetic-weights` por
`--checkpoint models/unet_melhor.pth --normalization models/normalizacao.npz`.
O experimento registrado usa imagens sintéticas: avalia custo computacional e
comunicação, sem medir qualidade científica ou escalabilidade entre máquinas físicas.
O arquivo artificial de pesos é gerado localmente e não acompanha o ZIP.

Protótipo em Python que distribui **inferência** de segmentação por tiles usando
gRPC/Protobuf e elege um coordenador com uma implementação manual de
Chang-Roberts (LCR) em anel lógico. Qualquer peer pode ser coordenador e worker.

O código foi preparado a partir da proposta do grupo e do `UNet.ipynb` fornecido.
O notebook e os dois PDFs originais foram preservados.

## Comece por aqui

No PowerShell, dentro desta pasta:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m scripts.demo --output output/tests/demo
```

A demonstração sobe três processos reais com portas locais livres, executa
três cenários (normal, queda de worker e queda do líder), confere a máscara
contra a referência local, salva as evidências e encerra todos os processos.
É possível executá-la sem GPU, sem baixar a base e sem pesos treinados.

**O backend `demo` é sintético:** devolve a primeira banda como probabilidade.
Serve para verificar transporte, paralelismo, costura, métricas e recuperação.
Seu IoU/Dice de 1,0 não é resultado científico de segmentação de geleiras.

Para incluir os testes opcionais de U-Net e NetCDF:

```powershell
.\.venv\Scripts\python.exe -m pip install torch --index-url https://download.pytorch.org/whl/cpu
.\.venv\Scripts\python.exe -m pip install xarray netCDF4
.\.venv\Scripts\python.exe -m pytest -q --junitxml=output/tests/pytest.xml
```

Os testes de U-Net usam pesos artificiais e canais menores nas mesmas classes
do notebook. Conferem compatibilidade do carregamento, normalização e inferência
por gRPC. Sem as dependências opcionais, esses testes aparecem como `skipped`.

## Execução manual em três terminais

Abra cada comando em um terminal diferente, na mesma pasta:

```powershell
.\.venv\Scripts\python.exe -m adgeo node --id 1
```

```powershell
.\.venv\Scripts\python.exe -m adgeo node --id 2
```

```powershell
.\.venv\Scripts\python.exe -m adgeo node --id 3
```

Em um quarto terminal:

```powershell
.\.venv\Scripts\python.exe -m adgeo status
.\.venv\Scripts\python.exe -m adgeo make-demo
.\.venv\Scripts\python.exe -m adgeo submit --input data/scene_demo.npz --job-id cena-001 --output output/cena-001
```

O maior ID ativo vence a eleição. O líder também pode inferir tiles; há uma
inferência por vez em cada peer, com peers diferentes trabalhando em paralelo.
`Ctrl+C` encerra um nó. Para demonstrar falha durante o job, inicie os peers com
`--demo-delay 0.3`, envie a cena e encerre o terminal do líder 3. O nó 2 assume
e o cliente volta a consultar o novo coordenador automaticamente.

Para buscar novamente um resultado já submetido:

```powershell
.\.venv\Scripts\python.exe -m adgeo result --job-id cena-001 --output output/cena-001
```

Saídas: `mask.npy` (classes 0, 1 e 255), `mask.png` (visualização),
`metrics.json` e `job_id.txt`. Na imagem, azul representa classe 1, preto classe
0 e cinza pixels ignorados. Ausência de gabarito permite inferência e contagem
de pixels previstos; IoU/Dice só são calculados quando há gabarito.

## Em máquinas diferentes

Instale a Entrega 2 em cada PC. Consulte o IPv4 da conexão ativa com
`ipconfig` e substitua os IPs de exemplo no comando abaixo. Para dois PCs,
informe só os dois endereços. A ordem define os IDs, começando em 1.

```powershell
.\.venv\Scripts\python.exe -m scripts.lan 192.168.1.10 192.168.1.11 192.168.1.12
```

O comando grava `config/cluster.lan.json`. Copie o arquivo para os demais PCs
ou execute o comando em todos na mesma ordem. O servidor escuta em
`0.0.0.0:porta`. Permita as conexões dos demais PCs à porta TCP do seu nó
na rede privada. As portas dos nós 1, 2 e 3 são 50051, 50052 e 50053.

Em cada PC, ajuste o ID e deixe o comando em execução.

```powershell
.\.venv\Scripts\python.exe -m adgeo node --id 1 --config config/cluster.lan.json
```

Em outro terminal de apenas um PC, execute os comandos abaixo. Todos os nós
devem aparecer online, com o mesmo líder e o modelo `demo-v1`.

```powershell
.\.venv\Scripts\python.exe -m adgeo status --config config/cluster.lan.json
.\.venv\Scripts\python.exe -m scripts.demo --config config/cluster.lan.json
.\.venv\Scripts\python.exe -m scripts.benchmark --config config/cluster.lan.json --repetitions 3
```

Os resultados ficam em `output/lan/demo/none/result/metrics.json` e
`output/lan/benchmark/benchmark.json`. Verifique `workers` para saber quantos
tiles cada ID processou e `all_peers_used` em cada repetição do benchmark.
Cada execução usa IDs de job novos. Para preservar medições anteriores,
informe outra pasta com `--output`. Para enviar uma cena própria, use os
comandos `submit` e `result` com o mesmo `--config config/cluster.lan.json`.

### Falhas na rede

Reinicie os nós com `--demo-delay 1` para dar tempo de interromper o job.
No terminal do cliente, acrescente `--scenario worker` ou `--scenario leader`
ao comando `scripts.demo`. Ao receber o aviso, pressione Ctrl+C no terminal do
nó indicado. Aguarde o resultado e reinicie esse nó antes do próximo cenário.
O script verifica a recuperação e grava `output/lan/demo/<cenário>/evidence.json`.
O tempo total inclui a intervenção manual. Remova o atraso antes de medir desempenho.

Cada nó guarda seus próprios dados em `data/node-N`. Não é necessário um disco
compartilhado. A composição do cluster é estática; não há registro dinâmico.
Dois nós são suficientes. Com três, a falha de um nó ainda deixa dois ativos.

### Benchmark da U-Net na rede

Instale PyTorch em todos os PCs. Para reproduzir o experimento com pesos
artificiais, gere os arquivos **uma única vez** no PC que executará o benchmark.

```powershell
.\.venv\Scripts\python.exe -m scripts.benchmark --prepare-synthetic-weights models/artificiais
```

Copie `models/artificiais/unet.pth` e `models/artificiais/normalizacao.npz` para
os mesmos caminhos em todos os PCs. O identificador do modelo depende dos bytes
dos dois arquivos. Encerre os nós de demonstração e inicie cada nó com a U-Net,
ajustando o ID. Para comparar CPU com uma thread, defina as duas variáveis
abaixo antes de iniciar cada processo.

```powershell
$env:OMP_NUM_THREADS = '1'
$env:MKL_NUM_THREADS = '1'
.\.venv\Scripts\python.exe -m adgeo node --id 1 --config config/cluster.lan.json --backend unet --checkpoint models/artificiais/unet.pth --normalization models/artificiais/normalizacao.npz
```

Em outro terminal, em um único PC, execute o benchmark. Com `--config`, a
opção `--synthetic-weights` identifica a origem dos arquivos no relatório.

```powershell
.\.venv\Scripts\python.exe -m scripts.benchmark --config config/cluster.lan.json --backend unet --checkpoint models/artificiais/unet.pth --normalization models/artificiais/normalizacao.npz --synthetic-weights --repetitions 3 --output output/lan/benchmark_unet
```

Para usar pesos treinados, substitua os caminhos nos dois comandos e remova
`--synthetic-weights`. A imagem do benchmark continua sendo sintética.

## Usando a U-Net do notebook

**Treinar e inferir são etapas diferentes.** O notebook treina e seleciona
pesos em uma máquina. O cluster reutiliza os mesmos pesos para inferência em
paralelo. Não há agregação de gradientes nem treinamento distribuído neste projeto.

Não foram fornecidos o arquivo `unet_melhor.pth`, a normalização ou os arquivos
NetCDF da base. Por isso a qualidade com o modelo treinado e a base real ainda
precisa ser validada pelo grupo. Não há download nem retreinamento automático.

1. Execute o notebook original no ambiente com GPU e baixe da mesma execução
   `unet_melhor.pth` e `normalizacao.npz`. Use os pesos escolhidos pela validação,
   sem selecionar checkpoints pelo teste.
2. Coloque os dois arquivos em `models/` em **todas** as máquinas. O notebook já
   salva ambos; não é necessário exportar para ONNX ou mudar sua arquitetura.
3. Instale PyTorch apropriado para CPU ou CUDA e `xarray netCDF4`. Para CPU,
   use os comandos de instalação opcional acima. Para GPU, siga o seletor oficial
   de instalação do PyTorch para a versão de CUDA da máquina.
4. Inicie cada nó assim, ajustando o ID:

```powershell
.\.venv\Scripts\python.exe -m adgeo node --id 1 --backend unet --checkpoint models/unet_melhor.pth --normalization models/normalizacao.npz --device cpu
```

Para GPU, use `--device cuda`. Peers CPU e GPU podem coexistir com os mesmos
arquivos. O hash dos pesos, da normalização e da ordem de bandas identifica o
modelo; workers com hash diferente não recebem trabalho daquele job.

O adaptador copia as classes do notebook e aceita o dicionário de checkpoint
com a chave `modelo`. Usa `eval()`, `inference_mode()`, `softmax` e a
probabilidade da classe 1. A normalização é `(imagem - media) / desvio` por
banda, com pixels inválidos zerados **depois** da normalização, como no notebook.

Bandas, nesta ordem:
`B1 B2 B3 B4 B5 B6 B7 B8 B8A B9 B10 B11 B12`.

Para converter **um** patch NetCDF da base:

```powershell
.\.venv\Scripts\python.exe -m adgeo prepare-nc --input dados/um_patch.nc --output data/um_patch.npz
.\.venv\Scripts\python.exe -m adgeo submit --input data/um_patch.npz --job-id patch-001 --tile-size 128 --overlap 32 --output output/patch-001
```

O leitor reproduz `mask_all_g_id`, `CLOUDLESS_MASK`, `FILL_MASK` e `mask_nok`
do notebook. Gabarito: 0=fundo, 1=geleira, 255=ignorado.

**Patches diferentes da base não são automaticamente uma única cena.** Para
costurar arquivos distintos, é necessário primeiro organizá-los com coordenadas,
CRS, resolução e data compatíveis. O sistema costura somente tiles derivados
da mesma matriz de entrada. Um patch de 128x128 com tile 128 produz um tile;
para explorar paralelismo em uma cena, ela precisa ser maior ou usar tiles menores.
Usar tiles menores muda o contexto visto pela rede e deve ser avaliado.

## Formato de entrada e métricas

O cliente recebe um NPZ com `image`: float32 `[bandas, altura, largura]` e
`truth`: opcional `[altura, largura]` em 0/1/255. Envie valores espectrais originais;
o worker realiza a normalização no backend U-Net.

Tiles têm ID espacial, posição x/y, dimensões válidas e padding em zero. O
stride é `tile_size - overlap`. Na última linha/coluna, ajusta-se a posição para
cobrir a borda; a sobreposição final pode aumentar. A costura calcula a média
**das probabilidades** e só depois aplica o limiar 0,5. IDs repetidos são
ignorados pelo costurador.

IoU = TP/(TP+FP+FN); Dice = 2TP/(2TP+FP+FN). As contagens são feitas sobre a
**máscara final**, uma vez por pixel válido. Não se usa a média das métricas
dos tiles. Denominador zero produz `null`, sem substituir silenciosamente por 1.

Use `--pixel-area-m2 VALOR` somente se souber a área real de cada pixel em uma
grade de área constante, obtida da resolução/CRS. Sem isso, o sistema informa
contagens, sem inventar km². Graus de latitude/longitude não são metros.

## Comunicação e eleição

O contrato está em `adgeo/proto/cluster.proto`. Os stubs gerados são incluídos.

| RPC | Origem e destino | Conteúdo principal |
|---|---|---|
| Heartbeat | seguidor/cliente → peer | estado, líder, rodada, hash do modelo |
| Election | peer → sucessor alcançável | rodada e ID candidato |
| Coordinator | eleito/peer → sucessor | rodada e ID do eleito |
| SubmitJob | cliente → líder | ID, cena, gabarito opcional, parâmetros |
| ReplicateJob | líder → outros peers | entrada ou resultado completo |
| InferTile | líder → worker | ID, posição, tensor, validade, modelo e rodada |
| GetJob | cliente → líder | ID do job; estado e resultado |

LCR usa IDs únicos e anel unidirecional em ordem crescente. Um candidato maior
é encaminhado; um menor é substituído pelo ID local se o nó ainda não participa,
ou descartado se já participa. Receber o próprio ID elege o nó, que circula
`Coordinator`. Em um anel estável de n nós, LCR tem O(n²) mensagens no pior caso;
o anúncio do líder custa O(n). O(n log n) médio pressupõe a distribuição de
ordenações analisada no artigo, não é garantia deste protótipo.

A aplicação acrescenta rodadas `(contador persistido, iniciador)` para separar
eleições concorrentes e rejeitar mensagens antigas. Isso não equivale a
sincronizar relógios nem a implementar consenso. Heartbeats usam tempo monotônico
local. Timeout gera **suspeita** de falha; não prova que o processo morreu.
Se o sucessor estiver parado, o envio tenta os próximos membros do anel.

## Recuperação, garantias e limites

- Antes de confirmar um job novo, o líder exige confirmação de pelo menos uma
  réplica da entrada, quando há outros membros configurados. Sem uma réplica
  disponível a nova submissão é recusada e o cliente tenta novamente.
- O novo líder retoma jobs `queued` de seu disco. Resultados completos também
  são replicados. A retomada exige uma cópia da entrada no nó eleito; não há
  sincronização automática do histórico de um nó que estava offline.
- Tiles podem ser executados novamente. O cache usa hash de conteúdo e modelo;
  a costura aceita cada tile uma vez. É processamento com repetição e agregação
  idempotente, sem promessa de execução exatamente uma vez.
- Um `job_id` repetido com os mesmos parâmetros recupera o mesmo trabalho; com
  entrada diferente recebe `ALREADY_EXISTS`. Para um novo experimento use outro ID.
- Não há consenso por maioria, leases ou fencing externo. Uma partição da rede
  pode eleger líderes diferentes. O cenário suportado é falha por parada em LAN
  conectada; não anuncie tolerância geral a partições.
- RPCs são unários, sem TLS/autenticação, adequados à demonstração em rede
  confiável. Limite por mensagem: 64 MiB; por array: 48 MiB; até 10.000 tiles.
  Não é uma implementação para cenas arbitrariamente grandes. Streaming,
  armazenamento externo e replicação incremental são evoluções possíveis.
- Todos os peers precisam acessar o mesmo modelo. Não há download automático
  de pesos, gerenciamento de membros nem limpeza automática do cache.
- Testes locais usam processos distintos em uma máquina. Validam protocolo e
  recuperação, mas não comprovam desempenho ou ganho de velocidade entre máquinas.

## Organização

| Caminho | Função |
|---|---|
| `adgeo/node.py` | serviço, eleição, monitoramento, execução e recuperação |
| `adgeo/tiles.py` | divisão, costura e métricas globais |
| `adgeo/predictor.py`, `adgeo/unet.py` | backends e arquitetura do notebook |
| `adgeo/dataset.py` | leitura de um NetCDF e dados sintéticos |
| `adgeo/client.py`, `adgeo/cli.py` | descoberta do líder e interface de linha de comando |
| `scripts/lan.py` | configuração dos IPv4 e verificação dos nós na rede |
| `scripts/demo.py` | demonstração com processos locais ou nós já iniciados |
| `scripts/benchmark.py` | comparação entre execução local e distribuída |
| `tests/` | testes unitários e de integração |
| `docs/` | arquitetura, preparação para defesa e revisão do relatório |
| `output/tests/` | evidências de execução |
| `output/pdf/` | rascunho do artigo e fonte LaTeX |

Para regenerar os stubs após editar o contrato:

```powershell
.\.venv\Scripts\python.exe -m grpc_tools.protoc -I. --python_out=. --grpc_python_out=. adgeo/proto/cluster.proto
```

O artigo foi revisado tecnicamente por todos do grupo.
As responsabilidades estão organizadas nas três frentes informadas: Bruno/João
(tiles e métricas), Gabriel Valedo/Davi (gRPC e U-Net) e Vitor/Welbert
(eleição e heartbeat), com teoria e implementação compartilhadas por dupla.

## Referências

- gRPC: https://grpc.io/docs/languages/python/basics/
- Deadlines: https://grpc.io/docs/guides/deadlines/
- Chang e Roberts (1979): https://doi.org/10.1145/359104.359108
- U-Net: https://lmb.informatik.uni-freiburg.de/people/ronneber/u-net/
- Template SBC utilizado, disponibilizado pelo SBGames:
  https://www.sbgames.org/arquivos/Template_SBC/template-latex/
