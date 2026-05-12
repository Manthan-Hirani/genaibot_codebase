FROM python:3.10-slim

# Set working directory
WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    redis-server \  
    build-essential \
    libpq-dev \
    git\
    ffmpeg \
    curl \  
    && rm -rf /var/lib/apt/lists/*

# Copy requirements and install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy project code
COPY . .

# Expose Flask port & redis
EXPOSE 5000

# Run Flask app (adjust if you use app.py / main.py / wsgi.py)
# CMD ["python", "app/src/main.py"]
# Start Redis + Flask together
CMD redis-server --daemonize yes && python app/src/main.py