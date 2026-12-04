FROM apache/airflow:3.0.6-python3.11

COPY --from=ghcr.io/astral-sh/uv:0.12.23 /uv /usr/local/bin/uv
COPY --chown=airflow:0 pyproject.toml uv.lock /opt/airflow/
RUN uv export --locked --no-emit-project --group test --output-file /tmp/fia-deps.txt \
    && uv pip install --target /opt/airflow/lab_deps --require-hashes -r /tmp/fia-deps.txt

# A imagem oficial inclui o provider standard. Confira a API usada pelo roteiro no build.
RUN python -c 'from airflow.providers.standard.sensors.filesystem import FileSensor; from airflow.sdk import Asset, dag, task' \
    && mkdir -p /opt/airflow/lab_state /opt/airflow/lab_data

COPY --chown=airflow:0 lab/ /opt/airflow/lab/
COPY --chown=airflow:0 solucoes/ /opt/airflow/solucoes/
COPY --chown=airflow:0 tests/ /opt/airflow/tests/

ENV PYTHONPATH=/opt/airflow/lab:/opt/airflow/lab_deps
