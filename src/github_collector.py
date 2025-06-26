from datetime import datetime, timedelta
from typing import List, Dict, Any
from github import Github
import os


class GitHubPRCollector:
    def __init__(self, github_token: str, username: str):
        self.github = Github(github_token)
        self.username = username
        
    def get_recent_prs(self, days_back: int = 1) -> List[Dict[str, Any]]:
        """Get PRs created or updated in the last N days"""
        user = self.github.get_user(self.username)
        since_date = datetime.now() - timedelta(days=days_back)
        
        prs = []
        
        # Get all repositories the user has access to
        for repo in user.get_repos():
            try:
                # Get PRs from this repository
                repo_prs = repo.get_pulls(state='all', sort='updated', direction='desc')
                
                for pr in repo_prs:
                    # Check if PR was created or updated within our timeframe
                    if (pr.created_at >= since_date or 
                        (pr.updated_at and pr.updated_at >= since_date)):
                        
                        # Only include PRs by the user
                        if pr.user.login == self.username:
                            prs.append({
                                'title': pr.title,
                                'url': pr.html_url,
                                'repository': repo.full_name,
                                'state': pr.state,
                                'created_at': pr.created_at.isoformat(),
                                'updated_at': pr.updated_at.isoformat() if pr.updated_at else None,
                                'body': pr.body or '',
                                'draft': pr.draft,
                                'number': pr.number,
                                'additions': pr.additions,
                                'deletions': pr.deletions,
                                'changed_files': pr.changed_files
                            })
                            
            except Exception as e:
                print(f"Error accessing repository {repo.full_name}: {e}")
                continue
                
        return sorted(prs, key=lambda x: x['updated_at'] or x['created_at'], reverse=True)
    
    def get_pr_reviews_and_comments(self, pr_data: Dict[str, Any]) -> Dict[str, Any]:
        """Get additional details about PR reviews and comments"""
        try:
            repo_name = pr_data['repository']
            pr_number = pr_data['number']
            
            repo = self.github.get_repo(repo_name)
            pr = repo.get_pull(pr_number)
            
            reviews = []
            for review in pr.get_reviews():
                reviews.append({
                    'user': review.user.login,
                    'state': review.state,
                    'body': review.body or '',
                    'submitted_at': review.submitted_at.isoformat() if review.submitted_at else None
                })
            
            comments = []
            for comment in pr.get_issue_comments():
                comments.append({
                    'user': comment.user.login,
                    'body': comment.body,
                    'created_at': comment.created_at.isoformat()
                })
            
            return {
                'reviews': reviews,
                'comments': comments
            }
            
        except Exception as e:
            print(f"Error getting PR details: {e}")
            return {'reviews': [], 'comments': []}