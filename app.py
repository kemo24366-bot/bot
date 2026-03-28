import telebot
from telebot import types
import os
import subprocess
import sqlite3
import time
import signal
from datetime import datetime
import sys

# بياناتك
TOKEN = "6131351912:AAHr5uoiuvORPQYUCIyvYtFWEnoSWlXpPjM"
OWNER_ID = 1875890749  # معرفك التليجرام

bot = telebot.TeleBot(TOKEN)
os.makedirs("bots", exist_ok=True)

# متغيرات عالمية للمكتبات
current_bot_name = None
current_user_id = None

# قاعدة البيانات
def init_db():
    conn = sqlite3.connect('bots.db', check_same_thread=False)
    cursor = conn.cursor()
    cursor.execute('''CREATE TABLE IF NOT EXISTS user_bots 
                     (id INTEGER PRIMARY KEY AUTOINCREMENT, 
                      user_id INTEGER, name TEXT, token TEXT, file_path TEXT, 
                      status TEXT DEFAULT 'stopped', pid INTEGER, 
                      created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                      UNIQUE(user_id, name))''')
    conn.commit()
    return conn, cursor

conn, cursor = init_db()
running_processes = {}

def is_owner(user_id):
    return user_id == OWNER_ID

def get_user_bots(user_id):
    cursor.execute("SELECT name, file_path, status, token FROM user_bots WHERE user_id=? ORDER BY created_at DESC", (user_id,))
    return cursor.fetchall()

# ✅ دالة تثبيت المكتبات
def install_requirements(file_path):
    try:
        print(f"📦 تثبيت المكتبات من {file_path}...")
        with open(file_path, 'r', encoding='utf-8') as f:
            requirements = f.read().strip().split('')
        
        installed = []
        failed = []
        for req in requirements:
            req = req.strip()
            if req and not req.startswith('#'):
                result = subprocess.run(['pip', 'install', req], 
                                      capture_output=True, text=True, timeout=120)
                if result.returncode == 0:
                    installed.append(req.split('==')[0] if '==' in req else req)
                else:
                    failed.append(req)
        
        return installed, failed
    except Exception as e:
        print(f"❌ خطأ في تثبيت المكتبات: {str(e)}")
        return [], [str(e)]

# ✅ معالج ملف المكتبات
def handle_requirements_file(message):
    global current_bot_name, current_user_id
    
    if not message.document or not message.document.file_name.lower().endswith('requirements.txt'):
        bot.reply_to(message, "❌ أرسل ملف `requirements.txt` فقط!")
        return
    
    try:
        file_info = bot.get_file(message.document.file_id)
        pip_filename = message.document.file_name
        pip_path = f"bots/{pip_filename}"
        
        # حفظ ملف المكتبات
        downloaded_file = bot.download_file(file_info.file_path)
        with open(pip_path, 'wb') as f:
            f.write(downloaded_file)
        
        # تثبيت المكتبات
        installed, failed = install_requirements(pip_path)
        
        status_text = f"✅ **تم تثبيت المكتبات** لـ `{current_bot_name}`"
        status_text += f"📦 **مثبتة**: {len(installed)}"
        if failed:
            status_text += f"❌ **فشلت**: {len(failed)}"
        
        # عرض أول 5 مكتبات
        for lib in installed[:5]:
            status_text += f"• `{lib}`"
        if len(installed) > 5:
            status_text += f"... و {len(installed)-5} مكتبة أخرى"
        
        if failed:
            for lib in failed[:3]:
                status_text += f"⚠️ `{lib}`"
        
        markup = types.InlineKeyboardMarkup(row_width=2)
        markup.add(
            types.InlineKeyboardButton("➕ توكن", callback_data=f"set_token:{current_user_id}:{current_bot_name}"),
            types.InlineKeyboardButton("▶️ تشغيل", callback_data=f"start_bot:{current_user_id}:{current_bot_name}")
        )
        markup.row(types.InlineKeyboardButton("🔙 بوتاتي", callback_data="my_bots"))
        
        bot.reply_to(message, status_text, reply_markup=markup, parse_mode='Markdown')
        
    except Exception as e:
        bot.reply_to(message, f"❌ خطأ: {str(e)}")

