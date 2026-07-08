# bot_vip.py - Bot Telegram VIP (mã hóa thông tin nhạy cảm bằng Base64)
import random, string, time, threading, requests, base64, json, os, traceback
from datetime import datetime
from telebot import TeleBot, apihelper
from telebot.types import (
    ReplyKeyboardMarkup, KeyboardButton, ForceReply,
    InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery,
    InputMediaPhoto
)
from flask import Flask

# ================== Flask keep-alive ==================
flask_app = Flask(__name__)
@flask_app.route('/')
def home(): return 'Bot is alive!'
@flask_app.route('/ping')
def ping(): return 'pong'
def run_flask():
    port = int(os.environ.get('PORT', 5000))
    flask_app.run(host='0.0.0.0', port=port, debug=False, use_reloader=False)

# ================== CONFIG (mã hóa) ==================
# Các giá trị đã được mã hóa Base64 (bạn thay bằng Base64 của thông tin thật)
TOKEN_ENC = "ODg2ODIwMDE0NzpBQUhEamhBNC1zUFp0VVg4UEJEQWVXYWxCbUtvQWhJdG5mTQ=="
ADMIN_ID_ENC = "ODc3MTAzNDQxMA=="
BANK_ACCOUNT_ENC = "eyJhY2NvdW50Tm8iOiAiMTAxMDcyMDExIiwgImFjY291bnROYW1lIjogIk5HVVlFTiBWQU4gR0lBIEhVWSIsICJhY3FJZCI6IDk3MDQyMiwgInRlbXBsYXRlIjogImNvbXBhY3QifQ=="
HISTORY_API_ENC = "aHR0cDovLzE2MC4xOTEuMjQzLjExMi9oaXN0b3J5YXBpbWJiYW5rdjIvNDA1OTBhZmQ0ZGRmZjU0NWI4ODIwYWZiZjlkMzYzNDU="

# Giải mã khi chạy
TOKEN = base64.b64decode(TOKEN_ENC).decode()
ADMIN_CHAT_ID = int(base64.b64decode(ADMIN_ID_ENC).decode())
BANK_ACCOUNT = json.loads(base64.b64decode(BANK_ACCOUNT_ENC).decode())
HISTORY_API_URL = base64.b64decode(HISTORY_API_ENC).decode()

DATA_DIR = "data"
USERS_FILE = os.path.join(DATA_DIR, "users.json")
TRANSACTIONS_FILE = os.path.join(DATA_DIR, "transactions.json")
CUSTOM_ACCS_FILE = os.path.join(DATA_DIR, "custom_accounts.json")
RANDOM_ACC_FILE = "accrandom.txt"

os.makedirs(DATA_DIR, exist_ok=True)

# ================== DATABASE (JSON) ==================
db_lock = threading.Lock()

def read_json(filepath):
    if not os.path.exists(filepath):
        return {}
    with open(filepath, "r", encoding="utf-8") as f:
        return json.load(f)

def write_json(filepath, data):
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def get_user(user_id):
    users = read_json(USERS_FILE)
    return users.get(str(user_id))

def create_or_update_user(user_id, username, first_name):
    with db_lock:
        users = read_json(USERS_FILE)
        uid = str(user_id)
        if uid not in users:
            users[uid] = {
                "user_id": user_id,
                "username": username or "",
                "first_name": first_name or "",
                "balance": 0,
                "tool_purchased": False
            }
        else:
            users[uid]["username"] = username or users[uid]["username"]
            users[uid]["first_name"] = first_name or users[uid]["first_name"]
        write_json(USERS_FILE, users)

def update_balance(user_id, amount):
    with db_lock:
        users = read_json(USERS_FILE)
        uid = str(user_id)
        if uid not in users:
            return None
        users[uid]["balance"] += amount
        write_json(USERS_FILE, users)
        return users[uid]["balance"]

def get_balance(user_id):
    user = get_user(user_id)
    return user["balance"] if user else 0

def purchase_tool(user_id):
    with db_lock:
        users = read_json(USERS_FILE)
        uid = str(user_id)
        if uid not in users:
            return False
        users[uid]["tool_purchased"] = True
        write_json(USERS_FILE, users)
        return True

def has_purchased_tool(user_id):
    user = get_user(user_id)
    return user["tool_purchased"] if user else False

