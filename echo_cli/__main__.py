import os
import warnings

# ปิดข้อความแจ้งเตือนจากไลบรารี AI ที่ผู้ใช้ไม่จำเป็นต้องเห็น
os.environ.setdefault("TORCH_CPP_LOG_LEVEL", "ERROR")
os.environ.setdefault("TRANSFORMERS_VERBOSITY", "error")
os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
os.environ.setdefault("TQDM_DISABLE", "1")
warnings.filterwarnings("ignore")
import logging
logging.disable(logging.WARNING)

import sys
from .cli import main

sys.exit(main())
