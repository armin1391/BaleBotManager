"""BaleBotManager - پنل خصوصی مدیریت بازوهای بله."""
import logging
import time
from pathlib import Path

from bale_api import BaleAPI, BaleAPIError
from config import ADMIN_ID, BOT_TOKEN, DATA_DIR
import storage

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
log = logging.getLogger("BaleBotManager")
manager = BaleAPI(BOT_TOKEN)
SKIP = "/skip"

MAIN_KEYBOARD = {
    "keyboard": [[{"text": "بازو ها"}], [{"text": "افزودن بازوی جدید"}]],
    "resize_keyboard": True,
}
BACK_KEYBOARD = {
    "keyboard": [[{"text": "بازگشت به منوی اصلی"}]],
    "resize_keyboard": True,
}


def send(chat_id, text, keyboard=BACK_KEYBOARD):
    try:
        manager.send_message(chat_id, text, keyboard)
    except BaleAPIError as exc:
        log.warning("ارسال پیام ناموفق بود: %s", exc.description)


def set_state(user_id, state, payload=None):
    storage.save_state(user_id, state, payload or {})


def main_menu(chat_id, message="سلام! به پنل مدیریت بازوها خوش آمدی."):
    _, old_payload = storage.get_state(chat_id)
    pending_photo = old_payload.get("photo_path")
    if pending_photo:
        try:
            Path(pending_photo).unlink(missing_ok=True)
        except OSError:
            log.warning("پاک‌سازی عکس موقت ناموفق بود.")
    storage.clear_state(chat_id)
    send(chat_id, message, MAIN_KEYBOARD)


def managed_bots_menu(chat_id):
    bots = storage.list_bots()
    if not bots:
        send(chat_id, "هنوز بازویی ثبت نکرده‌ای.", MAIN_KEYBOARD)
        return
    rows = [[{"text": f"{b['name']} | {b['bot_id']}"}] for b in bots]
    rows.append([{"text": "بازگشت به منوی اصلی"}])
    send(chat_id, "بازوی موردنظر را انتخاب کن:", {"keyboard": rows, "resize_keyboard": True})


def bot_menu(chat_id, bot):
    set_state(chat_id, "selected", {"bot_id": bot["bot_id"]})
    keyboard = {
        "keyboard": [
            [{"text": "تغییر نام"}, {"text": "مشاهده نام"}],
            [{"text": "تغییر پیام خوش‌آمد"}, {"text": "مشاهده پیام خوش‌آمد"}],
            [{"text": "تغییر توضیحات کوتاه"}, {"text": "مشاهده توضیحات کوتاه"}],
            [{"text": "تغییر عکس پروفایل"}, {"text": "حذف عکس پروفایل"}],
            [{"text": "تنظیمات عضویت و تاپیک‌ها"}],
            [{"text": "ارسال استیکر"}, {"text": "حذف بازو"}],
            [{"text": "بازو ها"}, {"text": "بازگشت به منوی اصلی"}],
        ],
        "resize_keyboard": True,
    }
    send(chat_id, f"مدیریت بازو: {bot['name']}\nشناسه: {bot['bot_id']}", keyboard)


def get_selected(chat_id, payload=None):
    if payload is None:
        _, payload = storage.get_state(chat_id)
    bot_id = payload.get("bot_id")
    return storage.get_bot(bot_id) if bot_id else None


def start_add(chat_id):
    set_state(chat_id, "add_token", {})
    send(chat_id, "توکن بازوی موردنظر را بفرست.", BACK_KEYBOARD)


