import os
import yaml
from datetime import datetime, timedelta
from typing import Dict, Any, List
from pathlib import Path
from dotenv import load_dotenv

from github_collector import GitHubPRCollector
from repo_scanner import RepositoryScanner
from summary_generator import SummaryGenerator


class WorkLogger:
    def __init__(self, config_path: str = None):
        # Load environment variables
        load_dotenv()
        
        # Load configuration
        if config_path is None:
            config_path = os.path.join(os.path.dirname(__file__), '..', 'config', 'config.yaml')
        
        with open(config_path, 'r') as f:
            self.config = yaml.safe_load(f)
        
        # Initialize components
        github_token = os.getenv('GITHUB_TOKEN')
        anthropic_key = os.getenv('ANTHROPIC_API_KEY')
        
        if not github_token:
            raise ValueError("GITHUB_TOKEN environment variable is required")
        
        self.github_collector = GitHubPRCollector(
            github_token=github_token,
            username=self.config['github']['username']
        )
        
        self.repo_scanner = RepositoryScanner(
            repo_paths=self.config['repositories']
        )
        
        # Summary generator (Claude API is optional)
        if anthropic_key:
            self.summary_generator = SummaryGenerator(anthropic_key)
        else:
            print("Warning: ANTHROPIC_API_KEY not found. Using basic summary generation.")
            self.summary_generator = SummaryGenerator(None)
        
        self.worklogs_dir = self.config['output']['worklogs_dir']
        self.days_to_check_back = self.config['settings']['days_to_check_back']
        
    def run(self, target_date: datetime = None, force: bool = False):
        """Run the worklogger for a specific date or today"""
        if target_date is None:
            target_date = datetime.now()
        
        # Check if we need to run for multiple days (fallback mechanism)
        days_to_process = self._get_missing_days(target_date)
        
        if not days_to_process and not force:
            print(f"Work log for {target_date.strftime('%Y-%m-%d')} already exists. Use --force to regenerate.")
            return
        
        # Process each missing day
        for date_to_process in days_to_process:
            print(f"Processing work log for {date_to_process.strftime('%Y-%m-%d')}...")
            self._process_single_day(date_to_process)
            
    def _get_missing_days(self, end_date: datetime) -> List[datetime]:
        """Get list of days that don't have work logs"""
        missing_days = []
        
        for i in range(self.days_to_check_back):
            check_date = end_date - timedelta(days=i)
            log_file_path = self._get_log_file_path(check_date)
            
            if not os.path.exists(log_file_path):
                missing_days.append(check_date)
        
        return sorted(missing_days)
    
    def _process_single_day(self, target_date: datetime):
        """Process work log for a single day"""
        try:
            # Collect GitHub PR data
            print("Collecting GitHub PR data...")
            pr_data = self.github_collector.get_recent_prs(days_back=1)
            
            # Filter PRs for the specific date
            pr_data = self._filter_prs_by_date(pr_data, target_date)
            
            # Scan local repositories
            print("Scanning local repositories...")
            repo_data = self.repo_scanner.scan_repositories(days_back=1)
            
            # Filter repo data for the specific date
            repo_data = self._filter_repo_data_by_date(repo_data, target_date)
            
            # Generate summary
            print("Generating summary...")
            summary = self.summary_generator.generate_daily_summary(
                pr_data=pr_data,
                repo_data=repo_data,
                date=target_date
            )
            
            # Save to file
            self._save_work_log(summary, target_date)
            print(f"Work log saved for {target_date.strftime('%Y-%m-%d')}")
            
        except Exception as e:
            print(f"Error processing work log for {target_date.strftime('%Y-%m-%d')}: {e}")
    
    def _filter_prs_by_date(self, pr_data: List[Dict[str, Any]], target_date: datetime) -> List[Dict[str, Any]]:
        """Filter PRs to only include those relevant to the target date"""
        filtered_prs = []
        target_date_str = target_date.strftime('%Y-%m-%d')
        
        for pr in pr_data:
            pr_created_date = pr['created_at'][:10]  # Get YYYY-MM-DD part
            pr_updated_date = pr['updated_at'][:10] if pr['updated_at'] else None
            
            if pr_created_date == target_date_str or pr_updated_date == target_date_str:
                filtered_prs.append(pr)
        
        return filtered_prs
    
    def _filter_repo_data_by_date(self, repo_data: Dict[str, Any], target_date: datetime) -> Dict[str, Any]:
        """Filter repository data to only include changes relevant to the target date"""
        filtered_repo_data = {}
        target_date_str = target_date.strftime('%Y-%m-%d')
        
        for repo_path, repo_info in repo_data.items():
            filtered_repo_info = repo_info.copy()
            
            # Filter commits by date
            filtered_commits = []
            for commit in repo_info['commits']:
                commit_date = commit['date'][:10]  # Get YYYY-MM-DD part
                if commit_date == target_date_str:
                    filtered_commits.append(commit)
            
            filtered_repo_info['commits'] = filtered_commits
            
            # Only include repos that have activity on the target date
            if (filtered_commits or 
                (target_date.date() == datetime.now().date() and 
                 repo_info['uncommitted_changes']['has_changes'])):
                filtered_repo_data[repo_path] = filtered_repo_info
        
        return filtered_repo_data
    
    def _get_log_file_path(self, date: datetime) -> str:
        """Get the file path for a work log"""
        year = date.strftime('%Y')
        month = date.strftime('%m')
        day = date.strftime('%Y-%m-%d')
        
        log_dir = os.path.join(self.worklogs_dir, year, month)
        return os.path.join(log_dir, f"{day}.md")
    
    def _save_work_log(self, content: str, date: datetime):
        """Save work log to file"""
        file_path = self._get_log_file_path(date)
        
        # Create directory if it doesn't exist
        os.makedirs(os.path.dirname(file_path), exist_ok=True)
        
        # Write the content
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write(content)
    
    def get_recent_logs(self, days: int = 7) -> List[str]:
        """Get paths to recent work logs"""
        log_files = []
        
        for i in range(days):
            date = datetime.now() - timedelta(days=i)
            log_file = self._get_log_file_path(date)
            if os.path.exists(log_file):
                log_files.append(log_file)
        
        return log_files