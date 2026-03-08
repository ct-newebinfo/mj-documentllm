import logging
import os
import sys
from src.utils import config

def setup_logger(name: str = "app", log_level: int = None) -> logging.Logger:
    """Setup and return a logger."""
    logger = logging.getLogger(name)
    
    # Avoid adding handlers multiple times
    if logger.hasHandlers():
        return logger
        
    if log_level is None:
        log_level = getattr(logging, config.LOG_LEVEL.upper(), logging.INFO)
    
    logger.setLevel(log_level)
    
    # Create logs directory if it doesn't exist
    log_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "logs")
    if not os.path.exists(log_dir):
        os.makedirs(log_dir)
        
    # File Handler
    file_handler = logging.FileHandler(os.path.join(log_dir, "app.log"), encoding="utf-8")
    file_fmt = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    file_handler.setFormatter(file_fmt)
    logger.addHandler(file_handler)
    
    # Console Handler
    console_handler = logging.StreamHandler(sys.stderr)
    console_handler.setFormatter(file_fmt)
    logger.addHandler(console_handler)
    
    return logger

# Default logger
logger = setup_logger()
