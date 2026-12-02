FROM python:3.12-slim

WORKDIR /app

# 项目零第三方依赖；直接复制源码即可
COPY server.py ./
COPY app ./app
COPY data ./data

ENV HOST=0.0.0.0 \
    PORT=8000 \
    PYTHONUNBUFFERED=1

EXPOSE 8000

# 缓存目录挂载到 volume，容器重建后音频仍保留
VOLUME ["/app/cache"]

CMD ["python", "-u", "server.py"]