def add_transaction(user_id, amount, tx_code, transaction_date, raw_json, note=None):
    with db_lock:
        transactions = read_json(TRANSACTIONS_FILE)
        tx_id = str(int(time.time() * 1000))[-8:]
        transactions[tx_id] = {
            "id": tx_id,
            "user_id": user_id,
            "amount": amount,
            "tx_code": tx_code,
            "transaction_date": transaction_date,
            "raw_json": raw_json,
            "note": note,
            "created_at": datetime.now().isoformat()
        }
        write_json(TRANSACTIONS_FILE, transactions)

def get_user_transactions(user_id, limit=10):
    transactions = read_json(TRANSACTIONS_FILE)
    user_txs = [tx for tx in transactions.values() if tx["user_id"] == user_id]
    user_txs.sort(key=lambda x: x["created_at"], reverse=True)
    return user_txs[:limit]

def get_total_stats():
    transactions = read_json(TRANSACTIONS_FILE)
    depositors = set()
    total_revenue = 0
    for tx in transactions.values():
        if tx["amount"] > 0:
            depositors.add(tx["user_id"])
            total_revenue += tx["amount"]
    return len(depositors), total_revenue

def get_random_account():
    if not os.path.exists(RANDOM_ACC_FILE):
        return None, None
    with open(RANDOM_ACC_FILE, "r", encoding="utf-8") as f:
        lines = [line.strip() for line in f if line.strip() and '|' in line]
    if not lines:
        return None, None
    chosen = random.choice(lines)
    lines.remove(chosen)
    with open(RANDOM_ACC_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    parts = chosen.split('|', 1)
    return parts[0].strip(), parts[1].strip()

def add_custom_account(username, password, price, photo_ids):
    with db_lock:
        accs = read_json(CUSTOM_ACCS_FILE)
        existing_ids = [int(k.replace("ACC", "")) for k in accs.keys()]
        new_id = max(existing_ids) + 1 if existing_ids else 1
        code = f"ACC{new_id:04d}"
        accs[code] = {
            "code": code,
            "username": username,
            "password": password,
            "price": price,
            "photos": photo_ids,
            "sold": False,
            "created_at": datetime.now().isoformat()
        }
        write_json(CUSTOM_ACCS_FILE, accs)
        return code

def get_available_custom_accounts():
    accs = read_json(CUSTOM_ACCS_FILE)
    return [{"code": a["code"], "username": a["username"], "price": a["price"]}
            for a in accs.values() if not a["sold"]]

def get_custom_account_by_code(code):
    accs = read_json(CUSTOM_ACCS_FILE)
    return accs.get(code)

def mark_custom_sold(code):
    with db_lock:
        accs = read_json(CUSTOM_ACCS_FILE)
        if code in accs and not accs[code]["sold"]:
            accs[code]["sold"] = True
            write_json(CUSTOM_ACCS_FILE, accs)
            return True
    return False

# ================== VIETQR & PAYMENT ==================
def generate_tx_code():
    return "BOT HDX " + ''.join(random.choices(string.ascii_uppercase, k=8))

def create_vietqr(amount, description):
    url = "https://api.vietqr.io/v2/generate"
    payload = {**BANK_ACCOUNT, "amount": amount, "addInfo": description}
    try:
        resp = requests.post(url, json=payload, timeout=10)
        data = resp.json()
        qr_base64 = data.get("data", {}).get("qrDataURL", "")
        if qr_base64.startswith("data:image/png;base64,"):
            return qr_base64.replace("data:image/png;base64,", "")
    except Exception as e:
        print(f"QR error: {e}")
    return None

def find_transaction(amount, tx_code):
    try:
        resp = requests.get(HISTORY_API_URL, timeout=10)
        data = resp.json()
        if data.get("status") != "success":
            return None
        for tx in data.get("transactions", []):
            if tx.get("type") == "IN" and int(tx.get("amount", 0)) == amount and tx_code in tx.get("description", ""):
                return tx
        return None
    except Exception as e:
        print(f"Find tx error: {e}")
        return None

pending_txs = {}
tx_lock = threading.Lock()

def process_payment_success(user_id, tx):
    with tx_lock:
        if user_id not in pending_txs:
            return
        info = pending_txs.pop(user_id)
    amount = info["amount"]
    tx_code = info["code"]
    chat_id = info["chat_id"]
    message_id = info.get("message_id")

    new_balance = update_balance(user_id, amount)
    if new_balance is None:
        bot.send_message(chat_id, "❌ Lỗi cập nhật số dư. Vui lòng liên hệ admin.")
        return

    transaction_date = tx.get("transactionDate", "")
    raw_json = json.dumps(tx, ensure_ascii=False, indent=2)
    add_transaction(user_id, amount, tx_code, transaction_date, raw_json, note="Nạp tiền")

    success_msg = (
        "✅ <b>NẠP TIỀN THÀNH CÔNG!</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        f"💰 Số tiền: <b>{amount:,} VND</b>\n"
        f"🧾 Mã GD: <code>{tx_code}</code>\n"
        f"🕒 Thời gian: {transaction_date}\n"
        f"💳 Số dư hiện tại: <b>{new_balance:,} VND</b>\n\n"
        "🎉 Cảm ơn bạn đã sử dụng dịch vụ VIP!"
    )
    bot.send_message(chat_id, success_msg, reply_markup=get_main_keyboard(user_id))

    if message_id:
        try:
            bot.delete_message(chat_id, message_id)
        except:
            pass
    notify_admin(user_id, amount, tx_code, raw_json)

def monitor_payment(user_id, chat_id, tx_code, amount):
    guidance = (
        "💳 <b>THANH TOÁN CHUYỂN KHOẢN</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        f"🔹 Số tiền: <b>{amount:,} VND</b>\n"
        f"🔹 Nội dung CK: <code>{tx_code}</code>\n\n"
        "📌 <b>Các bước thực hiện:</b>\n"
        "1️⃣ Mở app ngân hàng, quét mã QR bên dưới (hoặc chuyển thủ công).\n"
        "2️⃣ Nhập <b>chính xác</b> số tiền và nội dung như trên.\n"
        "3️⃣ Sau khi chuyển, hệ thống tự động kiểm tra và cộng tiền.\n"
        "   Nếu lâu chưa thấy, bấm nút \"🔄 Kiểm tra lại\".\n\n"
        "⏳ Trạng thái: <b>Đang chờ thanh toán... (5 phút)</b>"
    )

    qr_base64 = create_vietqr(amount, tx_code)
    if qr_base64:
        photo = base64.b64decode(qr_base64)
    else:
        photo = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII=")

    markup = InlineKeyboardMarkup()
    markup.add(
        InlineKeyboardButton("🔄 Kiểm tra lại", callback_data=f"recheck_{user_id}"),
        InlineKeyboardButton("❌ Hủy giao dịch", callback_data=f"cancel_tx_{user_id}")
    )

    msg = bot.send_photo(chat_id, photo, caption=guidance, reply_markup=markup)

    with tx_lock:
        pending_txs[user_id] = {
            "code": tx_code,
            "amount": amount,
            "chat_id": chat_id,
            "message_id": msg.message_id
        }

    deadline = time.time() + 300

    def _check():
        while time.time() < deadline:
            with tx_lock:
                if user_id not in pending_txs:
                    return
            tx = find_transaction(amount, tx_code)
            if tx:
                process_payment_success(user_id, tx)
                return
            time.sleep(2)

        with tx_lock:
            if user_id in pending_txs:
                del pending_txs[user_id]
        try:
            bot.edit_message_caption(
                chat_id=chat_id, message_id=msg.message_id,
                caption="⌛ <b>GIAO DỊCH HẾT HẠN</b>\nVui lòng tạo mới nếu bạn vẫn muốn nạp.",
                parse_mode="HTML"
            )
        except:
            pass

    thread = threading.Thread(target=_check, daemon=True)
    thread.start()

# ================== Khởi tạo bot ==================
bot = TeleBot(TOKEN)

@bot.callback_query_handler(func=lambda call: call.data.startswith("recheck_"))
def handle_recheck(call: CallbackQuery):
    user_id = int(call.data.split("_")[1])
    if call.from_user.id != user_id:
        bot.answer_callback_query(call.id, "❌ Bạn không phải người thực hiện.", show_alert=True)
        return
    with tx_lock:
        info = pending_txs.get(user_id)
    if not info:
        bot.answer_callback_query(call.id, "Giao dịch không còn tồn tại.", show_alert=True)
        return
    tx = find_transaction(info["amount"], info["code"])
    if tx:
        process_payment_success(user_id, tx)
        bot.answer_callback_query(call.id, "✅ Đã tìm thấy giao dịch!")
    else:
        bot.answer_callback_query(call.id, "⏳ Chưa thấy, vui lòng chờ thêm...", show_alert=True)

@bot.callback_query_handler(func=lambda call: call.data.startswith("cancel_tx_"))
def handle_cancel_tx(call: CallbackQuery):
    user_id = int(call.data.split("_")[2])
    if call.from_user.id != user_id:
        bot.answer_callback_query(call.id, "❌ Không phải giao dịch của bạn.", show_alert=True)
        return
    with tx_lock:
        if user_id in pending_txs:
            del pending_txs[user_id]
            bot.edit_message_caption(chat_id=call.message.chat.id, message_id=call.message.message_id,
                                     caption="❌ Giao dịch đã bị hủy.")
            bot.answer_callback_query(call.id, "Đã hủy.")
        else:
            bot.answer_callback_query(call.id, "Không có giao dịch đang chờ.")

def notify_admin(user_id, amount, tx_code, raw_json):
    try:
        user = get_user(user_id)
        username = f"@{user['username']}" if user and user.get("username") else f"ID: {user_id}"
        total_users, total_revenue = get_total_stats()
        msg = (
            "🌟 <b>#ĐƠN_NẠP_MỚI</b> 🌟\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            f"👤 Người nạp: {username}\n"
            f"💵 Số tiền: <b>{amount:,} VND</b>\n"
            f"🧾 Mã GD: <code>{tx_code}</code>\n\n"
            f"<pre>{raw_json}</pre>\n\n"
            "📊 <b>THỐNG KÊ HỆ THỐNG</b>\n"
            f"👥 Tổng người nạp: <b>{total_users}</b>\n"
            f"💰 Tổng doanh thu: <b>{total_revenue:,} VND</b>\n\n"
            "🤖 Bot VIP @DichVuGamingHDX_Bot"
        )
        bot.send_message(ADMIN_CHAT_ID, msg)
    except Exception as e:
        print(f"Notify admin error: {e}")

# ================== KEYBOARDS ==================
def get_main_keyboard(user_id):
    has_tool = has_purchased_tool(user_id)
    tool_text = "🧠 Dùng Tool Tài Xỉu" if has_tool else "🧠 Mua Tool Tài Xỉu (80K)"
    markup = ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add(
        KeyboardButton("💵 Nạp Tiền"),
        KeyboardButton("🎮 Mua Acc Liên Quân"),
        KeyboardButton(tool_text),
        KeyboardButton("👤 Tài Khoản Của Tôi"),
        KeyboardButton("📋 Lịch Sử Giao Dịch"),
        KeyboardButton("📞 Liên Hệ Admin VIP")
    )
    return markup

def buy_acc_keyboard():
    markup = ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add(
        KeyboardButton("🎲 Mua Acc Random (3K)"),
        KeyboardButton("🎯 Mua Acc Tự Chọn"),
        KeyboardButton("🔙 Quay Lại")
    )
    return markup

# ================== HANDLERS ==================
@bot.message_handler(commands=["start"])
def start(message):
    create_or_update_user(message.from_user.id, message.from_user.username, message.from_user.first_name)
    bot.send_message(
        message.chat.id,
        "💎 <b>CHÀO MỪNG ĐẾN VỚI SHOP TOOL & ACC VIP</b> 💎\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"👑 Xin chào <b>{message.from_user.first_name}</b>!\n\n"
        "🔥 <b>DỊCH VỤ CAO CẤP</b>\n"
        "   🧠 Tool MD5 Dự Đoán Tài Xỉu (80K/trọn đời)\n"
        "   🎮 Acc Liên Quân (Random 3K / Tự Chọn)\n\n"
        "✨ <b>CAM KẾT VÀNG</b>\n"
        "   ⭐ Uy tín – Bảo hành dài hạn\n"
        "   ⭐ Hỗ trợ 24/7 nhanh chóng\n"
        "   ⭐ Giá luôn tốt nhất thị trường\n\n"
        "👇 Chọn chức năng bên dưới để bắt đầu trải nghiệm VIP!",
        reply_markup=get_main_keyboard(message.from_user.id)
    )

@bot.message_handler(func=lambda msg: msg.text == "💵 Nạp Tiền")
def ask_amount(message):
    with tx_lock:
        if message.from_user.id in pending_txs:
            bot.send_message(message.chat.id, "⚠️ Bạn đang có giao dịch đang chờ xử lý. Vui lòng đợi hoặc hủy giao dịch cũ.")
            return

    msg = bot.send_message(
        message.chat.id,
        "💵 <b>NHẬP SỐ TIỀN CẦN NẠP</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        "Vui lòng nhập số tiền (tối thiểu <b>2.000 VND</b>):",
        reply_markup=ForceReply(selective=False)
    )
    bot.register_next_step_handler(msg, process_amount)

def process_amount(message):
    try:
        amount = int(message.text.strip())
        if amount < 2000:
            raise ValueError
    except ValueError:
        bot.send_message(message.chat.id, "❌ Số tiền không hợp lệ. Tối thiểu <b>2.000 VND</b>.", reply_markup=get_main_keyboard(message.from_user.id))
        return

    tx_code = generate_tx_code()
    monitor_payment(message.from_user.id, message.chat.id, tx_code, amount)

@bot.message_handler(func=lambda msg: msg.text == "👤 Tài Khoản Của Tôi")
def account_info(message):
    user_id = message.from_user.id
    user = get_user(user_id)
    if not user:
        create_or_update_user(user_id, message.from_user.username, message.from_user.first_name)
        balance = 0
        tool = False
    else:
        balance = user["balance"]
        tool = user["tool_purchased"]
    bot.send_message(
        message.chat.id,
        "👤 <b>THÔNG TIN TÀI KHOẢN VIP</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        f"🆔 ID: <code>{user_id}</code>\n"
        f"📛 Tên: <b>{message.from_user.first_name}</b>\n"
        f"💰 Số dư: <b>{balance:,} VND</b>\n"
        f"🧠 Tool Tài Xỉu: {'✅ Đã mua' if tool else '❌ Chưa mua'}\n\n"
        "💎 Nâng cấp ngay để thành VIP!",
        reply_markup=get_main_keyboard(user_id)
    )

@bot.message_handler(func=lambda msg: msg.text == "📋 Lịch Sử Giao Dịch")
def transaction_history(message):
    txs = get_user_transactions(message.from_user.id, 5)
    if not txs:
        bot.send_message(message.chat.id, "📋 Bạn chưa có giao dịch nào.")
        return
    text = "📋 <b>LỊCH SỬ GIAO DỊCH GẦN ĐÂY</b>\n" + "━"*30 + "\n"
    for tx in txs:
        amount = tx["amount"]
        tx_code = tx["tx_code"]
        tx_date = tx["transaction_date"]
        note = tx.get("note")
        sign = "+" if amount > 0 else ""
        text += f"🔸 {sign}{amount:,}đ - <code>{tx_code}</code>\n"
        if note:
            text += f"   📌 {note}\n"
        text += f"   🕒 {tx_date}\n\n"
    bot.send_message(message.chat.id, text, reply_markup=get_main_keyboard(message.from_user.id))

@bot.message_handler(func=lambda msg: msg.text == "🎮 Mua Acc Liên Quân")
def buy_acc_menu(message):
    bot.send_message(
        message.chat.id,
        "🎮 <b>ACC LIÊN QUÂN MOBILE</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        "🎲 <b>Random</b> - Giá chỉ <b>3.000 VND</b>\n"
        "🎯 <b>Tự chọn</b> - Xem danh sách & chọn acc yêu thích",
        reply_markup=buy_acc_keyboard()
    )

@bot.message_handler(func=lambda msg: msg.text == "🎲 Mua Acc Random (3K)")
def buy_random_acc(message):
    user_id = message.from_user.id
    balance = get_balance(user_id)
    if balance < 3000:
        bot.send_message(
            message.chat.id,
            "⚠️ <b>SỐ DƯ KHÔNG ĐỦ</b>\n"
            f"Hiện tại: <b>{balance:,} VND</b> - Cần ít nhất 3.000 VND.\n👉 Nạp thêm tiền nhé!",
            reply_markup=buy_acc_keyboard()
        )
        return
    username, password = get_random_account()
    if not username:
        bot.send_message(message.chat.id, "😢 Shop đã hết acc random, quay lại sau nhé!", reply_markup=buy_acc_keyboard())
        return
    update_balance(user_id, -3000)
    tx_code = "ACC" + ''.join(random.choices(string.digits, k=8))
    transaction_date = datetime.now().strftime("%d/%m/%Y %H:%M:%S")
    add_transaction(user_id, -3000, tx_code, transaction_date, "{}", note=f"Mua acc random: {username}")

    bot.send_message(
        message.chat.id,
        "🎉 <b>MUA ACC RANDOM THÀNH CÔNG</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        f"👤 Tài khoản: <code>{username}</code>\n"
        f"🔒 Mật khẩu: <code>{password}</code>\n\n"
        "📌 <b>LƯU Ý:</b> Quay clip đăng nhập để bảo hành 1-1.\n"
        "🆘 Liên hệ Admin: @HuyDaiXuVN",
        reply_markup=buy_acc_keyboard()
    )

@bot.message_handler(func=lambda msg: msg.text == "🎯 Mua Acc Tự Chọn")
def list_custom_accs(message):
    accs = get_available_custom_accounts()
    if not accs:
        bot.send_message(message.chat.id, "🎯 Hiện chưa có acc tự chọn nào.", reply_markup=buy_acc_keyboard())
        return
    markup = InlineKeyboardMarkup()
    for acc in accs:
        code = acc["code"]
        username = acc["username"]
        price = acc["price"]
        markup.add(InlineKeyboardButton(f"{code} - {username} ({price:,}đ)", callback_data=f"buy_custom_{code}"))
    bot.send_message(
        message.chat.id,
        "🎯 <b>DANH SÁCH ACC TỰ CHỌN</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        "Chọn acc bạn muốn:",
        reply_markup=markup
    )

@bot.callback_query_handler(func=lambda call: call.data.startswith("buy_custom_"))
def handle_buy_custom(call: CallbackQuery):
    code = call.data.split("_")[2]
    user_id = call.from_user.id

    acc = get_custom_account_by_code(code)
    if not acc or acc["sold"]:
        bot.answer_callback_query(call.id, "Acc không tồn tại hoặc đã bán.", show_alert=True)
        return
    balance = get_balance(user_id)
    if balance < acc["price"]:
        bot.answer_callback_query(call.id, f"Số dư không đủ! Cần {acc['price']:,} VND.", show_alert=True)
        return

    update_balance(user_id, -acc["price"])
    mark_custom_sold(code)
    tx_code = "BUY" + code
    transaction_date = datetime.now().strftime("%d/%m/%Y %H:%M:%S")
    add_transaction(user_id, -acc["price"], tx_code, transaction_date, "{}", note=f"Mua acc tự chọn {code}: {acc['username']}")

    bot.send_message(
        call.message.chat.id,
        "🎉 <b>MUA ACC TỰ CHỌN THÀNH CÔNG</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        f"👤 Tài khoản: <code>{acc['username']}</code>\n"
        f"🔒 Mật khẩu: <code>{acc['password']}</code>\n"
        f"💰 Giá: {acc['price']:,} VND\n\n"
        "📸 Ảnh acc sẽ được gửi bên dưới.\n"
        "📹 Quay clip để bảo hành.\n"
        "🆘 Admin: @HuyDaiXuVN"
    )

    if acc["photos"]:
        media = [InputMediaPhoto(photo_id) for photo_id in acc["photos"]]
        if len(media) == 1:
            bot.send_photo(call.message.chat.id, acc["photos"][0])
        else:
            bot.send_media_group(call.message.chat.id, media)

    bot.answer_callback_query(call.id, "Mua acc thành công!")
    bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=None)

