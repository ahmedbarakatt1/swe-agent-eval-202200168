FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/* && pip install --no-cache-dir pytest==8.4.2 typing_extensions==4.15.0 && useradd -m -u 10001 lab && mkdir -p /work && chown lab:lab /work
RUN apt-get update && apt-get install -y --no-install-recommends less && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir flit_core==3.12.0
ENV PYTHONPATH=/work/src:/tmp/metadata PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 HOME=/home/lab LANG=C.UTF-8
WORKDIR /work
USER lab
CMD ["sleep", "infinity"]
