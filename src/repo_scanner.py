import os
import git
from datetime import datetime, timedelta
from typing import List, Dict, Any


class RepositoryScanner:
    def __init__(self, repo_paths: List[str]):
        self.repo_paths = repo_paths
        
    def scan_repositories(self, days_back: int = 1) -> Dict[str, Any]:
        """Scan all configured repositories for recent changes"""
        since_date = datetime.now() - timedelta(days=days_back)
        results = {}
        
        for repo_path in self.repo_paths:
            if not os.path.exists(repo_path):
                print(f"Repository path not found: {repo_path}")
                continue
                
            try:
                repo_data = self._scan_single_repo(repo_path, since_date)
                if repo_data:
                    results[repo_path] = repo_data
            except Exception as e:
                print(f"Error scanning repository {repo_path}: {e}")
                continue
                
        return results
    
    def _scan_single_repo(self, repo_path: str, since_date: datetime) -> Dict[str, Any]:
        """Scan a single repository for changes"""
        try:
            repo = git.Repo(repo_path)
        except git.InvalidGitRepositoryError:
            print(f"Invalid git repository: {repo_path}")
            return None
            
        repo_name = os.path.basename(repo_path)
        
        # Get recent commits
        commits = self._get_recent_commits(repo, since_date)
        
        # Get current branch
        try:
            current_branch = repo.active_branch.name
        except:
            current_branch = "detached HEAD"
            
        # Get uncommitted changes
        uncommitted = self._get_uncommitted_changes(repo)
        
        # Get stashed changes
        stashes = self._get_stashes(repo)
        
        return {
            'name': repo_name,
            'path': repo_path,
            'current_branch': current_branch,
            'commits': commits,
            'uncommitted_changes': uncommitted,
            'stashes': stashes,
            'remote_url': self._get_remote_url(repo)
        }
    
    def _get_recent_commits(self, repo: git.Repo, since_date: datetime) -> List[Dict[str, Any]]:
        """Get commits since the specified date"""
        commits = []
        
        try:
            for commit in repo.iter_commits(since=since_date.strftime('%Y-%m-%d')):
                # Only include commits by the current user (based on git config)
                try:
                    git_user = repo.config_reader().get_value("user", "email")
                    if commit.author.email == git_user:
                        commits.append({
                            'sha': commit.hexsha[:8],
                            'message': commit.message.strip(),
                            'author': commit.author.name,
                            'date': commit.committed_datetime.isoformat(),
                            'files_changed': len(commit.stats.files),
                            'insertions': commit.stats.total['insertions'],
                            'deletions': commit.stats.total['deletions']
                        })
                except:
                    # If we can't get git user config, include all commits
                    commits.append({
                        'sha': commit.hexsha[:8],
                        'message': commit.message.strip(),
                        'author': commit.author.name,
                        'date': commit.committed_datetime.isoformat(),
                        'files_changed': len(commit.stats.files),
                        'insertions': commit.stats.total['insertions'],
                        'deletions': commit.stats.total['deletions']
                    })
        except Exception as e:
            print(f"Error getting commits: {e}")
            
        return commits
    
    def _get_uncommitted_changes(self, repo: git.Repo) -> Dict[str, Any]:
        """Get uncommitted changes in the repository"""
        try:
            # Modified files
            modified_files = [item.a_path for item in repo.index.diff(None)]
            
            # Staged files
            staged_files = [item.a_path for item in repo.index.diff("HEAD")]
            
            # Untracked files
            untracked_files = repo.untracked_files
            
            return {
                'modified_files': modified_files,
                'staged_files': staged_files,
                'untracked_files': list(untracked_files),
                'has_changes': bool(modified_files or staged_files or untracked_files)
            }
        except Exception as e:
            print(f"Error getting uncommitted changes: {e}")
            return {
                'modified_files': [],
                'staged_files': [],
                'untracked_files': [],
                'has_changes': False
            }
    
    def _get_stashes(self, repo: git.Repo) -> List[Dict[str, Any]]:
        """Get information about stashed changes"""
        stashes = []
        try:
            for i, stash in enumerate(repo.git.stash('list').split('\n')):
                if stash.strip():
                    stashes.append({
                        'index': i,
                        'description': stash.strip()
                    })
        except Exception as e:
            print(f"Error getting stashes: {e}")
            
        return stashes
    
    def _get_remote_url(self, repo: git.Repo) -> str:
        """Get the remote URL of the repository"""
        try:
            return repo.remotes.origin.url
        except:
            return "No remote configured"