FROM python:3.12.1-alpine3.19

WORKDIR /app

RUN apk add --no-cache curl

COPY ./solution/requirements.txt requirements.txt
RUN pip3 install --no-cache-dir -r requirements.txt

COPY ./solution/ .

ENV SERVER_PORT=8080

CMD ["python", "-m", "uvicorn", "api.app:app", "--host", "0.0.0.0", "--port", "8080"]