# WorkLogger

A Python tool to automatically track daily work progress by collecting GitHub PRs and local repository changes.

## Setup

1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

2. Configure your settings in `config/config.yaml`

3. Set up environment variables:
   ```bash
   export GITHUB_TOKEN=your_github_token
   ```

## Usage

```bash
python src/main.py
```

## Features

- Tracks open GitHub PRs from your account
- Monitors local repository changes
- Generates daily markdown summaries
- Fallback mechanism for missed days
- Automatic scheduling support