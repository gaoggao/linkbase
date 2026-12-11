FROM python:3.11-slim

WORKDIR /app

# 安装依赖（阿里云镜像，服务器已有）
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt -i http://mirrors.cloud.aliyuncs.com/pypi/simple/ --trusted-host mirrors.cloud.aliyuncs.com

# 复制代码
COPY app ./app
COPY static ./static

# 暴露端口
EXPOSE 8787

# 启动命令
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8787"]