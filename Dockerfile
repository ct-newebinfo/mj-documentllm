FROM python:3.12-slim

# Install system dependencies including build-essential and git, which are often needed for Python ML packages
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    git \
    && rm -rf /var/lib/apt/lists/*

# Install uv for fast dependency resolution
ENV UV_COMPILE_BYTECODE=1
RUN curl -LsSf https://astral.sh/uv/install.sh | sh
ENV PATH="/root/.local/bin:${PATH}"

WORKDIR /app

# Copy requirements file early in the build process
COPY requirements_clean.txt .

# Create a virtual environment and install dependencies
# We use system environment for uv pip explicitly
RUN uv venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Install PyTorch first using the specific CUDA 12.1 index
RUN uv pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu121

# Install the remaining dependencies
RUN uv pip install -r requirements_clean.txt

# Copy the rest of the application
COPY . .

# Expose Streamlit default port
EXPOSE 8501

# Run the Streamlit application
ENTRYPOINT ["streamlit", "run", "src/web_ui.py", "--server.port=8501", "--server.address=0.0.0.0"]
