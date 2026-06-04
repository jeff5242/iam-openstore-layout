FROM python:3.11-slim

WORKDIR /app

# Install dependencies first for better layer caching
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy backend application code
COPY backend/ ./backend/

# Copy engine module (used by backend)
COPY engine/ ./engine/

# Copy CSV data file needed by seed_db.py
COPY 道具清單-5大維度.csv ./道具清單-5大維度.csv

# Copy venue JSON files needed by seed_db.py
COPY engine/venues/ ./engine/venues/

# Copy historical case files for reference layout feature
COPY engine/cases/ ./engine/cases/

WORKDIR /app/backend

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