@bot.message_handler(func=lambda msg: msg.text == "🔙 Quay Lại")
def go_back(message):
    bot.send_message(message.chat.id, "🔙 Đã quay lại menu chính.", reply_markup=get_main_keyboard(message.from_user.id))

# ================== TOOL TÀI XỈU ==================
tool_waiting = {}

@bot.message_handler(func=lambda msg: msg.text == "🧠 Mua Tool Tài Xỉu (80K)")
def buy_tool(message):
    user_id = message.from_user.id
    if has_purchased_tool(user_id):
        bot.send_message(message.chat.id, "Bạn đã mua tool, sử dụng nút <b>Dùng Tool Tài Xỉu</b>.", reply_markup=get_main_keyboard(user_id))
        return
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("✅ Xác nhận mua", callback_data="confirm_buy_tool"))
    markup.add(InlineKeyboardButton("❌ Hủy bỏ", callback_data="cancel_buy_tool"))
    bot.send_message(
        message.chat.id,
        "🧠 <b>MUA TOOL DỰ ĐOÁN TÀI XỈU</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        "🔹 Giá: <b>80.000 VND</b> (VĨNH VIỄN)\n"
        "🔹 Giải mã MD5/SHA256 siêu tốc\n"
        "🔹 Dự đoán chính xác dựa trên bit cuối\n\n"
        "Bạn có chắc muốn sở hữu?",
        reply_markup=markup
    )