def finish_add(chat_id, payload):
    token = payload["token"]
    api = BaleAPI(token)
    me = api.get_me()
    bot_id = int(me["id"])
    username = me.get("username", "")
    name = payload["name"]
    results = []

    operations = [
        ("تغییر نام", lambda: api.call("setMyName", {"name": name})),
        ("توضیحات کوتاه", lambda: api.call("setMyShortDescription", {"short_description": payload["short_description"]})),
        ("پیام خوش‌آمد", lambda: api.call("setMyDescription", {"description": payload["welcome"]})),
    ]
    if payload.get("photo_path"):
        operations.append(("عکس پروفایل", lambda: api.set_profile_photo(
            Path(payload["photo_path"]).read_bytes(), Path(payload["photo_path"]).name
        )))
    for label, operation in operations:
        try:
            operation()
            results.append(f"✅ {label}")
        except (BaleAPIError, OSError) as exc:
            reason = exc.description if isinstance(exc, BaleAPIError) else "فایل عکس پیدا نشد"
            results.append(f"❌ {label}: {reason}")

    storage.add_bot(bot_id, name, username, token)
    photo_value = payload.get("photo_path")
    if photo_value:
        photo_path = Path(photo_value)
        if photo_path.is_file():
            photo_path.unlink(missing_ok=True)

    handle = f"@{username}" if username else "ندارد"
    text = (
        "ثبت بازو انجام شد.\n\n"
        f"نام درخواستی: {name}\nشناسه: {bot_id}\nنام کاربری: {handle}\n\n"
        "نتیجه اعمال مشخصات:\n" + "\n".join(results)
    )
    main_menu(chat_id, text)


def process_photo(chat_id, message, state, payload):
    # بله ممکن است تصویر را به شکل Photo یا Document ارسال کند.
    photos = message.get("photo") or []
    document = message.get("document") or {}
    if photos:
        photo = max(photos, key=lambda item: item.get("file_size", 0))
        file_id = photo.get("file_id")
        fallback_name = "profile.jpg"
    elif document:
        fallback_name = document.get("file_name") or "profile.jpg"
        mime_type = (document.get("mime_type") or "").lower()
        image_suffixes = (".jpg", ".jpeg", ".png", ".webp")
        if not mime_type.startswith("image/") and Path(fallback_name).suffix.lower() not in image_suffixes:
            send(chat_id, "این فایل تصویر نیست. لطفاً عکس را به صورت Photo یا فایل تصویری بفرست.")
            return
        file_id = document.get("file_id")
    else:
        send(chat_id, "عکس دریافت نشد. تصویر را به صورت Photo یا فایل تصویری بفرست.")
        return

    if not file_id:
        send(chat_id, "شناسه فایل تصویر در پیام وجود ندارد؛ دوباره عکس را ارسال کن.")
        return

    image_bytes, remote_path = manager.get_file_bytes(file_id)
    filename = Path(fallback_name or remote_path).name or "profile.jpg"
    suffix = Path(filename).suffix.lower()
    if suffix not in (".jpg", ".jpeg", ".png", ".webp"):
        filename = "profile.jpg"
    local_path = DATA_DIR / f".pending_{chat_id}_{int(time.time())}_{filename}"
    local_path.write_bytes(image_bytes)

    if state == "add_photo":
        payload["photo_path"] = str(local_path)
        set_state(chat_id, "add_short_description", payload)
        send(chat_id, "✅ عکس دریافت شد. حالا توضیحات بازو را وارد کن (حداکثر ۲۵۵ کاراکتر). برای خالی گذاشتن /skip را بفرست.")
        return

    bot = get_selected(chat_id, payload)
    if not bot:
        local_path.unlink(missing_ok=True)
        main_menu(chat_id, "بازوی انتخاب‌شده پیدا نشد.")
        return
    try:
        BaleAPI(bot["token"]).set_profile_photo(image_bytes, filename)
        send(chat_id, "✅ عکس پروفایل بازو با موفقیت تغییر کرد.")
    except BaleAPIError as exc:
        send(chat_id, f"❌ تغییر عکس انجام نشد: {exc.description}")
    finally:
        local_path.unlink(missing_ok=True)
    bot_menu(chat_id, bot)


