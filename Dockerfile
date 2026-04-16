# inspection-doc-contradiction-detector-v2
# 迎检材料跨文档矛盾智能检测器 v2

FROM python:3.11-slim

# 设置工作目录
WORKDIR /app

# 安装系统依赖（OpenCV、PaddleOCR 需要）
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1-mesa-glx \
    libglib2.0-0 \
    libsm6 \
    libxext6 \
    libxrender-dev \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# 复制依赖文件
COPY requirements.txt .

# 安装 Python 依赖（先安装 CPU 版 PaddlePaddle）
RUN pip install --no-cache-dir paddlepaddle>=3.0 -i https://mirror.baidu.com/pypi/simple || \
    pip install --no-cache-dir paddlepaddle>=3.0

# 安装其他依赖
RUN pip install --no-cache-dir -r requirements.txt

# 安装 PaddleOCR（单独安装以确保正确版本）
RUN pip install --no-cache-dir "paddleocr>=2.7"

# 复制项目代码
COPY . .

# 创建必要目录
RUN mkdir -p data/logs data/output

# 设置环境变量
ENV PYTHONUNBUFFERED=1
ENV OCR_USE_GPU=0

# 默认使用 --mock 模式（无 LLM API Key 时）
CMD ["python", "-m", "inspection_detector", "-i", "./data", "-o", "./data/output", "--mock", "--format", "md"]