@bot.callback_query_handler(func=lambda call: call.data == "confirm_buy_tool")
def confirm_buy_tool(call: CallbackQuery):
    user_id = call.from_user.id
    if has_purchased_tool(user_id):
        bot.answer_callback_query(call.id, "Bạn đã mua tool rồi!")
        return
    balance = get_balance(user_id)
    if balance < 80000:
        bot.answer_callback_query(call.id, f"Số dư không đủ! Cần 80.000 VND.", show_alert=True)
        return
    update_balance(user_id, -80000)
    purchase_tool(user_id)
    tx_code = "TOOL" + ''.join(random.choices(string.digits, k=8))
    transaction_date = datetime.now().strftime("%d/%m/%Y %H:%M:%S")
    add_transaction(user_id, -80000, tx_code, transaction_date, "{}", note="Mua Tool Tài Xỉu vĩnh viễn")

    bot.edit_message_text(
        chat_id=call.message.chat.id, message_id=call.message.message_id,
        text="✅ <b>CHÚC MỪNG BẠN ĐÃ SỞ HỮU TOOL VIP!</b>\n👉 Hãy dùng nút <b>Dùng Tool Tài Xỉu</b> để trải nghiệm.",
        parse_mode="HTML"
    )
    bot.send_message(call.message.chat.id, "🎉 Bàn phím đã cập nhật.", reply_markup=get_main_keyboard(user_id))
    bot.answer_callback_query(call.id, "Mua thành công!")