def process_sticker(chat_id, message, payload):
    bot = get_selected(chat_id, payload)
    if not bot:
        main_menu(chat_id, "بازوی انتخاب‌شده پیدا نشد.")
        return
    sticker = message.get("sticker")
    document = message.get("document")
    file_id = None
    filename = "sticker.webp"

    if sticker:
        file_id = sticker.get("file_id")
        if sticker.get("is_animated"):
            filename = "sticker.tgs"
        elif sticker.get("is_video"):
            filename = "sticker.webm"
        else:
            filename = "sticker.webp"
    elif document:
        file_id = document.get("file_id")
        filename = document.get("file_name") or "sticker.tgs"

    if not file_id:
        send(chat_id, "یک استیکر یا فایل WEBP/TGS/WEBM بفرست.")
        return

    try:
        data, path = manager.get_file_bytes(file_id)
        if document and Path(filename).suffix.lower() not in (".webp", ".tgs", ".webm", ".png"):
            send(chat_id, "فرمت فایل پشتیبانی‌شده نیست. WEBP، TGS یا WEBM بفرست.")
            return
        BaleAPI(bot["token"]).send_sticker_upload(payload["chat_id"], data, filename)
        send(chat_id, "✅ استیکر به گفتگوی مقصد ارسال شد.")
    except BaleAPIError as exc:
        send(chat_id, f"❌ ارسال استیکر ناموفق بود: {exc.description}")
    bot_menu(chat_id, bot)


def show_settings(chat_id, bot):
    try:
        me = BaleAPI(bot["token"]).get_me()
        def status(key):
            return "فعال ✅" if me.get(key, False) else "غیرفعال ❌"
        text = (
            "تنظیمات فعلی بازو:\n"
            f"اجازه اضافه‌شدن به گروه‌ها: {status('can_join_groups')}\n"
            f"حالت تاپیک در گفتگوی خصوصی: {status('has_topics_enabled')}\n"
            f"اجازه ساخت/حذف تاپیک توسط کاربران: {status('allows_users_to_create_topics')}\n\n"
            "برای تغییر، یکی از گزینه‌ها را بزن:"
        )
    except BaleAPIError as exc:
        text = f"❌ دریافت تنظیمات ناموفق بود: {exc.description}"
    set_state(chat_id, "settings", {"bot_id": bot["bot_id"]})
    keyboard = {
        "keyboard": [
            [{"text": "تغییر اجازه عضویت گروه"}],
            [{"text": "تغییر حالت تاپیک"}],
            [{"text": "تغییر اجازه ساخت تاپیک"}],
            [{"text": "بازگشت به منوی اصلی"}],
        ],
        "resize_keyboard": True,
    }
    send(chat_id, text, keyboard)


def handle_settings(chat_id, text, payload):
    bot = get_selected(chat_id, payload)
    if not bot:
        main_menu(chat_id, "بازوی انتخاب‌شده پیدا نشد.")
        return
    api = BaleAPI(bot["token"])
    try:
        current = api.get_me()
        settings = {
            "can_join_groups": bool(current.get("can_join_groups", False)),
            "has_topics_enabled": bool(current.get("has_topics_enabled", False)),
            "allows_users_to_create_topics": bool(current.get("allows_users_to_create_topics", False)),
        }
        mapping = {
            "تغییر اجازه عضویت گروه": "can_join_groups",
            "تغییر حالت تاپیک": "has_topics_enabled",
            "تغییر اجازه ساخت تاپیک": "allows_users_to_create_topics",
        }
        key = mapping.get(text)
        if not key:
            send(chat_id, "از دکمه‌های تنظیمات استفاده کن.")
            return
        settings[key] = not settings[key]
        api.call("setMySettings", settings)
        send(chat_id, "✅ تنظیمات ذخیره شد.")
    except BaleAPIError as exc:
        send(chat_id, f"❌ تغییر تنظیمات ناموفق بود: {exc.description}")
    show_settings(chat_id, bot)


