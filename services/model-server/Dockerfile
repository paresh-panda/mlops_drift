FROM python:3.11-slim

WORKDIR /app

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy all source files
COPY main.py .
COPY train.py .
COPY data_generator.py .
COPY MODEL.md .

# Generate synthetic data and train model at build time
RUN mkdir -p data model && \
    python -c "from data_generator import generate_dataset, save_dataset; \
               dataset = generate_dataset(num_samples=5000); \
               save_dataset(dataset, output_dir='data')" && \
    python train.py --data-dir data --output-dir model --samples 0

EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
