import logging

def setup_logging():
    """Configure root logging format and return the application logger."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )
    return logging.getLogger("researchpilot")

logger = setup_logging()
