# ADGEO distribuído - Computação Distribuída, entrega 2

Esta é a **segunda etapa**, executável de forma independente. Inclui tratamento
de falhas e análise de desempenho, mantendo a arquitetura da primeira entrega.
O artigo de até seis páginas está em `output/pdf/ADGEO_Entrega2.pdf`.

Para usar dois ou mais PCs, veja [Em máquinas diferentes](#em-máquinas-diferentes).
Sem `--config`, a demonstração e o benchmark cria três processos locais.


## Como funciona

1. Você envia uma imagem.
2. O **líder** (o nó chefe) corta a imagem em quadrados (**tiles**).
3. Os **nós** (programas em execução, no mesmo PC ou em outros) analisam os quadrados.
4. O líder junta as respostas em um mapa: geleira ou fundo.
5. Se um nó cai, outro faz a parte dele. Se o líder cai, os nós elegem um novo (o de maior número).

| Termo | Em palavras simples |
|---|---|
| gRPC | Um computador pede para outro executar uma função |
| Heartbeat | Pergunta curta: "você está vivo?" |
| Eleição em anel | Cada nó passa a mensagem ao próximo até sobrar o novo líder |
| Réplica | Cópia do trabalho guardada em outro nó |
| U-Net | A rede neural que reconhece geleiras |
| Modo `demo` | Modelo falso, só para testar o sistema. **Não reconhece geleiras** |

## 1. Instalar e testar em um PC

Precisa de Python 3.11 ou mais novo. Rode na pasta do `pyproject.toml`.

**Windows (PowerShell)**

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m scripts.demo
```

**Linux**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
.venv/bin/python -m pytest -q
.venv/bin/python -m scripts.demo
```

A demonstração testa três casos: sem falha, queda de um nó e queda do líder.
No Ubuntu/Debian, se o `.venv` falhar, rode `sudo apt install python3-venv`.

## 2. Rodar em vários PCs

Instale em todos os PCs e conecte-os na mesma rede.

**Descubra o IP:** `ipconfig` (Windows) ou `hostname -I` (Linux).

**Crie a configuração**, trocando pelos IPs reais, na mesma ordem em todos os PCs:

**Windows (PowerShell)**

```powershell
.\.venv\Scripts\python.exe -m scripts.lan 192.168.1.10 192.168.1.11
```

**Linux**

```bash
.venv/bin/python -m scripts.lan 192.168.1.10 192.168.1.11
```

Para **3 nós em 2 PCs**, edite `config/cluster.lan.json` nos dois: o `scripts.lan` não aceita IP repetido.
Os nós 1 e 3 usam o IP do PC A (portas 50051 e 50053) e o nó 2 usa o do PC B (porta 50052).

**Libere o firewall** (Windows como administrador, com a rede Privada; Linux apenas se usar `ufw`):

**Windows (PowerShell)**

```powershell
New-NetFirewallRule -DisplayName "ADGEO" -Direction Inbound -Protocol TCP -LocalPort 50051-50053 -Action Allow -Profile Private -RemoteAddress LocalSubnet
```

**Linux**

```bash
sudo ufw allow from 192.168.1.0/24 to any port 50051:50053 proto tcp
```

**Ligue os nós**, um por terminal, trocando o `--id`:

**Windows (PowerShell)**

```powershell
.\.venv\Scripts\python.exe -m adgeo node --id 1 --config config/cluster.lan.json
```

**Linux**

```bash
.venv/bin/python -m adgeo node --id 1 --config config/cluster.lan.json
```

**Confira**, em outro terminal. Todos devem aparecer online e com o mesmo líder:

**Windows (PowerShell)**

```powershell
.\.venv\Scripts\python.exe -m adgeo status --config config/cluster.lan.json
```

**Linux**

```bash
.venv/bin/python -m adgeo status --config config/cluster.lan.json
```

## 3. Demonstrar falhas

Ligue os nós com `--demo-delay 1` no final do comando, para dar tempo de derrubar um.

**Windows (PowerShell)**

```powershell
.\.venv\Scripts\python.exe -m scripts.demo --config config/cluster.lan.json --scenario worker
.\.venv\Scripts\python.exe -m scripts.demo --config config/cluster.lan.json --scenario leader
```

**Linux**

```bash
.venv/bin/python -m scripts.demo --config config/cluster.lan.json --scenario worker
.venv/bin/python -m scripts.demo --config config/cluster.lan.json --scenario leader
```

Quando aparecer o aviso, aperte Ctrl+C no nó indicado. Depois ligue-o de novo.
O resultado fica em `output/lan/demo/`.

## 4. Medir o desempenho

Compara o tempo de um processo sozinho com o dos nós trabalhando juntos.
Use a U-Net, pois o modo `demo` é leve demais para mostrar ganho.

**Instale o PyTorch** em todos os PCs:

**Windows (PowerShell)**

```powershell
.\.venv\Scripts\python.exe -m pip install torch --index-url https://download.pytorch.org/whl/cpu
```

**Linux**

```bash
.venv/bin/python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
```

**Crie os pesos de teste** em um PC e copie a pasta `models/artificiais` para os outros:

**Windows (PowerShell)**

```powershell
.\.venv\Scripts\python.exe -m scripts.benchmark --prepare-synthetic-weights models/artificiais
```

**Linux**

```bash
.venv/bin/python -m scripts.benchmark --prepare-synthetic-weights models/artificiais
```

**Religue os nós** sem `--demo-delay`, usando um só processador por nó:

**Windows (PowerShell)**

```powershell
$env:OMP_NUM_THREADS = '1'
$env:MKL_NUM_THREADS = '1'
.\.venv\Scripts\python.exe -m adgeo node --id 1 --config config/cluster.lan.json --backend unet --checkpoint models/artificiais/unet.pth --normalization models/artificiais/normalizacao.npz
```

**Linux**

```bash
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
.venv/bin/python -m adgeo node --id 1 --config config/cluster.lan.json --backend unet --checkpoint models/artificiais/unet.pth --normalization models/artificiais/normalizacao.npz
```

**Meça**, sem derrubar nenhum nó:

**Windows (PowerShell)**

```powershell
.\.venv\Scripts\python.exe -m scripts.benchmark --config config/cluster.lan.json --backend unet --checkpoint models/artificiais/unet.pth --normalization models/artificiais/normalizacao.npz --synthetic-weights --repetitions 5 --output output/lan/benchmark_unet
```

**Linux**

```bash
.venv/bin/python -m scripts.benchmark --config config/cluster.lan.json --backend unet --checkpoint models/artificiais/unet.pth --normalization models/artificiais/normalizacao.npz --synthetic-weights --repetitions 5 --output output/lan/benchmark_unet
```

No `benchmark.json`, `speedup` é quantas vezes ficou mais rápido. Abaixo de 1, ficou mais lento.

## Limites

- Os testes usam imagens e pesos artificiais: medem o sistema, não a qualidade da detecção.
- Se a rede se dividir, podem surgir dois líderes.
- Um nó que estava desligado não recupera os trabalhos que perdeu.

## Onde está cada coisa

| Pasta ou arquivo | Conteúdo |
|---|---|
| `adgeo/node.py` | Eleição, cópias e distribuição do trabalho |
| `adgeo/tiles.py` | Corte e junção dos quadrados |
| `adgeo/predictor.py`, `unet.py` | Modelos |
| `adgeo/proto/cluster.proto` | Mensagens entre os nós |
| `scripts/` | Rede, demonstração e medição |
| `tests/` | Testes automáticos |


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