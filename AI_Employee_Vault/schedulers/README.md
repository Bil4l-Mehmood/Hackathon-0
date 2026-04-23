# Scheduler Setup Guide

**Tier:** Silver/Gold
**Purpose:** Automated daily and weekly briefing generation

---

## Available Schedulers

| Scheduler | Tier | Schedule | Output |
|-----------|------|----------|--------|
| Daily Scheduler | Silver | Daily at 8:00 AM | `/Logs/daily_briefing_[date].md` |
| Weekly Audit Briefer | Gold | Sunday at 9:00 AM | `/Briefings/ceo_briefing_[date].md` |

---

## Daily Scheduler

**Output:** `/Logs/daily_briefing_[date].md`
**Schedule:** Daily at 8:00 AM
**Content:** Summary of completed items, statistics, and tomorrow's focus

---

## Linux/Mac Setup (cron)

### 1. Make Script Executable

```bash
chmod +x schedulers/daily_scheduler.sh
```

### 2. Get Absolute Path

```bash
cd "C:\Users\LEnovo\Desktop\Hackathona 0\AI_Employee_Vault"
pwd
# Copy the output path
```

### 3. Edit Crontab

```bash
crontab -e
```

### 4. Add Cron Entry

```
0 8 * * * /absolute/path/to/AI_Employee_Vault/schedulers/daily_scheduler.sh
```

### 5. Verify Cron Job

```bash
crontab -l
```

### 6. Check Cron Logs (if needed)

```bash
grep CRON /var/log/syslog
```

---

## Windows Setup (Task Scheduler)

### Option A: Using GUI

1. **Open Task Scheduler**
   - Press `Win + R`, type `taskschd.msc`, press Enter

2. **Create Basic Task**
   - Click "Create Basic Task..." in right panel

3. **Name the Task**
   - Name: `AI Employee Vault - Daily Scheduler`
   - Description: `Generates daily briefing from /Done files`

4. **Set Trigger**
   - Select: **Daily**
   - Start time: `8:00:00 AM`
   - Recur every: `1` days

5. **Set Action**
   - Select: **Start a program**
   - Program/script: `powershell.exe`
   - Add arguments: `-ExecutionPolicy Bypass -File "C:\Users\LEnovo\Desktop\Hackathona 0\AI_Employee_Vault\schedulers\daily_scheduler.ps1"`
   - Start in: `C:\Users\LEnovo\Desktop\Hackathona 0\AI_Employee_Vault`

6. **Finish**
   - Review and click Finish

### Option B: Using PowerShell (Admin)

```powershell
$taskName = "AI Employee Vault - Daily Scheduler"
$scriptPath = "C:\Users\LEnovo\Desktop\Hackathona 0\AI_Employee_Vault\schedulers\daily_scheduler.ps1"
$workingDir = "C:\Users\LEnovo\Desktop\Hackathona 0\AI_Employee_Vault"

# Create task action
$action = New-ScheduledTaskAction -Execute "powershell.exe" `
    -Argument "-ExecutionPolicy Bypass -File `"$scriptPath`"" `
    -WorkingDirectory $workingDir

# Create daily trigger at 8 AM
$trigger = New-ScheduledTaskTrigger -Daily -At 8am

# Create settings
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries

# Register the task
Register-ScheduledTask -TaskName $taskName `
    -Action $action `
    -Trigger $trigger `
    -Settings $settings `
    -Description "Generates daily briefing from /Done files"