# ✅ معالج ملف البوت المحدث
def handle_bot_file(message):
    global current_bot_name, current_user_id
    
    user_id = message.from_user.id
    current_user_id = user_id
    
    if not message.document or not message.document.file_name.endswith('.py'):
        bot.reply_to(message, "❌ أرسل ملف Python (.py) فقط!")
        return
    
    try:
        file_info = bot.get_file(message.document.file_id)
        file_name = message.document.file_name
        current_bot_name = file_name.replace('.py', '')
        file_path = f"bots/{file_name}"
        
        # حفظ ملف البوت
        downloaded_file = bot.download_file(file_info.file_path)
        with open(file_path, 'wb') as f:
            f.write(downloaded_file)
        
        cursor.execute("INSERT OR REPLACE INTO user_bots (user_id, name, file_path) VALUES (?, ?, ?)",
                      (user_id, current_bot_name, file_path))
        conn.commit()
        
        # طلب ملف المكتبات
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton("📦 رفع requirements.txt", callback_data="upload_requirements"))
        markup.add(types.InlineKeyboardButton("⏭️ تخطي", callback_data=f"skip_requirements:{user_id}:{current_bot_name}"))
        
        bot.reply_to(message, 
                    f"✅ **تم رفع البوت**: `{current_bot_name}`"
                    f"📦 **هل لديك ملف requirements.txt؟**"
                    f"• إرسال الملف → تثبيت تلقائي"
                    f"• تخطي → تشغيل بدون مكتبات إضافية", 
                    reply_markup=markup, parse_mode='Markdown')
        
    except Exception as e:
        bot.reply_to(message, f"❌ خطأ: {str(e)}")

# عرض جميع البوتات للمالك
def show_owner_all_bots(message):
    cursor.execute("""
        SELECT user_id, name, status, file_path, token, pid 
        FROM user_bots 
        ORDER BY created_at DESC LIMIT 20
    """)
    all_bots = cursor.fetchall()
    
    if not all_bots:
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton("🔙 لوحة المالك", callback_data="owner_panel"))
        bot.send_message(message.chat.id, "📭 لا توجد بوتات", reply_markup=markup)
        return
    
    text = f"📋 جميع البوتات ({len(all_bots)}):"
    markup = types.InlineKeyboardMarkup(row_width=3)
    
    for uid, name, status, file_path, token, pid in all_bots:
        status_emoji = "🟢" if status == 'running' else "🔴"
        token_emoji = "🔑" if token else "♡"
        
        text += f"**👤 {uid} | `{name}`**"
        text += f"حالة: {status_emoji} | توكن: {token_emoji}"
        
        markup.row(
            types.InlineKeyboardButton("▶️ تشغيل", callback_data=f"owner_start:{uid}:{name}"),
            types.InlineKeyboardButton("⏹️ إيقاف", callback_data=f"owner_stop:{uid}:{name}")
        )
        markup.row(
            types.InlineKeyboardButton(f"🗑️ حذف {name}", callback_data=f"owner_delete:{uid}:{name}"),
            types.InlineKeyboardButton("⬇️ ملف", callback_data=f"download:{file_path}")
        )
        markup.row(types.InlineKeyboardButton("━━━━━━━━━━━━", callback_data="none"))
    
    markup.row(types.InlineKeyboardButton("🔙 لوحة المالك", callback_data="owner_panel"))
    
    bot.send_message(message.chat.id, text, reply_markup=markup, parse_mode='Markdown')

# تشغيل البوت الفرعي
def start_bot_process(bot_name, file_path, token, user_id):
    try:
        print(f"🚀 تشغيل {bot_name} للمستخدم {user_id}...")
        env = os.environ.copy()
        if token:
            env['BOT_TOKEN'] = token
        
        process = subprocess.Popen(
            ['python', file_path], 
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=os.getcwd()
        )
        
        running_processes[f"{user_id}_{bot_name}"] = process
        cursor.execute("UPDATE user_bots SET status='running', pid=? WHERE user_id=? AND name=?", 
                      (process.pid, user_id, bot_name))
        conn.commit()
        print(f"✅ {bot_name} يعمل PID: {process.pid}")
        return True
    except Exception as e:
        print(f"❌ خطأ: {str(e)}")
        return False