@bot.callback_query_handler(func=lambda call: call.data == "cancel_buy_tool")
def cancel_buy_tool(call: CallbackQuery):
    bot.edit_message_text(chat_id=call.message.chat.id, message_id=call.message.message_id, text="❌ Đã hủy giao dịch.")

@bot.message_handler(func=lambda msg: msg.text == "🧠 Dùng Tool Tài Xỉu")
def use_tool(message):
    user_id = message.from_user.id
    if not has_purchased_tool(user_id):
        bot.send_message(message.chat.id, "Bạn chưa mua tool! Vui lòng mua trước.", reply_markup=get_main_keyboard(user_id))
        return
    tool_waiting[user_id] = True
    msg = bot.send_message(
        message.chat.id,
        "🔮 <b>DỰ ĐOÁN TÀI XỈU</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        "📩 Gửi mã <b>MD5</b> hoặc <b>SHA256</b> để nhận kết quả.",
        reply_markup=ForceReply(selective=False)
    )
    bot.register_next_step_handler(msg, process_hash)

def process_hash(message):
    user_id = message.from_user.id
    if user_id not in tool_waiting:
        return
    del tool_waiting[user_id]
    hash_value = message.text.strip()
    if not hash_value:
        return
    last_char = hash_value[-1]
    char_code = ord(last_char)
    prediction = "XỈU 🟢" if char_code % 2 == 0 else "TÀI 🔴"
    bot.send_message(
        message.chat.id,
        "🔮 <b>KẾT QUẢ DỰ ĐOÁN</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        f"🔹 Mã hash: <code>{hash_value}</code>\n"
        f"🔹 Bit cuối: <b>{char_code} ({char_code:08b})</b>\n"
        f"🎯 Dự đoán: <b>{prediction}</b>\n\n"
        "💡 Thuật toán VIP phân tích bit cuối của hash.",
        reply_markup=get_main_keyboard(user_id)
    )