```

### Verify Task

```powershell
Get-ScheduledTask -TaskName "AI Employee Vault - Daily Scheduler"
```

### Run Task Manually (Test)

```powershell
Start-ScheduledTask -TaskName "AI Employee Vault - Daily Scheduler"
```

---

## Manual Testing

### Linux/Mac

```bash
./schedulers/daily_scheduler.sh
```

### Windows

```powershell
powershell -ExecutionPolicy Bypass -File .\schedulers\daily_scheduler.ps1
```

### Check Output

After running, verify:
- `/Logs/daily_briefing_[today's date].md` exists
- Contains summary statistics
- Lists completed items from /Done

---

## Files

| File | Platform | Path |
|------|----------|------|
| Shell Script | Linux/Mac | `schedulers/daily_scheduler.sh` |
| PowerShell | Windows | `schedulers/daily_scheduler.ps1` |
| Setup Guide | Both | `schedulers/README.md` |

---

## Troubleshooting

### Cron job not running

```bash
# Check cron service
sudo systemctl status cron

# Check cron logs
grep CRON /var/log/syslog | tail -20
```

### PowerShell execution policy

```powershell
# Check current policy
Get-ExecutionPolicy

# Temporarily bypass (used in script arguments)
powershell -ExecutionPolicy Bypass -File script.ps1
```

### Task Scheduler not triggering

1. Open Task Scheduler
2. Find your task
3. Check "Last Run Result" (should be 0x0)
4. Check "History" tab for errors

---

## Weekly Audit Briefer

**Output:** `/Briefings/ceo_briefing_[date].md`
**Schedule:** Sunday at 9:00 AM
**Content:** Executive summary, revenue/expenses, completed tasks, bottlenecks, goals progress

---

## Linux/Mac Setup (cron)

### 1. Make Script Executable

```bash
chmod +x schedulers/weekly_audit_briefer.sh
```

### 2. Edit Crontab

```bash
crontab -e
```

### 3. Add Cron Entry (Every Sunday at 9 AM)

```
0 9 * * 0 /absolute/path/to/AI_Employee_Vault/schedulers/weekly_audit_briefer.sh
```

---

## Windows Setup (Task Scheduler)

### Option A: Using GUI

1. **Open Task Scheduler**
   - Press `Win + R`, type `taskschd.msc`, press Enter

2. **Create Basic Task**
   - Click "Create Basic Task..." in right panel

3. **Name the Task**
   - Name: `AI Employee Vault - Weekly Audit Briefer`
   - Description: `Generates weekly CEO briefing from /Done, /Logs, and business data`

4. **Set Trigger**
   - Select: **Weekly**
   - Start date: [Today's date]
   - Recur every: **1** weeks
   - Check: **Sunday**
   - Start time: `9:00:00 AM`

5. **Set Action**
   - Select: **Start a program**
   - Program/script: `python.exe` (or full path like `C:\Python39\python.exe`)
   - Add arguments: `-ExecutionPolicy Bypass -File "C:\Users\LEnovo\Desktop\Hackathona 0\AI_Employee_Vault\Skills\weekly_audit_briefer.py"`
   - Start in: `C:\Users\LEnovo\Desktop\Hackathona 0\AI_Employee_Vault`

6. **Finish**
   - Review and click Finish

### Option B: Using PowerShell (Admin)

```powershell
# Run as Administrator
$taskName = "AI Employee Vault - Weekly Audit Briefer"
$scriptPath = "C:\Users\LEnovo\Desktop\Hackathona 0\AI_Employee_Vault\Skills\weekly_audit_briefer.py"
$workingDir = "C:\Users\LEnovo\Desktop\Hackathona 0\AI_Employee_Vault"

# Create task action
$action = New-ScheduledTaskAction -Execute "python.exe" `
    -Argument "`"$scriptPath`"" `
    -WorkingDirectory $workingDir

# Create weekly trigger (Sunday at 9 AM)
$trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Sunday -At 9am

# Create settings
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries

# Register the task
Register-ScheduledTask -TaskName $taskName `
    -Action $action `
    -Trigger $trigger `
    -Settings $settings `
    -Description "Generates weekly CEO briefing"
```

### Verify Task

```powershell
Get-ScheduledTask -TaskName "AI Employee Vault - Weekly Audit Briefer"
```

### Run Task Manually (Test)

```powershell
Start-ScheduledTask -TaskName "AI Employee Vault - Weekly Audit Briefer"
```

### Or use the provided PowerShell script:

```powershell
# Run as Administrator to register
. .\schedulers\weekly_audit_briefer.ps1
Register-WeeklyAuditTask
```

---

## Manual Testing

### Linux/Mac

```bash
./schedulers/weekly_audit_briefer.sh
```

### Windows

```powershell
python Skills/weekly_audit_briefer.py
# or
powershell -ExecutionPolicy Bypass -File .\schedulers\weekly_audit_briefer.ps1
```

### Check Output

After running, verify:
- `/Briefings/ceo_briefing_[today's date].md` exists
- Contains executive summary, financials, tasks, bottlenecks
- Goals progress from Business_Goals.md

---

## Weekly Briefing Contents

| Section | Description |
|---------|-------------|
| Executive Summary | 2-3 paragraph overview |
| Revenue & Financials | Total revenue, expenses, net |
| Completed Tasks | Task count by category |
| Bottlenecks | Items pending > 3 days |
| Goals Progress | % complete from Business_Goals.md |
| Suggestions | Actionable recommendations |

---

## Files

| File | Platform | Path |
|------|----------|------|
| Daily Script | Linux/Mac | `schedulers/daily_scheduler.sh` |
| Daily Script | Windows | `schedulers/daily_scheduler.ps1` |
| Weekly Script | Linux/Mac | `schedulers/weekly_audit_briefer.sh` |
| Weekly Script | Windows | `schedulers/weekly_audit_briefer.ps1` |
| Skill Script | Both | `Skills/weekly_audit_briefer.py` |
| Setup Guide | Both | `schedulers/README.md` |
