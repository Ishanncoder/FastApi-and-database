# 1. Select Python base image
FROM python:3.13-slim

# 2. Set working directory
WORKDIR /app

# 3. Copy requirements.txt into container
COPY requirements.txt .

# 4. Install dependencies
RUN pip install --no-cache-dir -r requirements.txt

# 5. Copy all project files into container
COPY . .

# 6. Start FastAPI application
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]

