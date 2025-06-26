#!/usr/bin/env python3
"""
WorkLogger - Daily work activity tracker
Collects GitHub PRs and local repository changes to generate daily work summaries
"""

import argparse
import sys
from datetime import datetime, timedelta
from worklogger import WorkLogger


def main():
    parser = argparse.ArgumentParser(description='Generate daily work logs from GitHub PRs and local repo changes')
    
    parser.add_argument(
        '--date', 
        type=str, 
        help='Date to generate log for (YYYY-MM-DD format). Defaults to today.'
    )
    
    parser.add_argument(
        '--days-back', 
        type=int, 
        default=1,
        help='Number of days back to check for missing logs (default: 1)'
    )
    
    parser.add_argument(
        '--force', 
        action='store_true',
        help='Force regeneration of existing logs'
    )
    
    parser.add_argument(
        '--config', 
        type=str,
        help='Path to configuration file'
    )
    
    parser.add_argument(
        '--list-recent', 
        type=int,
        help='List recent work logs (specify number of days)'
    )
    
    parser.add_argument(
        '--check-missing',
        action='store_true',
        help='Check for missing work logs without generating them'
    )
    
    args = parser.parse_args()
    
    try:
        # Initialize WorkLogger
        worklogger = WorkLogger(config_path=args.config)
        
        # Handle different modes
        if args.list_recent:
            list_recent_logs(worklogger, args.list_recent)
            return
            
        if args.check_missing:
            check_missing_logs(worklogger)
            return
        
        # Parse target date
        if args.date:
            try:
                target_date = datetime.strptime(args.date, '%Y-%m-%d')
            except ValueError:
                print("Error: Date must be in YYYY-MM-DD format")
                sys.exit(1)
        else:
            target_date = datetime.now()
        
        # Update days to check back if specified
        if args.days_back != 1:
            worklogger.days_to_check_back = args.days_back
        
        # Run the worklogger
        worklogger.run(target_date=target_date, force=args.force)
        
    except KeyboardInterrupt:
        print("\nOperation cancelled by user")
        sys.exit(1)
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)


def list_recent_logs(worklogger: WorkLogger, days: int):
    """List recent work log files"""
    print(f"Recent work logs (last {days} days):")
    
    log_files = worklogger.get_recent_logs(days)
    
    if not log_files:
        print("No work logs found")
        return
    
    for log_file in log_files:
        # Extract date from filename
        filename = log_file.split('/')[-1]
        date_str = filename.replace('.md', '')
        print(f"  {date_str}: {log_file}")


def check_missing_logs(worklogger: WorkLogger):
    """Check for missing work logs"""
    print("Checking for missing work logs...")
    
    missing_days = worklogger._get_missing_days(datetime.now())
    
    if not missing_days:
        print("No missing work logs found")
        return
    
    print(f"Found {len(missing_days)} missing work log(s):")
    for date in missing_days:
        print(f"  {date.strftime('%Y-%m-%d')}")
    
    print(f"\nRun without --check-missing to generate these logs")


if __name__ == "__main__":
    main()