# Weekly Audit Briefer Scheduler - Gold Tier (PowerShell)
# =======================================================
# Runs weekly on Sunday at 9:00 AM to generate CEO briefing
# Writes briefing to /Briefings/ceo_briefing_[date].md
#
# Setup (Windows Task Scheduler):
# --------------------------------
# Option A: Using GUI
# 1. Open Task Scheduler (taskschd.msc)
# 2. Click "Create Basic Task" in right panel
# 3. Name: "AI Employee Vault - Weekly Audit Briefer"
# 4. Trigger: Weekly on Sunday at 9:00 AM
# 5. Action: Start a program
#    - Program: python.exe (or full path like C:\Python39\python.exe)
#    - Arguments: "C:\Users\LEnovo\Desktop\Hackathona 0\AI_Employee_Vault\Skills\weekly_audit_briefer.py"
#    - Start in: C:\Users\LEnovo\Desktop\Hackathona 0\AI_Employee_Vault
# 6. Finish and test
#
# Option B: Using PowerShell (Admin)
# Run the Register-WeeklyAuditTask function below
#
# Test manually:
# --------------
# python Skills/weekly_audit_briefer.py
# or
# powershell -ExecutionPolicy Bypass -File .\schedulers\weekly_audit_briefer.ps1

# Configuration
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectRoot = Split-Path -Parent $ScriptDir
$SkillsDir = Join-Path $ProjectRoot "Skills"
$BriefingsDir = Join-Path $ProjectRoot "Briefings"
$PythonCmd = "python"  # Or use full path: "C:\Python39\python.exe"

# Ensure Briefings directory exists
if (!(Test-Path $BriefingsDir)) {
    New-Item -ItemType Directory -Force -Path $BriefingsDir | Out-Null
}

# Check if today is Sunday (weekday 6 in .NET)
$Today = Get-Date
$IsSunday = $Today.DayOfWeek -eq [DayOfWeek]::Sunday

Write-Host "=============================================="
Write-Host "Weekly Audit Briefer Scheduler - Gold Tier"
Write-Host "=============================================="
Write-Host "Date: $Today"
Write-Host "Day of Week: $($Today.DayOfWeek)"
Write-Host "Project Root: $ProjectRoot"
Write-Host

# Run the briefing generator
$ScriptPath = Join-Path $SkillsDir "weekly_audit_briefer.py"

if (Test-Path $ScriptPath) {
    Write-Host "[*] Running Weekly Audit Briefer..."
    Write-Host "[*] Script: $ScriptPath"
    Write-Host
    
    # Execute Python script
    $ProcessInfo = New-Object System.Diagnostics.ProcessStartInfo
    $ProcessInfo.FileName = $PythonCmd
    $ProcessInfo.Arguments = "`"$ScriptPath`""
    $ProcessInfo.WorkingDirectory = $ProjectRoot
    $ProcessInfo.RedirectStandardOutput = $true
    $ProcessInfo.RedirectStandardError = $true
    $ProcessInfo.UseShellExecute = $false
    $ProcessInfo.CreateNoWindow = $false
    
    $Process = New-Object System.Diagnostics.Process
    $Process.StartInfo = $ProcessInfo
    $Process.Start() | Out-Null
    $Process.WaitForExit()
    
    $Output = $Process.StandardOutput.ReadToEnd()
    $ErrorOutput = $Process.StandardError.ReadToEnd()
    
    Write-Host $Output
    
    if ($ErrorOutput) {
        Write-Host "[ERROR] $ErrorOutput" -ForegroundColor Red
    }
    
    Write-Host
    Write-Host "[*] Checking for generated briefing..."
    
    # Find today's briefing file
    $DateStr = $Today.ToString("yyyyMMdd")
    $BriefingFile = Join-Path $BriefingsDir "ceo_briefing_${DateStr}.md"
    
    if (Test-Path $BriefingFile) {
        Write-Host "[SUCCESS] Briefing generated: $BriefingFile" -ForegroundColor Green
    } else {
        Write-Host "[WARN] Briefing file not found at expected location" -ForegroundColor Yellow
        # List recent briefings
        $RecentBriefings = Get-ChildItem -Path $BriefingsDir -Filter "ceo_briefing_*.md" | Sort-Object LastWriteTime -Descending | Select-Object -First 3
        if ($RecentBriefings) {
            Write-Host "Recent briefings:"
            foreach ($Briefing in $RecentBriefings) {
                Write-Host "  - $($Briefing.Name)"
            }
        }
    }
} else {
    Write-Host "[ERROR] Script not found: $ScriptPath" -ForegroundColor Red
}

Write-Host
Write-Host "=============================================="

# Function to register the weekly task (run as Admin)
function Register-WeeklyAuditTask {
    param(
        [string]$TaskName = "AI Employee Vault - Weekly Audit Briefer",
        [string]$ScriptPath = "C:\Users\LEnovo\Desktop\Hackathona 0\AI_Employee_Vault\Skills\weekly_audit_briefer.py",
        [string]$WorkingDir = "C:\Users\LEnovo\Desktop\Hackathona 0\AI_Employee_Vault",
        [string]$PythonPath = "python"
    )
    
    # Check if running as admin
    $IsAdmin = ([Security.Principal.WindowsPrincipal] [Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    
    if (-not $IsAdmin) {
        Write-Host "[WARN] Please run as Administrator to register scheduled task" -ForegroundColor Yellow
        Write-Host "       Right-click PowerShell and select 'Run as Administrator'"
        return
    }
    
    # Create task action
    $Action = New-ScheduledTaskAction -Execute $PythonPath `
        -Argument "`"$ScriptPath`"" `
        -WorkingDirectory $WorkingDir
    
    # Create weekly trigger (Sunday at 9 AM)
    $Trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Sunday -At 9am
    
    # Create settings
    $Settings = New-ScheduledTaskSettingsSet `
        -AllowStartIfOnBatteries `
        -DontStopIfGoingOnBatteries `
        -StartWhenAvailable `
        -RunOnlyIfNetworkAvailable
    
    # Register the task
    Register-ScheduledTask -TaskName $TaskName `
        -Action $Action `
        -Trigger $Trigger `
        -Settings $Settings `
        -Description "Generates weekly CEO briefing from /Done, /Logs, and business data" `
        -Force
    
    Write-Host "[SUCCESS] Weekly Audit Briefer task registered!" -ForegroundColor Green
    Write-Host "  Task Name: $TaskName"
    Write-Host "  Schedule: Every Sunday at 9:00 AM"
    Write-Host
    Write-Host "To verify: Get-ScheduledTask -TaskName `"$TaskName`""
    Write-Host "To run manually: Start-ScheduledTask -TaskName `"$TaskName`""
}

# Function to unregister the task
function Unregister-WeeklyAuditTask {
    param(
        [string]$TaskName = "AI Employee Vault - Weekly Audit Briefer"
    )
    
    $IsAdmin = ([Security.Principal.WindowsPrincipal] [Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    
    if (-not $IsAdmin) {
        Write-Host "[WARN] Please run as Administrator to unregister scheduled task" -ForegroundColor Yellow
        return
    }
    
    Unregister-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    Write-Host "[INFO] Task '$TaskName' unregistered"
}

# Export functions
Export-ModuleMember -Function Register-WeeklyAuditTask, Unregister-WeeklyAuditTask
