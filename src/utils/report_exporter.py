"""
Report Export Utilities
Generate HTML and Markdown reports from AI interpretations
"""

import os
from datetime import datetime
import markdown

def generate_html_report(title: str, content: str, chart_html: str = None) -> str:
    """Generate a styled HTML report from markdown content."""
    
    # Convert markdown to HTML
    html_content = markdown.markdown(content, extensions=['tables', 'fenced_code'])
    
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    
    html_template = f"""
<!DOCTYPE html>
<html lang="zh-TW">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{title} - AI 分析報告</title>
    <style>
        :root {{
            --primary: #667EEA;
            --primary-dark: #5A67D8;
            --bg-dark: #1a1a2e;
            --bg-card: #16213e;
            --text: #e4e6eb;
            --text-secondary: #b0b3b8;
        }}
        
        * {{
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }}
        
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Noto Sans TC', sans-serif;
            background: linear-gradient(135deg, var(--bg-dark) 0%, #0f0f23 100%);
            color: var(--text);
            line-height: 1.8;
            min-height: 100vh;
            padding: 40px 20px;
        }}
        
        .container {{
            max-width: 900px;
            margin: 0 auto;
        }}
        
        .header {{
            text-align: center;
            margin-bottom: 40px;
            padding-bottom: 30px;
            border-bottom: 1px solid rgba(102, 126, 234, 0.3);
        }}
        
        .header h1 {{
            font-size: 2rem;
            background: linear-gradient(135deg, var(--primary) 0%, #764ba2 100%);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            background-clip: text;
            margin-bottom: 10px;
        }}
        
        .header .timestamp {{
            color: var(--text-secondary);
            font-size: 0.9rem;
        }}
        
        .header .badge {{
            display: inline-block;
            background: rgba(102, 126, 234, 0.2);
            color: var(--primary);
            padding: 4px 12px;
            border-radius: 20px;
            font-size: 0.8rem;
            margin-top: 10px;
        }}
        
        .content {{
            background: var(--bg-card);
            border-radius: 16px;
            padding: 40px;
            box-shadow: 0 8px 32px rgba(0, 0, 0, 0.3);
            border: 1px solid rgba(102, 126, 234, 0.1);
        }}
        
        .content h1, .content h2, .content h3 {{
            color: var(--primary);
            margin-top: 24px;
            margin-bottom: 16px;
        }}
        
        .content h1 {{ font-size: 1.6rem; }}
        .content h2 {{ font-size: 1.4rem; }}
        .content h3 {{ font-size: 1.2rem; }}
        
        .content p {{
            margin-bottom: 16px;
            color: var(--text);
        }}
        
        .content ul, .content ol {{
            margin: 16px 0;
            padding-left: 24px;
        }}
        
        .content li {{
            margin-bottom: 8px;
        }}
        
        .content strong {{
            color: #fff;
        }}
        
        .content code {{
            background: rgba(102, 126, 234, 0.15);
            color: #a78bfa;
            padding: 2px 6px;
            border-radius: 4px;
            font-family: 'SF Mono', Monaco, monospace;
            font-size: 0.9em;
        }}
        
        .content pre {{
            background: #0d1117;
            border-radius: 8px;
            padding: 16px;
            overflow-x: auto;
            margin: 16px 0;
        }}
        
        .content pre code {{
            background: none;
            padding: 0;
        }}
        
        .content table {{
            width: 100%;
            border-collapse: collapse;
            margin: 20px 0;
        }}
        
        .content th, .content td {{
            padding: 12px;
            text-align: left;
            border-bottom: 1px solid rgba(255, 255, 255, 0.1);
        }}
        
        .content th {{
            background: rgba(102, 126, 234, 0.2);
            color: var(--primary);
            font-weight: 600;
        }}
        
        .content tr:hover {{
            background: rgba(102, 126, 234, 0.05);
        }}
        
        .chart-container {{
            margin: 30px 0;
            border-radius: 12px;
            overflow: hidden;
        }}
        
        .footer {{
            text-align: center;
            margin-top: 40px;
            padding-top: 20px;
            border-top: 1px solid rgba(102, 126, 234, 0.2);
            color: var(--text-secondary);
            font-size: 0.85rem;
        }}
        
        @media print {{
            body {{
                background: white;
                color: #333;
            }}
            .content {{
                box-shadow: none;
                border: 1px solid #ddd;
            }}
            .header h1 {{
                background: none;
                -webkit-text-fill-color: var(--primary);
                color: var(--primary);
            }}
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>📊 {title}</h1>
            <div class="timestamp">生成時間：{timestamp}</div>
            <span class="badge">🤖 AI 專業分析報告</span>
        </div>
        
        <div class="content">
            {f'<div class="chart-container">{chart_html}</div>' if chart_html else ''}
            {html_content}
        </div>
        
        <div class="footer">
            <p>Powered by Document LLM Agent | AI 驅動的數據分析平台</p>
        </div>
    </div>
</body>
</html>
"""
    return html_template


def generate_markdown_report(title: str, content: str) -> str:
    """Generate a markdown report."""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    
    md_template = f"""# 📊 {title}

> 生成時間：{timestamp}
> 類型：AI 專業分析報告

---

{content}

---

*Powered by Document LLM Agent*
"""
    return md_template


def save_report(content: str, filename: str, folder: str = "reports") -> str:
    """Save report to file and return the path."""
    if not os.path.exists(folder):
        os.makedirs(folder)
    
    filepath = os.path.join(folder, filename)
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(content)
    
    return filepath
