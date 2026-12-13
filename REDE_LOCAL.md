# ADGEO em dois ou mais PCs


## 1. Preparar cada PC

Conectem os PCs à mesma rede privada de confiança. Em cada um, abram o PowerShell
na pasta da entrega, onde está o arquivo `pyproject.toml`. Com Python 3.11 ou superior,
executem uma vez por PC.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
ipconfig
```

Anotem o **Endereço IPv4** da conexão Wi-Fi ou Ethernet que liga os PCs. Ignorem
o gateway e adaptadores virtuais. Cada pessoa deve informar um IP diferente.
O modo `demo` usa dados sintéticos e funciona sem GPU ou PyTorch.

## 2. Configurar os IPs

Escolham uma ordem fixa. No PC 1, substituam os IPs do exemplo pelos endereços
anotados e executem o comando. Para dois PCs, informem apenas os dois IPs.

```powershell
.\.venv\Scripts\python.exe -m scripts.lan 192.168.1.10 192.168.1.11 192.168.1.12
```

O comando grava `config/cluster.lan.json`. Copiem esse arquivo para a pasta
`config` da mesma entrega em cada PC, ou executem o mesmo comando em todos
com os IPs **na mesma ordem**. Também podem editar o JSON à mão. Preservem
`config/cluster.local.json` para os testes em um PC.

| Máquina do exemplo | ID | IP de exemplo | Porta TCP de entrada |
|---|---|---|---|
| PC 1 | 1 | 192.168.1.10 | 50051 |
| PC 2 | 2 | 192.168.1.11 | 50052 |
| PC 3 | 3 | 192.168.1.12 | 50053 |

Cada PC precisa aceitar conexões dos outros PCs na porta do seu nó. Se o
firewall bloquear a comunicação, permitam essa porta apenas na rede privada
e restrinjam a origem aos PCs do grupo. O protótipo usa gRPC sem autenticação
ou criptografia. Mantenham o firewall ligado e evitem expor as portas à internet.

## 3. Iniciar os nós e verificar a rede

Cada pessoa executa **somente sua linha** e deixa o terminal aberto.

```powershell
# PC 1
.\.venv\Scripts\python.exe -m adgeo node --id 1 --config config/cluster.lan.json
# PC 2
.\.venv\Scripts\python.exe -m adgeo node --id 2 --config config/cluster.lan.json
# PC 3, se houver
.\.venv\Scripts\python.exe -m adgeo node --id 3 --config config/cluster.lan.json
```

Em outro terminal, na mesma pasta de **um** dos PCs, executem os dois comandos.

```powershell
.\.venv\Scripts\python.exe -m adgeo status --config config/cluster.lan.json
.\.venv\Scripts\python.exe -m scripts.demo --config config/cluster.lan.json
```

Após a eleição, todos devem mostrar `"online": true` e o mesmo `leader`, o maior
ID ativo. A demonstração confere se a máscara distribuída bate com a calculada
localmente. Na Entrega 2, abram `output/lan/demo/none/result/metrics.json`. O campo
`workers` informa quantos blocos cada ID processou. Na Entrega 1, consultem
`output/lan/demo/normal/metrics.json`.

## 4. Medir o desempenho na Entrega 2

Com os nós ainda ativos, rodem o benchmark em apenas um PC.

```powershell
.\.venv\Scripts\python.exe -m scripts.benchmark --config config/cluster.lan.json --repetitions 3
```

O arquivo `output/lan/benchmark/benchmark.json` contém os tempos de cada execução,
as medianas local e distribuída, o ganho de velocidade (`speedup`) e a contagem de
blocos por nó. Confiram `all_peers_used` e `masks_equal` em cada amostra.
O modo padrão mede uma operação sintética muito simples, sensível ao custo da
comunicação. Para medir a U-Net, sigam a seção **Benchmark da U-Net na rede**
do [README da Entrega 2](ADGEO_Entrega2/README.md).

Para comparar rodadas, mudem a pasta de saída com `--output output/lan/rodada2`.
Registrem quais máquinas e qual rede foram usadas. Os resultados já incluídos
em `output/tests` são históricos e foram coletados em uma única máquina.

## 5. Demonstrar falhas, se desejado

Na Entrega 2, para testar queda de nós basta usar o Ctrl+C em um dos terminais se um dos pcs e reiniciem cada um com o comando da etapa 3 acrescentando `--demo-delay 1`. Isso dá tempo para interromper um nó
durante o trabalho. Deixem o terminal desse nó à vista. Execute um cenário por vez no terminal do cliente.

```powershell
.\.venv\Scripts\python.exe -m scripts.demo --config config/cluster.lan.json --scenario worker
# Reiniciem o nó interrompido e aguardem a eleição antes do próximo teste.
.\.venv\Scripts\python.exe -m scripts.demo --config config/cluster.lan.json --scenario leader
```

Quando o cliente pedir, pressionem **Ctrl+C no terminal do nó indicado**.
O cenário `worker` interrompe o menor ID. O cenário `leader` interrompe o maior
e verifica se o sucessor concluiu o mesmo trabalho. O cliente não encerra
processos em outros computadores. Cada cenário salva seu próprio
`output/lan/demo/<cenário>/evidence.json`. O tempo total inclui a intervenção
humana. Reiniciem os nós **sem o atraso** antes de medir desempenho novamente.


## Se um nó aparecer offline

- Confira o IP atual no `ipconfig`, o ID do processo e a cópia do JSON em todos os PCs.
- Com o nó iniciado, teste a conexão a partir de outro PC. Por exemplo, para
  o PC 2 da tabela, usem `Test-NetConnection 192.168.1.11 -Port 50052` com o IP real.
  Esperem `TcpTestSucceeded : True`. Façam também o teste no sentido inverso.
- Se falhar, confira a regra de entrada e se a rede Wi-Fi permite comunicação
  entre dispositivos. Algumas redes de convidados isolam os clientes.
- Se todos aparecerem online com líderes diferentes, verifiquem a comunicação
  entre os próprios nós, aguardem alguns segundos e repitam o status.
- Para encerrar a sessão, usem Ctrl+C em cada terminal de nó.
