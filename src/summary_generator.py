import os
import json
from datetime import datetime
from typing import Dict, Any, List
from anthropic import Anthropic


class SummaryGenerator:
    def __init__(self, anthropic_api_key: str):
        self.client = Anthropic(api_key=anthropic_api_key)
        
    def generate_daily_summary(self, pr_data: List[Dict[str, Any]], 
                             repo_data: Dict[str, Any], 
                             date: datetime) -> str:
        """Generate a comprehensive daily work summary using Claude"""
        
        # Prepare the data for Claude
        work_data = {
            'date': date.strftime('%Y-%m-%d'),
            'github_prs': pr_data,
            'repositories': repo_data
        }
        
        # Create the prompt for Claude
        prompt = self._create_summary_prompt(work_data)
        
        try:
            # Call Claude API
            message = self.client.messages.create(
                model="claude-3-sonnet-20240229",
                max_tokens=2000,
                temperature=0.3,
                messages=[
                    {
                        "role": "user",
                        "content": prompt
                    }
                ]
            )
            
            # Extract the summary from Claude's response
            summary = message.content[0].text
            
            # Format as markdown
            return self._format_as_markdown(summary, date, work_data)
            
        except Exception as e:
            print(f"Error generating summary with Claude: {e}")
            # Fallback to basic summary
            return self._generate_basic_summary(work_data, date)
    
    def _create_summary_prompt(self, work_data: Dict[str, Any]) -> str:
        """Create a detailed prompt for Claude to generate work summary"""
        
        data_json = json.dumps(work_data, indent=2, default=str)
        
        prompt = f"""
Please analyze the following work data and create a concise, professional daily work summary. 

Work Data:
{data_json}

Please provide a summary that includes:

1. **Key Activities**: What were the main things worked on today?
2. **GitHub PRs**: Summary of pull requests created, updated, or reviewed
3. **Code Changes**: Notable commits, file changes, and development progress
4. **Progress**: What was accomplished and what's in progress
5. **Insights**: Any patterns, challenges, or notable achievements

Format the response as clean, readable text (not markdown) that can be easily inserted into a markdown document. Keep it concise but informative, focusing on the most important work activities.

If there's minimal activity, just provide a brief note about the day's work status.
"""
        return prompt
    
    def _format_as_markdown(self, claude_summary: str, date: datetime, work_data: Dict[str, Any]) -> str:
        """Format the final markdown document"""
        
        # Count totals for header
        total_prs = len(work_data['github_prs'])
        total_repos_with_changes = len([r for r in work_data['repositories'].values() 
                                      if r['commits'] or r['uncommitted_changes']['has_changes']])
        
        markdown = f"""# Work Log - {date.strftime('%A, %B %d, %Y')}

## Summary
{claude_summary}

## Statistics
- **GitHub PRs**: {total_prs}
- **Repositories with Activity**: {total_repos_with_changes}
- **Generated**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

---

## Detailed Activity

### GitHub Pull Requests ({total_prs})
"""
        
        if work_data['github_prs']:
            for pr in work_data['github_prs']:
                status_emoji = "🟢" if pr['state'] == 'open' else "🔴" if pr['state'] == 'closed' else "🟡"
                draft_text = " (Draft)" if pr.get('draft') else ""
                
                markdown += f"""
#### {status_emoji} [{pr['title']}]({pr['url']}){draft_text}
- **Repository**: {pr['repository']}
- **Changes**: +{pr['additions']} -{pr['deletions']} lines, {pr['changed_files']} files
- **Created**: {pr['created_at'][:10]}
- **Updated**: {pr['updated_at'][:10] if pr['updated_at'] else 'N/A'}
"""
                if pr['body']:
                    markdown += f"- **Description**: {pr['body'][:200]}{'...' if len(pr['body']) > 200 else ''}\n"
        else:
            markdown += "\nNo GitHub PRs found for this period.\n"
        
        markdown += "\n### Local Repository Activity\n"
        
        if work_data['repositories']:
            for repo_path, repo in work_data['repositories'].items():
                markdown += f"\n#### 📁 {repo['name']}\n"
                markdown += f"- **Path**: `{repo_path}`\n"
                markdown += f"- **Branch**: {repo['current_branch']}\n"
                
                if repo['commits']:
                    markdown += f"- **Recent Commits** ({len(repo['commits'])}):\n"
                    for commit in repo['commits'][:5]:  # Show max 5 commits
                        markdown += f"  - `{commit['sha']}` {commit['message'][:80]}{'...' if len(commit['message']) > 80 else ''}\n"
                        markdown += f"    *{commit['date'][:10]} • +{commit['insertions']} -{commit['deletions']} lines*\n"
                
                changes = repo['uncommitted_changes']
                if changes['has_changes']:
                    markdown += "- **Uncommitted Changes**:\n"
                    if changes['staged_files']:
                        markdown += f"  - Staged: {', '.join(changes['staged_files'][:10])}\n"
                    if changes['modified_files']:
                        markdown += f"  - Modified: {', '.join(changes['modified_files'][:10])}\n"
                    if changes['untracked_files']:
                        markdown += f"  - Untracked: {', '.join(changes['untracked_files'][:10])}\n"
                
                if repo['stashes']:
                    markdown += f"- **Stashes**: {len(repo['stashes'])} stashed changes\n"
        else:
            markdown += "\nNo local repository activity found.\n"
        
        return markdown
    
    def _generate_basic_summary(self, work_data: Dict[str, Any], date: datetime) -> str:
        """Generate a basic summary without Claude API"""
        
        total_prs = len(work_data['github_prs'])
        total_commits = sum(len(repo['commits']) for repo in work_data['repositories'].values())
        repos_with_changes = len([r for r in work_data['repositories'].values() 
                                if r['commits'] or r['uncommitted_changes']['has_changes']])
        
        if total_prs == 0 and total_commits == 0 and repos_with_changes == 0:
            summary = "No significant development activity recorded for this day."
        else:
            summary = f"Development activity included {total_prs} GitHub PR{'s' if total_prs != 1 else ''}, "
            summary += f"{total_commits} commit{'s' if total_commits != 1 else ''} across {repos_with_changes} "
            summary += f"repositor{'ies' if repos_with_changes != 1 else 'y'}."
        
        return self._format_as_markdown(summary, date, work_data)