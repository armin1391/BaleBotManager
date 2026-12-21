"""تنظیمات اصلی BaleBotManager؛ فقط همین فایل را ویرایش کن."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(exist_ok=True)

# توکن بازوی مدیریتی؛ توکن را داخل کوتیشن قرار بده.
BOT_TOKEN = "توکن_ربات_مدیریتی_اینجا"

# شناسه عددی ادمین؛ فقط همین شناسه اجازه استفاده از پنل را دارد.
ADMIN_ID = 123456789

# آدرس رسمی Bot API بله
BALE_API_BASE = "https://tapi.bale.ai"

# بررسی تنظیمات ضروری
if not BOT_TOKEN or BOT_TOKEN == "توکن_ربات_مدیریتی_اینجا":
    raise RuntimeError("توکن بازوی مدیریتی را در config.py وارد کن.")
if not isinstance(ADMIN_ID, int) or ADMIN_ID <= 0:
    raise RuntimeError("ADMIN_ID باید شناسه عددی معتبر ادمین باشد.")
BALE_API_BASE = BALE_API_BASE.rstrip("/")
