# Quick Earn Telegram Bot

A starter Telegram rewards bot with manual task review and manual withdrawal approval.

## Included
- User registration and balance
- Daily bonus (default ৳2)
- Referral link and referral bonus (default ৳5 per new referred user)
- Admin-created tasks
- User proof submission; admin approves/rejects
- Withdrawal requests; admin marks paid or refunds
- Admin balance credit and basic statistics
- SQLite database

## Important
- This bot does not collect Gmail passwords, OTPs, or other account credentials.
- Only create lawful tasks that users can complete honestly and voluntarily.
- The daily/referral rewards and minimum withdrawal are demo defaults. Change them in `main.py` before launch.
- A Telegram numeric ID is not a password, but keep admin access restricted to the intended ID.
- Never send your BotFather token to anyone. Add it only as a private environment variable on your hosting provider.
- Back up `quickearn.sqlite3` regularly. If your free host deletes local files or restarts without persistent storage, user balances can be lost.
- This is a starter implementation, not a payment processor. Admin must verify and actually send payouts outside the bot.

## Run locally
1. Install Python 3.10+.
2. Install dependencies: `pip install -r requirements.txt`
3. Set the environment variable `BOT_TOKEN` to your BotFather token.
4. Run: `python main.py`

Linux/macOS:
```bash
export BOT_TOKEN="YOUR_TOKEN"
python main.py
```

Windows PowerShell:
```powershell
$env:BOT_TOKEN="YOUR_TOKEN"
python main.py
```

## Admin commands
- `/admin` - show admin command list
- `/addtask` - create a task through prompts
- `/pending` - list pending task submissions
- `/approve ID` - approve a submission and credit its task reward
- `/reject ID` - reject a submission
- `/addbalance` - manually credit a user
- `/pendingwithdraw` - list withdrawal requests
- `/paid ID` - mark a withdrawal as paid
- `/refund ID` - reject a withdrawal and return the reserved balance
- `/stats` - basic bot statistics

## User commands
- `/start`
- `/balance`
- `/tasks`
- `/submit`
- `/daily`
- `/referrals`
- `/withdraw`
- `/help`

## Hosting notes
The bot uses long polling, so the hosting service must support a continuously running Python worker/process. A free web-service tier may sleep or may not support persistent background workers. Confirm the host's current free-tier rules before deploying. Set `BOT_TOKEN` as a secret/environment variable, not in source code. If the host offers persistent disks, attach one and set `DB_PATH` to a path on that disk.

## Before accepting real users
Test with a private test group and small amounts. Review local laws, platform rules, privacy disclosures, payout procedures, fraud controls, and data backup. Do not promise earnings or guaranteed withdrawals.
