FROM python:3.12-slim
WORKDIR /app
COPY . .
ENV PORT=8005
EXPOSE 8005
CMD ["python3", "app.py"]
