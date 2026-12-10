FROM python:3.11-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY infrawatch_agent.py .

USER nobody

CMD ["python", "infrawatch_agent.py"]
