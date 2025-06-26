#!/bin/bash

# WorkLogger Scheduler Setup Script
# This script helps set up automatic daily work logging

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORKLOGGER_PATH="$SCRIPT_DIR/src/main.py"

echo "WorkLogger Scheduler Setup"
echo "=========================="
echo
echo "This script will help you set up automatic daily work logging."
echo "The WorkLogger will run daily and check for missed days automatically."
echo

# Check if running on macOS or Linux
if [[ "$OSTYPE" == "darwin"* ]]; then
    SCHEDULER="launchd"
    echo "Detected macOS - will use launchd for scheduling"
elif [[ "$OSTYPE" == "linux-gnu"* ]]; then
    SCHEDULER="cron"
    echo "Detected Linux - will use cron for scheduling"
else
    echo "Unsupported operating system: $OSTYPE"
    exit 1
fi

echo
echo "WorkLogger path: $WORKLOGGER_PATH"
echo

# Verify WorkLogger exists
if [ ! -f "$WORKLOGGER_PATH" ]; then
    echo "Error: WorkLogger not found at $WORKLOGGER_PATH"
    exit 1
fi

# Setup for macOS (launchd)
if [ "$SCHEDULER" = "launchd" ]; then
    PLIST_NAME="com.worklogger.daily"
    PLIST_PATH="$HOME/Library/LaunchAgents/$PLIST_NAME.plist"
    
    echo "Creating launchd plist file at: $PLIST_PATH"
    
    cat > "$PLIST_PATH" << EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>$PLIST_NAME</string>
    <key>ProgramArguments</key>
    <array>
        <string>/usr/bin/python3</string>
        <string>$WORKLOGGER_PATH</string>
        <string>--days-back</string>
        <string>7</string>
    </array>
    <key>StartCalendarInterval</key>
    <dict>
        <key>Hour</key>
        <integer>0</integer>
        <key>Minute</key>
        <integer>5</integer>
    </dict>
    <key>RunAtLoad</key>
    <false/>
    <key>StandardOutPath</key>
    <string>$HOME/Library/Logs/worklogger.log</string>
    <key>StandardErrorPath</key>
    <string>$HOME/Library/Logs/worklogger_error.log</string>
</dict>
</plist>
EOF

    echo "Loading launchd job..."
    launchctl load "$PLIST_PATH"
    
    echo
    echo "✅ WorkLogger scheduled successfully!"
    echo "   - Runs daily at 00:05 (5 minutes after midnight)"
    echo "   - Checks back 7 days for missed logs"
    echo "   - Logs saved to: ~/Library/Logs/worklogger.log"
    echo
    echo "To manage the scheduled job:"
    echo "   View status: launchctl list | grep worklogger"
    echo "   Stop: launchctl unload $PLIST_PATH"
    echo "   Start: launchctl load $PLIST_PATH"

# Setup for Linux (cron)
elif [ "$SCHEDULER" = "cron" ]; then
    CRON_ENTRY="5 0 * * * /usr/bin/python3 $WORKLOGGER_PATH --days-back 7 >> $HOME/worklogger.log 2>&1"
    
    echo "Adding cron job..."
    
    # Add to crontab
    (crontab -l 2>/dev/null; echo "$CRON_ENTRY") | crontab -
    
    echo
    echo "✅ WorkLogger scheduled successfully!"
    echo "   - Runs daily at 00:05 (5 minutes after midnight)"
    echo "   - Checks back 7 days for missed logs"
    echo "   - Logs saved to: ~/worklogger.log"
    echo
    echo "To manage the scheduled job:"
    echo "   View cron jobs: crontab -l"
    echo "   Edit cron jobs: crontab -e"
fi

echo
echo "📝 Don't forget to:"
echo "   1. Set up your environment variables (.env file)"
echo "   2. Configure repositories in config/config.yaml"
echo "   3. Install dependencies: pip install -r requirements.txt"
echo
echo "You can test the WorkLogger manually by running:"
echo "   python3 $WORKLOGGER_PATH --check-missing"