# ADGEO em dois ou mais PCs


## 1. Preparar cada PC

Conectem os PCs à mesma rede privada de confiança. Em cada um, abram o terminal (PowerShell no Windows) na pasta da entrega, onde está o arquivo `pyproject.toml`. Com Python 3.11 ou superior,
executem uma vez por PC. No Linux, o comando é `python3` e o interpretador do
ambiente é `.venv/bin/python`; no Ubuntu/Debian, se a criação do `.venv` falhar,
rodem antes `sudo apt install python3-venv`.

**Windows (PowerShell)**

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
ipconfig
```

**Linux**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e .
hostname -I
```

Anotem o **IPv4** (`ipconfig` no Windows, `hostname -I` no Linux) da conexão Wi-Fi ou Ethernet que liga os PCs. Ignorem
o gateway e adaptadores virtuais. Cada pessoa deve informar um IP diferente.
O modo `demo` usa dados sintéticos e funciona sem GPU ou PyTorch.

## 2. Configurar os IPs

Escolham uma ordem fixa. No PC 1, substituam os IPs do exemplo pelos endereços
anotados e executem o comando. Para dois PCs, informem apenas os dois IPs.

**Windows (PowerShell)**

```powershell
.\.venv\Scripts\python.exe -m scripts.lan 192.168.1.10 192.168.1.11 192.168.1.12
```

**Linux**