@bot.message_handler(func=lambda msg: msg.text == "📞 Liên Hệ Admin VIP")
def contact_admin(message):
    bot.send_message(
        message.chat.id,
        "📞 <b>LIÊN HỆ ADMIN</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        "👉 Admin: <b>@HuyDaiXuVN</b>\n"
        "💬 Hỗ trợ nhiệt tình 24/7.",
        reply_markup=get_main_keyboard(message.from_user.id)
    )

# ================== ADMIN COMMANDS ==================
waiting_for_photos = {}
album_collector = {}

@bot.message_handler(commands=["addacc"])
def addacc_cmd(message):
    if message.from_user.id != ADMIN_CHAT_ID:
        bot.reply_to(message, "⛔ Bạn không có quyền.")
        return
    parts = message.text.split()
    if len(parts) < 3:
        bot.reply_to(message, "⚠️ Cú pháp: /addacc <tài khoản> <mật khẩu> [giá]")
        return
    username = parts[1]
    password = parts[2]
    price = 50000
    if len(parts) >= 4:
        try:
            price = int(parts[3])
            if price <= 0:
                raise ValueError
        except ValueError:
            bot.reply_to(message, "❌ Giá phải là số dương.")
            return
    waiting_for_photos[message.from_user.id] = {
        "username": username,
        "password": password,
        "price": price
    }
    bot.reply_to(message, "📸 Hãy gửi ảnh của acc (có thể gửi nhiều ảnh trong cùng 1 album).")