def handle_text(chat_id, text):
    state, payload = storage.get_state(chat_id)

    if state == "add_photo" and text.strip() == "بعدی":
        payload.pop("photo_path", None)
        set_state(chat_id, "add_short_description", payload)
        send(chat_id, "⏭️ انتخاب عکس رد شد. حالا توضیحات بازو را وارد کن (حداکثر ۲۵۵ کاراکتر). برای خالی گذاشتن /skip را بفرست.")
        return

    if state == "change_photo" and text.strip() == "بعدی":
        bot = get_selected(chat_id, payload)
        if not bot:
            main_menu(chat_id, "بازوی انتخاب‌شده پیدا نشد.")
        else:
            bot_menu(chat_id, bot)
            send(chat_id, "عکس قبلی بدون تغییر باقی ماند.")
        return

    if text == "/start":
        main_menu(chat_id)
        return
    if text == "/myid":
        send(chat_id, f"شناسه عددی شما: {chat_id}", MAIN_KEYBOARD)
        return
    if text in ("/cancel", "بازگشت به منوی اصلی"):
        main_menu(chat_id, "به منوی اصلی برگشتی.")
        return
    if text == "بازو ها":
        managed_bots_menu(chat_id)
        return
    if text == "افزودن بازوی جدید":
        start_add(chat_id)
        return

    if state == "add_token":
        token = text.strip()
        try:
            me = BaleAPI(token).get_me()
            if not me.get("is_bot", True):
                send(chat_id, "این توکن متعلق به بازو نیست. توکن معتبر بله را دوباره بفرست.")
                return
            payload.update({"token": token, "bot_id": int(me["id"]), "username": me.get("username", "")})
            set_state(chat_id, "add_name", payload)
            send(chat_id, "اسم جدید بازو را وارد کن (۱ تا ۶۴ کاراکتر).")
        except BaleAPIError as exc:
            send(chat_id, f"توکن معتبر نیست یا بله آن را نپذیرفت: {exc.description}\nدوباره توکن را بفرست.")
        return

    if state == "add_name":
        name = text.strip()
        if not 1 <= len(name) <= 64:
            send(chat_id, "نام باید بین ۱ تا ۶۴ کاراکتر باشد. دوباره بفرست.")
            return
        payload["name"] = name
        set_state(chat_id, "add_photo", payload)
        send(chat_id, "حالا عکس پروفایل بازو را به صورت تصویر (Photo) بفرست.")
        return

    if state == "add_short_description":
        value = "" if text.strip() == SKIP else text.strip()
        if len(value) > 255:
            send(chat_id, "توضیحات کوتاه حداکثر ۲۵۵ کاراکتر است.")
            return
        payload["short_description"] = value
        set_state(chat_id, "add_welcome", payload)
        send(chat_id, "پیام خوش‌آمد بازو را وارد کن (حداکثر ۵۱۲ کاراکتر؛ برای خالی گذاشتن /skip).")
        return

    if state == "add_welcome":
        value = "" if text.strip() == SKIP else text.strip()
        if len(value) > 512:
            send(chat_id, "پیام خوش‌آمد حداکثر ۵۱۲ کاراکتر است.")
            return
        payload["welcome"] = value
        set_state(chat_id, "add_confirm", payload)
        keyboard = {
            "keyboard": [[{"text": "تأیید نهایی"}], [{"text": "بازگشت به منوی اصلی"}]],
            "resize_keyboard": True,
        }
        send(
            chat_id,
            "اطلاعات آماده اعمال است:\n"
            f"نام: {payload['name']}\n"
            f"توضیحات کوتاه: {payload['short_description'] or 'خالی'}\n"
            f"پیام خوش‌آمد: {payload['welcome'] or 'خالی'}\n\n"
            "برای اعمال تغییرات و ثبت بازو، «تأیید نهایی» را بفرست. برای لغو /cancel را بفرست.",
            keyboard,
        )
        return

    if state == "add_confirm":
        if text != "تأیید نهایی":
            send(chat_id, "برای ثبت، «تأیید نهایی» را بفرست یا /cancel کن.")
            return
        try:
            finish_add(chat_id, payload)
        except BaleAPIError as exc:
            send(chat_id, f"❌ اعتبارسنجی نهایی ناموفق بود: {exc.description}", MAIN_KEYBOARD)
            Path(payload.get("photo_path", "")).unlink(missing_ok=True)
            storage.clear_state(chat_id)
        return

    if state in ("change_name", "change_welcome", "change_short_description"):
        bot = get_selected(chat_id, payload)
        if not bot:
            main_menu(chat_id, "بازوی انتخاب‌شده پیدا نشد.")
            return
        api = BaleAPI(bot["token"])
        try:
            if state == "change_name":
                if not 1 <= len(text) <= 64:
                    send(chat_id, "نام باید بین ۱ تا ۶۴ کاراکتر باشد.")
                    return
                api.call("setMyName", {"name": text})
                storage.update_bot_name(bot["bot_id"], text)
                bot["name"] = text
                send(chat_id, "✅ نام بازو تغییر کرد.")
            elif state == "change_welcome":
                if len(text) > 512:
                    send(chat_id, "پیام خوش‌آمد حداکثر ۵۱۲ کاراکتر است.")
                    return
                api.call("setMyDescription", {"description": "" if text == SKIP else text})
                send(chat_id, "✅ پیام خوش‌آمد تغییر کرد.")
            else:
                if len(text) > 255:
                    send(chat_id, "توضیحات کوتاه حداکثر ۲۵۵ کاراکتر است.")
                    return
                api.call("setMyShortDescription", {"short_description": "" if text == SKIP else text})
                send(chat_id, "✅ توضیحات کوتاه تغییر کرد.")
        except BaleAPIError as exc:
            send(chat_id, f"❌ عملیات ناموفق بود: {exc.description}")
        bot_menu(chat_id, bot)
        return

    if state == "sticker_chat":
        payload["chat_id"] = text.strip()
        set_state(chat_id, "sticker_file", payload)
        send(chat_id, "حالا استیکر ثابت یا متحرک TGS را بفرست.")
        return
    if state == "sticker_file":
        send(chat_id, "لطفاً خود استیکر را به صورت پیام Sticker یا فایل ارسال کن.")
        return
    if state == "delete_confirm":
        bot = get_selected(chat_id, payload)
        if text == "بله، حذف شود" and bot:
            storage.delete_bot(bot["bot_id"])
            main_menu(chat_id, "بازو از فهرست مدیریتی حذف شد؛ خود بازو در بله حذف نمی‌شود.")
        else:
            bot_menu(chat_id, bot) if bot else main_menu(chat_id)
        return
    if state == "settings":
        handle_settings(chat_id, text, payload)
        return

    for item in storage.list_bots():
        if text == f"{item['name']} | {item['bot_id']}":
            bot_menu(chat_id, storage.get_bot(item["bot_id"]))
            return

    bot = get_selected(chat_id, payload)
    if bot:
        api = BaleAPI(bot["token"])
        try:
            if text == "تغییر نام":
                set_state(chat_id, "change_name", payload)
                send(chat_id, "نام جدید را بفرست (۱ تا ۶۴ کاراکتر).")
            elif text == "مشاهده نام":
                result = api.call("getMyName")
                send(chat_id, f"نام فعلی بازو: {result.get('name', 'نامشخص')}")
                bot_menu(chat_id, bot)
            elif text == "تغییر پیام خوش‌آمد":
                set_state(chat_id, "change_welcome", payload)
                send(chat_id, "پیام خوش‌آمد جدید را بفرست؛ برای پاک‌کردن /skip را بفرست.")
            elif text == "مشاهده پیام خوش‌آمد":
                result = api.call("getMyDescription")
                send(chat_id, f"پیام خوش‌آمد فعلی:\n{result.get('description', '') or 'تنظیم نشده'}")
                bot_menu(chat_id, bot)
            elif text == "تغییر توضیحات کوتاه":
                set_state(chat_id, "change_short_description", payload)
                send(chat_id, "توضیحات کوتاه جدید را بفرست؛ برای پاک‌کردن /skip را بفرست.")
            elif text == "مشاهده توضیحات کوتاه":
                result = api.call("getMyShortDescription")
                send(chat_id, f"توضیحات کوتاه فعلی:\n{result.get('short_description', '') or 'تنظیم نشده'}")
                bot_menu(chat_id, bot)
            elif text == "تغییر عکس پروفایل":
                set_state(chat_id, "change_photo", payload)
                send(chat_id, "عکس جدید بازو را به صورت تصویر (Photo) بفرست؛ اگر نمی‌خواهی عکس تغییر کند، کلمه «بعدی» را بفرست.")
            elif text == "حذف عکس پروفایل":
                api.call("removeMyProfilePhoto")
                send(chat_id, "✅ عکس پروفایل حذف شد.")
                bot_menu(chat_id, bot)
            elif text == "تنظیمات عضویت و تاپیک‌ها":
                show_settings(chat_id, bot)
            elif text == "ارسال استیکر":
                set_state(chat_id, "sticker_chat", {"bot_id": bot["bot_id"]})
                send(chat_id, "شناسه گفتگوی مقصد یا آیدی کانال مثل @channel را بفرست.")
            elif text == "حذف بازو":
                set_state(chat_id, "delete_confirm", {"bot_id": bot["bot_id"]})
                send(chat_id, "فقط از فهرست مدیریتی حذف می‌شود، نه از بله. برای تأیید «بله، حذف شود» را بفرست.", {
                    "keyboard": [[{"text": "بله، حذف شود"}], [{"text": "بازگشت به منوی اصلی"}]],
                    "resize_keyboard": True,
                })
        except BaleAPIError as exc:
            send(chat_id, f"❌ عملیات ناموفق بود: {exc.description}")
            bot_menu(chat_id, bot)
        return

    send(chat_id, "از دکمه‌های منو استفاده کن یا /start را بفرست.", MAIN_KEYBOARD)


