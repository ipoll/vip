import os
import asyncio
import logging
from typing import List, Optional
from telethon import TelegramClient, events
from telethon.tl.functions.account import ReportPeerRequest
from telethon.tl.types import (
    InputReportReasonSpam, InputReportReasonViolence,
    InputReportReasonPornography, InputReportReasonChildAbuse,
    InputReportReasonFake, InputReportReasonOther
)
from telethon.sessions import StringSession
from pyrogram import Client, filters
from pyrogram.types import (
    Message, InlineKeyboardMarkup, 
    InlineKeyboardButton, CallbackQuery
)
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('report_bot.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# Constants
SESSION_FOLDER = 'sessions'
ACCOUNTS_FILE = 'accounts.txt'
os.makedirs(SESSION_FOLDER, exist_ok=True)

# Bot configuration
BOT_TOKEN = os.getenv("8073627524:AAFLjddXR_01LxCR-Owi7-nZSPMet_pLw0E")
API_ID = int(os.getenv("24566997", 0))
API_HASH = os.getenv("65acf4c5e5ff8e4447c4b33c4832983f")

# Initialize Pyrogram client
bot = Client(
    "report_bot",
    api_id=API_ID,
    api_hash=API_HASH,
    bot_token=BOT_TOKEN
)

# Report reasons mapping
REPORT_REASONS = {
    "spam": InputReportReasonSpam(),
    "violence": InputReportReasonViolence(),
    "pornography": InputReportReasonPornography(),
    "child_abuse": InputReportReasonChildAbuse(),
    "fake": InputReportReasonFake(),
    "other": InputReportReasonOther()
}

# Helper functions
async def load_accounts() -> List[str]:
    """Load accounts from accounts.txt file"""
    if not os.path.exists(ACCOUNTS_FILE):
        logger.error("accounts.txt not found")
        return []
    
    with open(ACCOUNTS_FILE, 'r') as f:
        return [line.strip() for line in f if line.strip()]

async def log_report(target: str, account: str, status: str, message: str = ""):
    """Log report results"""
    log_msg = f"Target: {target} | Account: {account} | Status: {status}"
    if message:
        log_msg += f" | Message: {message}"
    logger.info(log_msg)

async def report_target(
    client: TelegramClient,
    target: str,
    reason: str,
    count: int,
    message: str = "Violation of Telegram Terms"
) -> bool:
    """Report a target using a specific client"""
    try:
        entity = await client.get_entity(target)
        for i in range(count):
            await client(ReportPeerRequest(
                peer=entity,
                reason=REPORT_REASONS[reason],
                message=message
            ))
            await log_report(
                target=target,
                account=await client.get_me(),
                status=f"Reported {i+1}/{count}"
            )
            await asyncio.sleep(2)
        return True
    except Exception as e:
        await log_report(
            target=target,
            account=await client.get_me(),
            status="Failed",
            message=str(e)
        )
        return False

async def process_account(
    phone: str,
    targets: List[str],
    reason: str,
    count: int,
    message: str
) -> bool:
    """Process reporting for a single account"""
    session_file = os.path.join(SESSION_FOLDER, f"session_{phone}")
    client = TelegramClient(session_file, API_ID, API_HASH)
    
    try:
        await client.start(phone=phone)
    except Exception as e:
        await log_report(
            target="ALL",
            account=phone,
            status="Login Failed",
            message=str(e)
        )
        return False
    
    results = []
    for target in targets:
        result = await report_target(client, target, reason, count, message)
        results.append(result)
        await asyncio.sleep(3)
    
    await client.disconnect()
    return all(results)

# Bot handlers
@bot.on_message(filters.command(["start", "help"]))
async def start_handler(client: Client, message: Message):
    """Handle /start command"""
    welcome_text = """
🚀 **Telegram Report Bot** 🚀

This bot helps you report Telegram users/groups/channels using multiple accounts.

**Commands:**
- /report - Start a new reporting session
- /accounts - View loaded accounts
- /status - Check bot status
- /help - Show this message

⚠ **Use responsibly and in compliance with Telegram's ToS** ⚠
"""
    await message.reply_text(welcome_text)

@bot.on_message(filters.command("report"))
async def report_handler(client: Client, message: Message):
    """Handle /report command"""
    # Check if accounts are loaded
    accounts = await load_accounts()
    if not accounts:
        await message.reply_text("❌ No accounts found. Please add accounts to accounts.txt")
        return
    
    # Ask for targets
    await message.reply_text(
        "🔍 Please enter the targets (usernames or links, comma-separated):",
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Cancel", callback_data="cancel")]])
    )
    
    # Store state for conversation
    user_id = message.from_user.id
    bot.user_data[user_id] = {"step": "targets"}

@bot.on_message(filters.text & ~filters.command)
async def text_handler(client: Client, message: Message):
    """Handle text messages (for conversation flow)"""
    user_id = message.from_user.id
    user_data = bot.user_data.get(user_id, {})
    
    if user_data.get("step") == "targets":
        # Process targets
        targets = [t.strip().lstrip("@") for t in message.text.split(",") if t.strip()]
        if not targets:
            await message.reply_text("❌ Invalid targets. Please try again.")
            return
        
        bot.user_data[user_id] = {
            "step": "reason",
            "targets": targets
        }
        
        # Create reason selection buttons
        buttons = [
            [
                InlineKeyboardButton("Spam", callback_data="reason_spam"),
                InlineKeyboardButton("Violence", callback_data="reason_violence")
            ],
            [
                InlineKeyboardButton("Pornography", callback_data="reason_pornography"),
                InlineKeyboardButton("Child Abuse", callback_data="reason_child_abuse")
            ],
            [
                InlineKeyboardButton("Fake", callback_data="reason_fake"),
                InlineKeyboardButton("Other", callback_data="reason_other")
            ],
            [InlineKeyboardButton("Cancel", callback_data="cancel")]
        ]
        
        await message.reply_text(
            "📌 Select a report reason:",
            reply_markup=InlineKeyboardMarkup(buttons)
        )
    
    elif user_data.get("step") == "count":
        # Process report count
        try:
            count = int(message.text)
            if count <= 0:
                raise ValueError
        except ValueError:
            await message.reply_text("❌ Please enter a valid positive number.")
            return
        
        bot.user_data[user_id] = {
            **user_data,
            "step": "confirm",
            "count": count
        }
        
        # Show confirmation
        targets = "\n".join(f"• @{t}" for t in user_data["targets"])
        confirm_text = f"""
📋 **Report Summary**

🔹 **Targets:**
{targets}

🔹 **Reason:** {user_data["reason"].replace("reason_", "").replace("_", " ").title()}
🔹 **Reports per target:** {count}
🔹 **Accounts to use:** {len(await load_accounts())}

⚠ **This action cannot be undone!** ⚠
"""
        buttons = [
            [
                InlineKeyboardButton("✅ Confirm", callback_data="confirm"),
                InlineKeyboardButton("❌ Cancel", callback_data="cancel")
            ]
        ]
        
        await message.reply_text(
            confirm_text,
            reply_markup=InlineKeyboardMarkup(buttons)
        )

@bot.on_callback_query()
async def callback_handler(client: Client, callback: CallbackQuery):
    """Handle button callbacks"""
    user_id = callback.from_user.id
    data = callback.data
    user_data = bot.user_data.get(user_id, {})
    
    if data == "cancel":
        # Cancel operation
        if user_id in bot.user_data:
            del bot.user_data[user_id]
        await callback.message.edit_text("❌ Operation cancelled.")
        await callback.answer()
        return
    
    elif data.startswith("reason_"):
        # Handle reason selection
        reason = data[7:]  # Remove "reason_" prefix
        bot.user_data[user_id] = {
            **user_data,
            "step": "count",
            "reason": data
        }
        
        await callback.message.edit_text(
            f"🔢 How many times to report each target with reason '{reason.replace('_', ' ')}'?",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Cancel", callback_data="cancel")]])
        )
        await callback.answer()
    
    elif data == "confirm" and user_data.get("step") == "confirm":
        # Start reporting process
        await callback.message.edit_text("🔄 Starting reporting process...")
        
        # Get all parameters
        targets = user_data["targets"]
        reason = user_data["reason"][7:]  # Remove "reason_" prefix
        count = user_data["count"]
        accounts = await load_accounts()
        
        # Process accounts
        total_success = 0
        total_failed = 0
        
        for phone in accounts:
            try:
                success = await process_account(phone, targets, reason, count, "Violation of Telegram Terms")
                if success:
                    total_success += 1
                else:
                    total_failed += 1
            except Exception as e:
                logger.error(f"Error processing account {phone}: {e}")
                total_failed += 1
        
        # Send final report
        report_text = f"""
📊 **Report Completed**

✅ Successful accounts: {total_success}
❌ Failed accounts: {total_failed}
🎯 Targets reported: {len(targets)}
🔢 Reports per target: {count}
"""
        await callback.message.reply_text(report_text)
        
        # Clean up
        if user_id in bot.user_data:
            del bot.user_data[user_id]
        
        await callback.answer()

@bot.on_message(filters.command("accounts"))
async def accounts_handler(client: Client, message: Message):
    """Handle /accounts command"""
    accounts = await load_accounts()
    if not accounts:
        await message.reply_text("❌ No accounts found in accounts.txt")
        return
    
    accounts_text = "📱 **Loaded Accounts:**\n\n" + "\n".join(f"• {acc}" for acc in accounts)
    await message.reply_text(accounts_text)

@bot.on_message(filters.command("status"))
async def status_handler(client: Client, message: Message):
    """Handle /status command"""
    accounts = await load_accounts()
    status_text = f"""
⚙ **Bot Status**

• Accounts loaded: {len(accounts)}
• Active sessions: {len(os.listdir(SESSION_FOLDER)) if os.path.exists(SESSION_FOLDER) else 0}
• Bot uptime: {time.strftime('%H:%M:%S', time.gmtime(time.time() - bot.start_time))}
"""
    await message.reply_text(status_text)

# Main function
async def main():
    """Main function to start the bot"""
    logger.info("Starting Telegram Report Bot...")
    await bot.start()
    bot.start_time = time.time()
    logger.info("Bot started successfully")
    await bot.idle()

if __name__ == "__main__":
    import time
    asyncio.run(main())