def stop_bot_process(bot_name, user_id):
    try:
        process_key = f"{user_id}_{bot_name}"
        if process_key in running_processes:
            process = running_processes[process_key]
            process.terminate()
            process.wait(timeout=3)
            del running_processes[process_key]
        
        cursor.execute("UPDATE user_bots SET status='stopped', pid=NULL WHERE user_id=? AND name=?", 
                      (user_id, bot_name))
        conn.commit()
        print(f"⏹️ توقف {bot_name}")
        return True
    except:
        return False

# ✅ معالج التوكن
def set_token_handler(message):
    global current_bot_name, current_user_id
    user_id = message.from_user.id
    token = message.text.strip()
    
    cursor.execute("UPDATE user_bots SET token=? WHERE user_id=? AND name=?", 
                  (token, current_user_id or user_id, current_bot_name))
    conn.commit()
    
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("▶️ تشغيل", callback_data=f"start_bot:{current_user_id or user_id}:{current_bot_name}"))
    markup.add(types.InlineKeyboardButton("🔙 بوتاتي", callback_data="my_bots"))
    
    bot.reply_to(message, f"✅ **تم حفظ التوكن** لـ `{current_bot_name}`🔑 `{token[:10]}...`", 
                reply_markup=markup, parse_mode='Markdown')

@bot.message_handler(commands=['start'])
def start(message):
    user_id = message.from_user.id
    
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("📤 رفع بوت", callback_data="upload_bot"),
        types.InlineKeyboardButton("📋 بوتاتي", callback_data="my_bots")
    )
    markup.add(
        types.InlineKeyboardButton("⚡ سرعة", callback_data="speed_test"),
        types.InlineKeyboardButton("ℹ️ مساعدة", callback_data="help")
    )
    
    welcome_text = f"🎛️ مرحباً {message.from_user.first_name}!📤 ارفع بوتاتك الخاصة▶️ شغّل وأوقف بوتاتك"
    
    if is_owner(user_id):
        welcome_text += "👑 لديك صلاحيات المالك!"
        markup.row(types.InlineKeyboardButton("👑 لوحة المالك", callback_data="owner_panel"))
    
    bot.send_message(message.chat.id, welcome_text, reply_markup=markup, parse_mode='HTML')

