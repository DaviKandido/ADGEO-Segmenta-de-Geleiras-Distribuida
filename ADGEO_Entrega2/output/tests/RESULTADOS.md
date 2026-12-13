# Entrega 2: resultados executados

**26 testes aprovados**, sem falhas, erros ou ignorados. Duração da suíte: 20,15 s.

Execução em processos distintos na mesma máquina. A U-Net foi testada em CPU.
Imagens e pesos artificiais validam a engenharia, sem medir qualidade com geleiras reais.

## Testes

- `test_wait_retries_discovery_timeout_then_returns_job`: aprovado.
- `test_wait_stops_at_global_deadline_when_discovery_keeps_failing`: aprovado.
- `test_real_grpc_and_crash_recovery[none]`: aprovado.
- `test_real_grpc_and_crash_recovery[worker]`: aprovado.
- `test_real_grpc_and_crash_recovery[leader]`: aprovado.
- `test_idempotency_stale_election_and_restart`: aprovado.
- `test_two_nodes_are_sufficient`: aprovado.
- `test_nc_band_order_and_invalid_pixels`: aprovado.
- `test_cleanup_removes_long_directory_and_file`: aprovado.
- `test_cleanup_rejects_directories_not_created_by_this_instance`: aprovado.
- `test_rejoining_node_starts_above_remote_round`: aprovado.
- `test_rejected_election_does_not_elect_sender_as_single_survivor`: aprovado.
- `test_only_unreachable_peers_allow_single_survivor_election`: aprovado.
- `test_duplicate_during_completion_does_not_reopen_done`: aprovado.
- `test_existing_done_can_be_returned_without_live_replica`: aprovado.
- `test_leadership_is_rechecked_after_submit_lock`: aprovado.
- `test_split_join_unique_pixels[shape0-32-0]`: aprovado.
- `test_split_join_unique_pixels[shape1-64-17]`: aprovado.
- `test_split_join_unique_pixels[shape2-128-64]`: aprovado.
- `test_split_join_unique_pixels[shape3-32-0]`: aprovado.
- `test_metrics_global_not_mean_per_tile`: aprovado.
- `test_overlap_averages_probabilities_before_threshold`: aprovado.
- `test_npy_round_trip_and_reject_pickle`: aprovado.
- `test_validation_and_missing_tiles`: aprovado.
- `test_notebook_model_adapter_and_normalization`: aprovado.
- `test_unet_over_real_grpc_matches_local_tiled_inference`: aprovado.

## Falhas durante o processamento

| Cenário | Tempo total | Líder final | Máscara igual |
|---|---:|---:|---|
| none | 1,91 s | 3 | Sim |
| worker | 2,89 s | 3 | Sim |
| leader | 4,14 s | 2 | Sim |

## Comparação com a execução local

U-Net completa com pesos artificiais, três repetições; mediana local 2,91 s,
mediana distribuída 1,43 s; razão 2,04x.
Máscaras iguais em todas as repetições. Três peers, uma thread de CPU por processo.
Startup e aquecimento excluídos; comunicação, replicação, agendamento e espera incluídos no distribuído.
É um experimento local de custo computacional, sem validar qualidade ou escala entre máquinas físicas.

Logs, configurações e máscaras estão nas subpastas de `output/tests/demo`.
O arquivo `pytest.xml` documenta a suíte. Os resultados do benchmark estão em `benchmark_unet/benchmark.json` na entrega 2.
