"""کلاینت سبک و مستقیم برای Bot API بله."""
import json
import requests
from config import BALE_API_BASE


class BaleAPIError(Exception):
    def __init__(self, method, description, error_code=None):
        self.method = method
        self.description = description or "خطای نامشخص از سمت بله"
        self.error_code = error_code
        super().__init__(f"{method}: {self.description}")


class BaleAPI:
    def __init__(self, token, timeout=40):
        self.token = token
        self.timeout = timeout
        self.base_url = f"{BALE_API_BASE}/bot{token}"

    def call(self, method, data=None, files=None):
        try:
            response = requests.post(
                f"{self.base_url}/{method}",
                data=data if files else None,
                json=data if not files else None,
                files=files,
                timeout=self.timeout,
            )
            response.raise_for_status()
            payload = response.json()
        except requests.RequestException as exc:
            raise BaleAPIError(method, f"خطای ارتباطی: {exc.__class__.__name__}") from None
        except ValueError:
            raise BaleAPIError(method, "پاسخ سرور JSON معتبر نبود.") from None
        if not isinstance(payload, dict) or not payload.get("ok"):
            description = payload.get("description", "درخواست ناموفق بود.") if isinstance(payload, dict) else "پاسخ نامعتبر"
            code = payload.get("error_code") if isinstance(payload, dict) else None
            raise BaleAPIError(method, description, code)
        return payload.get("result")

    def get_me(self):
        return self.call("getMe")

    def get_updates(self, offset=None, timeout=30):
        data = {"timeout": timeout, "limit": 100}
        if offset is not None:
            data["offset"] = offset
        return self.call("getUpdates", data)

    def send_message(self, chat_id, text, keyboard=None):
        data = {"chat_id": chat_id, "text": text}
        if keyboard is not None:
            data["reply_markup"] = json.dumps(keyboard, ensure_ascii=False)
        return self.call("sendMessage", data)

    def get_file_bytes(self, file_id):
        info = self.call("getFile", {"file_id": file_id})
        file_path = info.get("file_path")
        if not file_path:
            raise BaleAPIError("getFile", "مسیر فایل در پاسخ بله وجود ندارد.")
        try:
            response = requests.get(
                f"{BALE_API_BASE}/file/bot{self.token}/{file_path}",
                timeout=self.timeout,
            )
            response.raise_for_status()
            return response.content, file_path
        except requests.RequestException as exc:
            raise BaleAPIError("getFile", f"دانلود فایل ناموفق بود: {exc.__class__.__name__}") from None

    def set_profile_photo(self, image_bytes, filename="profile.jpg"):
        photo = {"type": "static", "photo": "attach://avatar"}
        return self.call(
            "setMyProfilePhoto",
            {"photo": json.dumps(photo, ensure_ascii=False)},
            files={"avatar": (filename, image_bytes, "application/octet-stream")},
        )

    def send_sticker_upload(self, chat_id, sticker_bytes, filename):
        return self.call(
            "sendSticker",
            {"chat_id": str(chat_id), "sticker": "attach://sticker"},
            files={"sticker": (filename, sticker_bytes, "application/octet-stream")},
        )
