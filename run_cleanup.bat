@echo off
REM ═══════════════════════════════════════════════════════════════
REM  EduTest — Daily Data Cleanup
REM  Scheduled to run at 11:00 PM every night via Windows Task
REM  Scheduler. Deletes old PDF files and expired test sessions
REM  according to the retention policy in settings.py.
REM
REM  SETUP INSTRUCTIONS:
REM  1. Save this file anywhere on your computer
REM     e.g. C:\EduTest\run_cleanup.bat
REM
REM  2. UPDATE THE PATH BELOW to match your actual project location
REM     (change E:\Online test\online_test_platform if different)
REM
REM  3. Open Windows Task Scheduler:
REM     Press Windows key → type "Task Scheduler" → Open
REM
REM  4. Right side panel → "Create Basic Task"
REM     Name:        EduTest Daily Cleanup
REM     Description: Deletes old EduTest student data per retention policy
REM
REM  5. Trigger: Daily
REM     Start time: 11:00 PM
REM
REM  6. Action: Start a program
REM     Browse to this .bat file
REM
REM  7. Finish → then right-click the task → Properties → General
REM     Check: "Run whether user is logged in or not"
REM     This makes it run even when your screen is locked.
REM
REM  8. That's it. Check cleanup_log.txt the next morning to
REM     confirm it ran correctly.
REM ═══════════════════════════════════════════════════════════════

REM ── UPDATE THIS PATH to your actual project folder ──
cd /d "E:\Online test\online_test_platform"

REM ── Activate the virtual environment ──
call onlinetestvenv\Scripts\activate.bat

REM ── Run the cleanup command ──
REM  The >> appends each run's output to cleanup_log.txt
REM  2>&1 means errors are also written to the log (not silently lost)
echo. >> cleanup_log.txt
echo ════════════════════════════════════════ >> cleanup_log.txt
echo EduTest Cleanup — %DATE% %TIME% >> cleanup_log.txt
echo ════════════════════════════════════════ >> cleanup_log.txt
python manage.py cleanup_old_submissions >> cleanup_log.txt 2>&1

REM ── Done ──
echo Cleanup completed. See cleanup_log.txt for details.
