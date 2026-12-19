FROM python:3.13-slim

WORKDIR /app

# Instala as dependências primeiro: enquanto o requirements.txt não mudar,
# o Docker reaproveita esta etapa do cache e o build fica mais rápido
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app/ app/
COPY dados/ dados/

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
