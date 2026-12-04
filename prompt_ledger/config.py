import os
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Settings:
    data_dir: Path
    db_url: str = ''

    @classmethod
    def env(cls):
        root = Path(os.environ.get('PROMPT_LEDGER_DATA_DIR', 'data')).resolve()
        return cls(root, os.environ.get('PROMPT_LEDGER_DB_URL', ''))
