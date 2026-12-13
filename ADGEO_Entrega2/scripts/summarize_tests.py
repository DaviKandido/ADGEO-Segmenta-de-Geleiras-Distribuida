"""Gera um resumo legível a partir das evidências efetivamente executadas."""
from pathlib import Path
import importlib.metadata as metadata
import json
import platform
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]


def main():
    suite = ET.parse(ROOT/'output/tests/pytest.xml').getroot().find('testsuite')
    assert suite is not None
    assert all(suite.get(k) == '0' for k in ('failures', 'errors', 'skipped'))
    results = json.loads((ROOT/'output/tests/demo/summary.json').read_text())
    lines = ['# Evidências de teste - 31/10/2026', '',
        f"Suíte final: **{suite.get('tests')} aprovados, 0 falhas, 0 erros e 0 ignorados**, em {float(suite.get('time')):.2f} s.",
        'Uma verificação adicional repetiu o cenário normal duas vezes no mesmo diretório: ambas aprovadas.',
        '', '## Ambiente', '', f'- Sistema: {platform.system()} {platform.release()}',
        f'- Python: {platform.python_version()}']
    for package in ('grpcio', 'protobuf', 'numpy', 'torch', 'xarray', 'netCDF4', 'pytest'):
        lines.append(f'- {package}: {metadata.version(package)}')
    lines += ['', '## Demonstração com falhas', '',
        'Três processos gRPC reais na mesma máquina; entrada sintética [13, 577, 641],',
        '42 tiles e 369.780 pixels válidos. O backend devolve a primeira banda como probabilidade.',
        'A área de pixel de 100 m² usada nessa demonstração também é um parâmetro sintético.', '',
        '| Cenário | Líder final | Tempo total | Máscara igual à referência |',
        '|---|---:|---:|---|']
    labels = {'none': 'Normal', 'worker': 'Queda do worker 1', 'leader': 'Queda do líder 3'}
    for result in results:
        assert result['passed'] and result['mask_equals_local']
        lines.append(f"| {labels[result['scenario']]} | {result['final_coordinator']} | {result['total_seconds']:.3f} s | Sim |")
    leader = next(x for x in results if x['scenario'] == 'leader')
    lines += ['', f"Convergência após a queda do líder: {leader['reelection_seconds']:.3f} s nesta execução.",
        'Os tempos são amostras de verificação, sem análise estatística ou afirmação de speedup.',
        'IoU/Dice = 1,0 nesses cenários verificam o pipeline sintético, sem medir qualidade com geleiras reais.',
        '', '## Casos automatizados', '']
    for case in suite.findall('testcase'):
        lines.append(f"- `{case.get('classname')}.{case.get('name')}`: aprovado ({float(case.get('time')):.3f} s).")
    lines += ['', '## Arquivos', '',
        '- `pytest.xml`: resultado da suíte final em JUnit.',
        '- `demo/summary.json`: medições dos três cenários registrados no artigo.',
        '- `demo/{none,worker,leader}/node-N.log`: mensagens estruturadas dos peers.',
        '- `demo/{none,worker,leader}/evidence.json`: verificações de cada cenário.',
        '- `demo/{none,worker,leader}/result/`: máscaras e métricas globais.', '',
        '## Limites da validação', '',
        'A U-Net foi verificada em CPU com pesos artificiais e canais reduzidos nas mesmas classes do notebook.',
        'Os pesos treinados, a normalização e a base NetCDF real não foram fornecidos.',
        'Não houve treinamento nesta sessão, avaliação científica do modelo treinado nem execução em máquinas físicas distintas.',
        'A eleição e a retomada foram testadas com falhas por parada em rede conectada; não há garantia sob partições.', '']
    (ROOT/'output/tests/RESULTADOS.md').write_text('\n'.join(lines), encoding='utf-8')


if __name__ == '__main__':
    main()