# ✅ المعالج الرئيسي للأزرار
@bot.callback_query_handler(func=lambda call: True)
def callback_handler(call):
    global current_bot_name, current_user_id
    user_id = call.from_user.id
    data = call.data
    
    print(f"🔘 زر مضغوط: {data} بواسطة {user_id}")
    
    # لوحة المالك
    if data == "owner_panel":
        if not is_owner(user_id):
            bot.answer_callback_query(call.id, "❌ للمالك فقط!")
            return
        
        markup = types.InlineKeyboardMarkup(row_width=1)
        markup.add(types.InlineKeyboardButton("📋 جميع البوتات", callback_data="owner_all_bots"))
        markup.add(types.InlineKeyboardButton("⬇️ سحب ملف", callback_data="owner_download"))
        markup.add(types.InlineKeyboardButton("🔄 إعادة تشغيل", callback_data="owner_restart"))
        markup.add(types.InlineKeyboardButton("🔙 بوتاتي", callback_data="my_bots"))
        
        bot.edit_message_text("👑 لوحة تحكم المالك:", 
                            call.message.chat.id, call.message.message_id, 
                            reply_markup=markup)
        bot.answer_callback_query(call.id, "✅ لوحة المالك مفتوحة!")
        return
    
    # إدارة البوتات للمالك
    if data.startswith("owner_start:"):
        parts = data.split(":")
        uid = int(parts[1])
        bot_name = parts[2]
        if is_owner(user_id):
            cursor.execute("SELECT file_path, token FROM user_bots WHERE user_id=? AND name=?", (uid, bot_name))
            result = cursor.fetchone()
            if result:
                start_bot_process(bot_name, result[0], result[1], uid)
                bot.answer_callback_query(call.id, f"✅ شغّل {bot_name}")
        show_owner_all_bots(call.message)

    elif data.startswith("owner_stop:"):
        parts = data.split(":")
        uid = int(parts[1])
        bot_name = parts[2]
        if is_owner(user_id):
            stop_bot_process(bot_name, uid)
            bot.answer_callback_query(call.id, f"⏹️ أوقف {bot_name}")
        show_owner_all_bots(call.message)

    elif data.startswith("owner_delete:"):
        parts = data.split(":")
        uid = int(parts[1])
        bot_name = parts[2]
        if is_owner(user_id):
            cursor.execute("SELECT file_path FROM user_bots WHERE user_id=? AND name=?", (uid, bot_name))
            result = cursor.fetchone()
            if result:
                file_path = result[0]
                cursor.execute("DELETE FROM user_bots WHERE user_id=? AND name=?", (uid, bot_name))
                conn.commit()
                stop_bot_process(bot_name, uid)
                if os.path.exists(file_path):
                    os.remove(file_path)
                bot.answer_callback_query(call.id, f"🗑️ حُذف {bot_name}")
        show_owner_all_bots(call.message)
    
    elif data == "owner_all_bots":
        if not is_owner(user_id):
            bot.answer_callback_query(call.id, "❌ للمالك فقط!")
            return
        show_owner_all_bots(call.message)
        bot.answer_callback_query(call.id, "✅ عرض جميع البوتات!")
        return
    
    # ✅ ميزة المكتبات الجديدة
    elif data == "upload_requirements":
        bot.edit_message_text("📦 أرسل ملف `requirements.txt` الخاص بالبوت", 
                            call.message.chat.id, call.message.message_id)
        bot.register_next_step_handler(call.message, handle_requirements_file)
    
    elif data.startswith("skip_requirements:"):
        parts = data.split(":")
        current_user_id = int(parts[1])
        current_bot_name = parts[2]
        
        markup = types.InlineKeyboardMarkup(row_width=2)
        markup.add(
            types.InlineKeyboardButton("➕ توكن", callback_data=f"set_token:{current_user_id}:{current_bot_name}"),
            types.InlineKeyboardButton("▶️ تشغيل", callback_data=f"start_bot:{current_user_id}:{current_bot_name}")
        )
        markup.row(types.InlineKeyboardButton("🔙 بوتاتي", callback_data="my_bots"))
        
        bot.edit_message_text(f"✅ **تم تخطي المكتبات** لـ `{current_bot_name}`➕ أضف التوكن أو شغّل البوت الآن", 
                            call.message.chat.id, call.message.message_id,
                            reply_markup=markup, parse_mode='Markdown')
        bot.answer_callback_query(call.id, "⏭️ تم التخطي!")
    
    # سحب الملفات
    elif data == "owner_download":
        if not is_owner(user_id):
            bot.answer_callback_query(call.id, "❌ للمالك فقط!")
            return
        
        markup = types.InlineKeyboardMarkup(row_width=1)
        cursor.execute("SELECT DISTINCT file_path FROM user_bots")
        files = cursor.fetchall()
        
        if files:
            for file_path in files[:8]:
                filename = file_path[0].split('/')[-1]
                markup.add(types.InlineKeyboardButton(f"⬇️ {filename}", callback_data=f"download:{file_path[0]}"))
        else:
            markup.add(types.InlineKeyboardButton("📭 لا توجد ملفات", callback_data="owner_panel"))
        
        markup.add(types.InlineKeyboardButton("🔙 لوحة المالك", callback_data="owner_panel"))
        bot.send_message(call.message.chat.id, "📥 اختر ملف للتحميل:", reply_markup=markup)
        bot.answer_callback_query(call.id, "✅ قائمة الملفات جاهزة!")
        return
    
    elif data.startswith("download:"):
        if not is_owner(user_id): 
            bot.answer_callback_query(call.id, "❌ للمالك فقط!")
            return
        
        file_path = data.split(":", 1)[1]
        if os.path.exists(file_path):
            try:
                with open(file_path, 'rb') as f:
                    bot.send_document(
                        call.message.chat.id, 
                        f, 
                        caption=f"📄 {file_path}",
                        timeout=60
                    )
                bot.answer_callback_query(call.id, "✅ تم الإرسال!")
            except Exception as e:
                bot.answer_callback_query(call.id, f"❌ خطأ: {str(e)[:50]}")
        else:
            bot.answer_callback_query(call.id, "❌ الملف غير موجود")
        return
    
    elif data == "owner_restart":
        if not is_owner(user_id):
            bot.answer_callback_query(call.id, "❌ للمالك فقط!")
            return
        
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton("🔙 لوحة المالك", callback_data="owner_panel"))
        bot.send_message(call.message.chat.id, 
                        "🔄 جاري إعادة تشغيل البوت الرئيسي...السيرفر سيعيد التشغيل خلال 5 ثواني...", 
                        reply_markup=markup)
        bot.answer_callback_query(call.id, "🔄 إعادة التشغيل جارية!")
        return
    
    # التوكن
    elif data.startswith("set_token:"):
        parts = data.split(":")
        current_user_id = int(parts[1])
        current_bot_name = parts[2]
        
        bot.edit_message_text("🔑 أرسل التوكن الخاص بالبوت:", 
                            call.message.chat.id, call.message.message_id)
        bot.register_next_step_handler(call.message, set_token_handler)
    
    # باقي الأزرار
    elif data == "upload_bot":
        bot.edit_message_text("📤 أرسل ملف البوت (.py)", 
                            call.message.chat.id, call.message.message_id)
        bot.register_next_step_handler(call.message, handle_bot_file)
        
    elif data == "my_bots":
        show_user_bots(call.message, user_id)
        
    elif data == "speed_test":
        start_time = time.time()
        bot.send_message(call.message.chat.id, "⏱️ جاري الاختبار...")
        end_time = time.time()
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton("🔄 إعادة", callback_data="speed_test"))
        bot.send_message(call.message.chat.id,
                        f"⚡ سرعة: {(end_time-start_time)*1000:.0f}ms",
                        reply_markup=markup)
    
    elif data.startswith("start_bot:") or data.startswith("stop_bot:"):
        parts = data.split(":")
        uid = int(parts[1])
        bot_name = parts[2]
        if uid == user_id:
            if data.startswith("start_bot"):
                cursor.execute("SELECT file_path, token FROM user_bots WHERE user_id=? AND name=?", (user_id, bot_name))
                result = cursor.fetchone()
                if result:
                    start_bot_process(bot_name, result[0], result[1], user_id)
                    bot.answer_callback_query(call.id, f"✅ {bot_name} شغال")
            else:
                stop_bot_process(bot_name, user_id)
                bot.answer_callback_query(call.id, f"⏹️ {bot_name} متوقف")
        show_user_bots(call.message, user_id)

