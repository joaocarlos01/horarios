# Sandbox de execução para o Engine B (LLM→OR-Tools).
#
# O código Python que o LLM gera é executado DENTRO deste contentor, isolado da máquina
# anfitriã (sem rede, sem acesso ao disco do host, capabilities removidas — ver DockerRunner).
# A imagem traz apenas o Python e o OR-Tools; assim a dependência do solver nunca "suja" o
# ambiente do projeto.
FROM python:3.11-slim

# OR-Tools (CP-SAT) — a versão fica fixada aqui para reprodutibilidade da tese.
RUN pip install --no-cache-dir "ortools>=9.10,<10"

# Diretório de trabalho onde o runner injeta solver.py + problem.json e lê solution.json.
WORKDIR /work

# Sem ENTRYPOINT: o runner invoca explicitamente `python /work/solver.py`.