@bot.message_handler(content_types=['photo'])
def handle_photos(message):
    user_id = message.from_user.id
    if user_id not in waiting_for_photos:
        return

    media_group_id = message.media_group_id
    file_id = message.photo[-1].file_id

    if media_group_id:
        if media_group_id not in album_collector:
            album_collector[media_group_id] = {
                "photos": [],
                "chat_id": message.chat.id,
                "user_id": user_id,
                "timer": None
            }
        album = album_collector[media_group_id]
        album["photos"].append(file_id)
        if album["timer"]:
            album["timer"].cancel()
        album["timer"] = threading.Timer(1.5, lambda: finalize_album(media_group_id))
        album["timer"].start()
    else:
        process_addacc_photos(user_id, [file_id], message.chat.id)

def finalize_album(media_group_id):
    album = album_collector.pop(media_group_id, None)
    if not album:
        return
    process_addacc_photos(album["user_id"], album["photos"], album["chat_id"])

def process_addacc_photos(user_id, photo_ids, chat_id):
    info = waiting_for_photos.pop(user_id, None)
    if not info:
        return

    code = add_custom_account(info["username"], info["password"], info["price"], photo_ids)
    if code:
        bot.send_message(chat_id, f"✅ Đã thêm acc tự chọn\n👤 TK: <code>{info['username']}</code>\n💲 Giá: {info['price']:,} VND\n🆔 Mã: <b>{code}</b> - Ảnh: {len(photo_ids)}")
    else:
        bot.send_message(chat_id, "❌ Lỗi khi thêm acc.")

