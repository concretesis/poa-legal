#!/usr/bin/env bash
# Rotina semanal: atualiza a main, coleta para o R2, confere e publica o site.
# Para no primeiro erro. Se a coleta ficou incompleta ou trouxe relatório novo de efetividade,
# pergunta antes de publicar. Ver docs/ORQUESTRACAO.md.
set -euo pipefail

REPO="concretesis/poa-legal"

step() { printf '\n== %s\n' "$*"; }
fail() { printf '\nParei: %s\n' "$*" >&2; exit 1; }

confirm() {
    local answer=""
    printf '\n%s [s/N] ' "$1"
    read -r answer || true
    [[ "$answer" == [sS] ]]
}

# Lê data/run_summary.json: erros de extração, fontes com erro de coleta e relatórios novos.
read_summary() {
    uv run python - <<'PY'
import json
from pathlib import Path

summary = json.loads(Path("data/run_summary.json").read_text(encoding="utf-8"))
sources = summary["sources"]
failed = [name for name, item in sources.items() if item["ingest_errors"]]
print(summary["extract_errors"], sources["efetividade"]["downloaded"], ",".join(failed) or "-")
PY
}

# Numa função, o bash lê o script inteiro antes de o git pull poder trocar o arquivo.
main() {
    cd "$(dirname "${BASH_SOURCE[0]}")/.."

    for tool in git uv gh; do
        command -v "$tool" > /dev/null || fail "falta o comando $tool."
    done
    gh auth status > /dev/null 2>&1 || fail "entre no GitHub com: gh auth login"
    [[ -z "$(git status --porcelain)" ]] || fail "há mudanças sem commit. Guarde-as antes de rodar."

    step "1/4 Atualizar a main"
    git switch main
    git pull --ff-only

    step "2/4 Coletar (pode levar mais de meia hora)"
    local awake=()
    command -v caffeinate > /dev/null && awake=(caffeinate -i)
    CMPA_STORAGE=r2 ${awake[@]+"${awake[@]}"} uv run cmpa run --weekly

    step "3/4 Conferir"
    uv run cmpa summary
    local result extract_errors new_reports failed_sources
    result="$(read_summary)"
    read -r extract_errors new_reports failed_sources <<< "$result"

    [[ "$extract_errors" == 0 ]] || fail "$extract_errors erro(s) de extração. Nada foi publicado."
    if [[ "$failed_sources" != "-" ]]; then
        confirm "Houve erro ao coletar: $failed_sources. Essas fontes podem ficar desatualizadas. Publicar mesmo assim?" \
            || fail "nada foi publicado. Rode de novo para tentar a coleta outra vez."
    fi
    if [[ "$new_reports" != 0 ]]; then
        confirm "Há $new_reports PDF(s) novo(s) de efetividade. As notas precisam ser conferidas (docs/INGESTAO.md). Publicar sem conferir?" \
            || fail "nada foi publicado. A coleta já está no R2: confira as notas e publique com o comando do passo 3 de docs/ORQUESTRACAO.md."
    fi

    step "4/4 Publicar"
    gh workflow run pipeline.yml --repo "$REPO" --ref main -f publish_only=true
    printf '\nPublicação iniciada, leva uns 10 minutos: https://github.com/%s/actions/workflows/pipeline.yml\n' "$REPO"
}

main "$@"
exit
