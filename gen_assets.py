# -*- coding: utf-8 -*-
"""把 web/ 下的 index.html / app.js / styles.css 打进 web_assets.py，方便 onefile 打包。"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(HERE, "web")
FILES = ["index.html", "app.js", "styles.css"]

parts = ['# -*- coding: utf-8 -*-', '# 自动生成：python gen_assets.py（不要手改）', 'ASSETS = {']
for name in FILES:
    with open(os.path.join(WEB, name), "r", encoding="utf-8") as f:
        content = f.read()
    parts.append(f'    "{name}": {json.dumps(content, ensure_ascii=False)},')
parts.append('}')

out = os.path.join(HERE, "web_assets.py")
with open(out, "w", encoding="utf-8") as f:
    f.write("\n".join(parts) + "\n")
print("written", out, os.path.getsize(out), "bytes")