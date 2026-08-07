FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY ebay_bot ./ebay_bot
COPY config.yaml .

VOLUME ["/app/data"]

CMD ["python", "-m", "ebay_bot.main"]