def handle_update(update):
    message = update.get("message")
    if not message:
        return
    chat = message.get("chat", {})
    sender = message.get("from", {})
    chat_id = chat.get("id")
    user_id = sender.get("id")
    if not chat_id or not user_id or chat.get("type") != "private":
        return

    if int(user_id) != ADMIN_ID:
        if message.get("text") == "/myid":
            send(chat_id, f"شناسه عددی شما: {user_id}", None)
        else:
            send(chat_id, "این بازو خصوصی است و فقط ادمین اجازه استفاده دارد.", None)
        return

    state, payload = storage.get_state(int(user_id))
    if (message.get("photo") or message.get("document")) and state in ("add_photo", "change_photo"):
        try:
            process_photo(int(user_id), message, state, payload)
        except BaleAPIError as exc:
            log.warning("دریافت یا اعمال عکس ناموفق بود: %s", exc.description)
            send(chat_id, f"❌ دریافت یا اعمال عکس ناموفق بود: {exc.description}")
        except Exception:
            log.exception("پردازش تصویر با خطای پیش‌بینی‌نشده روبه‌رو شد.")
            send(chat_id, "❌ پردازش عکس ناموفق بود. لطفاً یک عکس JPG یا PNG دیگر بفرست.")
        return
    if state == "sticker_file" and (message.get("sticker") or message.get("document")):
        try:
            process_sticker(int(user_id), message, payload)
        except Exception:
            log.exception("پردازش استیکر با خطای پیش‌بینی‌نشده روبه‌رو شد.")
            send(chat_id, "❌ پردازش استیکر ناموفق بود. دوباره فایل یا استیکر را ارسال کن.")
        return

    text = message.get("text", "")
    if text:
        try:
            handle_text(int(user_id), text)
        except Exception:
            log.exception("پردازش پیام متنی با خطای پیش‌بینی‌نشده روبه‌رو شد.")
            send(chat_id, "❌ در پردازش درخواست خطایی رخ داد. /start را بفرست و دوباره امتحان کن.")


def main():
    storage.init_db()
    try:
        me = manager.get_me()
        log.info("ربات مدیریت اجرا شد؛ شناسه بازوی مدیر: %s", me.get("id"))
    except BaleAPIError as exc:
        raise SystemExit(f"توکن بازوی مدیریتی معتبر نیست: {exc.description}")

    offset = None
    while True:
        try:
            updates = manager.get_updates(offset=offset, timeout=30)
            for update in updates or []:
                offset = update["update_id"] + 1
                try:
                    handle_update(update)
                except Exception:
                    log.exception("پردازش یک آپدیت با خطا روبه‌رو شد؛ اطلاعات حساس چاپ نشد.")
        except BaleAPIError as exc:
            log.warning("دریافت آپدیت ناموفق بود: %s", exc.description)
            time.sleep(3)
        except KeyboardInterrupt:
            log.info("ربات متوقف شد.")
            break


if __name__ == "__main__":
    main()