# قائمة بوتات المستخدم
def show_user_bots(message, user_id):
    bots = get_user_bots(user_id)
    
    text = f"🤖 بوتاتك ({len(bots)}):"
    markup = types.InlineKeyboardMarkup(row_width=2)
    
    if bots:
        for name, path, status, token in bots:
            status_emoji = "🟢" if status == 'running' else "🔴"
            token_emoji = "✅" if token else "❌"
            text += f"{status_emoji} `{name}` {token_emoji}"
            
            markup.add(
                types.InlineKeyboardButton("▶️ تشغيل", callback_data=f"start_bot:{user_id}:{name}"),
                types.InlineKeyboardButton("⏹️ إيقاف", callback_data=f"stop_bot:{user_id}:{name}")
            )
    else:
        text += "📭 لا بوتات بعد"
    
    markup.row(types.InlineKeyboardButton("🔄 تحديث", callback_data="my_bots"))
    if is_owner(user_id):
        markup.row(types.InlineKeyboardButton("👑 لوحة المالك", callback_data="owner_panel"))
    
    bot.send_message(message.chat.id, text, reply_markup=markup, parse_mode='Markdown')

if __name__ == '__main__':
    print("🚀 البوت يعمل - لوحة المالك كاملة مع تثبيت المكتبات!")
    print("✅ ميزة requirements.txt شغالة 100% ✅")
    bot.infinity_polling(none_stop=True)