```bash
.venv/bin/python -m scripts.lan 192.168.1.10 192.168.1.11 192.168.1.12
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

### Três nós em dois PCs

O `scripts.lan` não aceita IP repetido. Para rodar os nós 1 e 3 no PC A e o nó 2
no PC B, editem o JSON à mão, deixando o mesmo conteúdo nos dois:

```json
{
  "peers": [
    {"id": 1, "address": "192.168.1.10:50051"},
    {"id": 2, "address": "192.168.1.11:50052"},
    {"id": 3, "address": "192.168.1.10:50053"}
  ],
  "heartbeat_interval": 0.3,
  "heartbeat_timeout": 0.8,
  "failure_timeout": 3,
  "election_timeout": 5,
  "tile_timeout": 30
}
```

### Liberar o firewall

Liberem apenas na rede privada. No exemplo, ajustem a faixa de IPs da rede.

**Windows (PowerShell como administrador)**

```powershell
New-NetFirewallRule -DisplayName "ADGEO" -Direction Inbound -Protocol TCP -LocalPort 50051-50053 -Action Allow -Profile Private -RemoteAddress LocalSubnet
```

**Linux (se o `ufw` estiver ativo)**

```bash
sudo ufw allow from 192.168.1.0/24 to any port 50051:50053 proto tcp
```

## 3. Iniciar os nós e verificar a rede

Cada pessoa executa **somente sua linha** e deixa o terminal aberto.

**Windows (PowerShell)**

```powershell
# PC 1
.\.venv\Scripts\python.exe -m adgeo node --id 1 --config config/cluster.lan.json
# PC 2
.\.venv\Scripts\python.exe -m adgeo node --id 2 --config config/cluster.lan.json
# PC 3, se houver
.\.venv\Scripts\python.exe -m adgeo node --id 3 --config config/cluster.lan.json
```

**Linux**

```bash
# PC 1
.venv/bin/python -m adgeo node --id 1 --config config/cluster.lan.json
# PC 2
.venv/bin/python -m adgeo node --id 2 --config config/cluster.lan.json
# PC 3, se houver
.venv/bin/python -m adgeo node --id 3 --config config/cluster.lan.json
```

Em outro terminal, na mesma pasta de **um** dos PCs, executem os dois comandos.

**Windows (PowerShell)**

```powershell
.\.venv\Scripts\python.exe -m adgeo status --config config/cluster.lan.json
.\.venv\Scripts\python.exe -m scripts.demo --config config/cluster.lan.json
```

**Linux**

```bash
.venv/bin/python -m adgeo status --config config/cluster.lan.json
.venv/bin/python -m scripts.demo --config config/cluster.lan.json
```

Após a eleição, todos devem mostrar `"online": true` e o mesmo `leader`, o maior
ID ativo. A demonstração confere se a máscara distribuída bate com a calculada
localmente. Na Entrega 2, abram `output/lan/demo/none/result/metrics.json`. O campo
`workers` informa quantos blocos cada ID processou. Na Entrega 1, consultem
`output/lan/demo/normal/metrics.json`.

## 4. Medir o desempenho na Entrega 2

Com os nós ainda ativos, rodem o benchmark em apenas um PC.

**Windows (PowerShell)**

```powershell
.\.venv\Scripts\python.exe -m scripts.benchmark --config config/cluster.lan.json --repetitions 3
```

**Linux**

```bash
.venv/bin/python -m scripts.benchmark --config config/cluster.lan.json --repetitions 3
```

O arquivo `output/lan/benchmark/benchmark.json` contém os tempos de cada execução,
as medianas local e distribuída, o ganho de velocidade (`speedup`) e a contagem de
blocos por nó. Confiram `all_peers_used` e `masks_equal` em cada amostra.
O modo padrão mede uma operação sintética muito simples, sensível ao custo da
comunicação. Para medir a U-Net, sigam as instruções de medição com a U-Net no [README da Entrega 2](ADGEO_Entrega2/README.md).

Para comparar rodadas, mudem a pasta de saída com `--output output/lan/rodada2`.
Registrem quais máquinas e qual rede foram usadas. Os resultados já incluídos
em `output/tests` são históricos e foram coletados em uma única máquina.

## 5. Demonstrar falhas, se desejado

Na Entrega 2, para testar a queda de nós, primeiro reiniciem cada um com o comando da etapa 3, acrescentando `--demo-delay 1`. Isso dá tempo para interromper um nó
durante o trabalho. Deixem o terminal desse nó à vista. Execute um cenário por vez no terminal do cliente.

**Windows (PowerShell)**

```powershell
.\.venv\Scripts\python.exe -m scripts.demo --config config/cluster.lan.json --scenario worker
# Reiniciem o nó interrompido e aguardem a eleição antes do próximo teste.
.\.venv\Scripts\python.exe -m scripts.demo --config config/cluster.lan.json --scenario leader
```

**Linux**

```bash
.venv/bin/python -m scripts.demo --config config/cluster.lan.json --scenario worker
# Reiniciem o nó interrompido e aguardem a eleição antes do próximo teste.
.venv/bin/python -m scripts.demo --config config/cluster.lan.json --scenario leader
```

Quando o cliente pedir, pressionem **Ctrl+C no terminal do nó indicado**.
O cenário `worker` interrompe o menor ID. O cenário `leader` interrompe o maior
e verifica se o sucessor concluiu o mesmo trabalho. O cliente não encerra
processos em outros computadores. Cada cenário salva seu próprio
`output/lan/demo/<cenário>/evidence.json`. O tempo total inclui a intervenção
humana. Reiniciem os nós **sem o atraso** antes de medir desempenho novamente.


## Se um nó aparecer offline

- Confira o IP atual (`ipconfig` ou `hostname -I`), o ID do processo e a cópia do JSON em todos os PCs.
- Com o nó iniciado, teste a conexão a partir de outro PC. Por exemplo, para
  o PC 2 da tabela, usem `Test-NetConnection 192.168.1.11 -Port 50052` com o IP real.
  Esperem `TcpTestSucceeded : True`. Façam também o teste no sentido inverso.
  No Linux, usem `nc -zv 192.168.1.11 50052`; a resposta deve indicar conexão
  bem-sucedida (`succeeded`), e não `refused` ou `timed out`.
- Se falhar, confira a regra de entrada e se a rede Wi-Fi permite comunicação
  entre dispositivos. Algumas redes de convidados isolam os clientes.
- Se todos aparecerem online com líderes diferentes, verifiquem a comunicação
  entre os próprios nós, aguardem alguns segundos e repitam o status.
- Para encerrar a sessão, usem Ctrl+C em cada terminal de nó.