@bot.message_handler(commands=["lenhadmin"])
def lenhadmin_cmd(message):
    if message.from_user.id != ADMIN_CHAT_ID:
        bot.reply_to(message, "⛔ Bạn không có quyền.")
        return
    text = (
        "🔑 <b>DANH SÁCH LỆNH ADMIN</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        "📌 /addacc &lt;tk&gt; &lt;mk&gt; [giá] - Thêm acc tự chọn kèm ảnh\n"
        "📌 /addmoney &lt;user_id&gt; &lt;số tiền&gt; - Cộng tiền cho user\n"
        "📌 /stats - Xem thống kê hệ thống\n"
        "📌 /lenhadmin - Xem danh sách lệnh này\n\n"
        "💡 Gửi ảnh sau lệnh /addacc để hoàn tất."
    )
    bot.reply_to(message, text)

@bot.message_handler(commands=["addmoney"])
def addmoney_cmd(message):
    if message.from_user.id != ADMIN_CHAT_ID:
        bot.reply_to(message, "⛔ Bạn không có quyền.")
        return
    parts = message.text.split()
    if len(parts) < 3:
        bot.reply_to(message, "⚠️ Cú pháp: /addmoney <user_id> <số tiền>")
        return
    try:
        user_id = int(parts[1])
        amount = int(parts[2])
    except ValueError:
        bot.reply_to(message, "❌ ID và số tiền phải là số.")
        return
    if amount <= 0:
        bot.reply_to(message, "❌ Số tiền phải dương.")
        return
    user = get_user(user_id)
    if not user:
        bot.reply_to(message, "❌ User không tồn tại.")
        return
    new_balance = update_balance(user_id, amount)
    if new_balance is None:
        bot.reply_to(message, "❌ Lỗi cập nhật số dư.")
        return
    tx_code = "ADMIN" + ''.join(random.choices(string.digits, k=6))
    transaction_date = datetime.now().strftime("%d/%m/%Y %H:%M:%S")
    add_transaction(user_id, amount, tx_code, transaction_date, "{}", note=f"Admin thêm tiền: +{amount:,} VND")
    bot.reply_to(message, f"✅ Đã cộng {amount:,} VND cho user <code>{user_id}</code>\n💰 Số dư mới: <b>{new_balance:,} VND</b>")

@bot.message_handler(commands=["stats"])
def stats_cmd(message):
    if message.from_user.id != ADMIN_CHAT_ID:
        bot.reply_to(message, "⛔ Bạn không có quyền.")
        return
    total_users, total_revenue = get_total_stats()
    bot.reply_to(message, f"📊 <b>THỐNG KÊ</b>\n👥 Người nạp: {total_users}\n💰 Doanh thu: {total_revenue:,} VND")

# ================== KHỞI ĐỘNG ==================
if __name__ == "__main__":
    threading.Thread(target=run_flask, daemon=True).start()
    print("🌐 Flask keep-alive running on port", os.environ.get('PORT', 5000))
    print("💎 Bot VIP local JSON đã sẵn sàng!")
    while True:
        try:
            bot.infinity_polling(interval=0, timeout=3, long_polling_timeout=5)
        except Exception as e:
            print(f"Polling error: {e}")
            traceback.print_exc()
            time.sleep(5)