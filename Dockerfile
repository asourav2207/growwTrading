FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --uid 10001 app
COPY server.py live_check.py host.py dashboard.py dashboard.html dashboard.js dashboard.css .
USER app
EXPOSE 8000
CMD ["python", "host.py"]
