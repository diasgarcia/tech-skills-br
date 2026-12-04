FROM mcr.microsoft.com/devcontainers/python:1-3.12-bookworm

ENV DEBIAN_FRONTEND=noninteractive \
    TZ=America/Sao_Paulo \
    VIRTUAL_ENV=/opt/venv \
    PATH="/opt/venv/bin:${PATH}"

RUN rm -f /etc/apt/sources.list.d/yarn.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends \
        sqlite3 \
        jq \
        git-lfs \
        tzdata \
    && rm -rf /var/lib/apt/lists/*

RUN python -m venv "${VIRTUAL_ENV}" \
    && chown -R vscode:vscode "${VIRTUAL_ENV}" \
    && printf 'export VIRTUAL_ENV="%s"\nexport PATH="%s/bin:${PATH}"\n' "${VIRTUAL_ENV}" "${VIRTUAL_ENV}" > /etc/profile.d/venv.sh
