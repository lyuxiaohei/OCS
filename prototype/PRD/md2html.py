# -*- coding: utf-8 -*-
"""通用 PRD Markdown → 独立发布的单文件 HTML 阅读版(内联 mermaid)。

用法(输出到 md 同目录、同名 .html):
    python md2html.py <src.md> [<src2.md> ...]      # 批量或单个
    python md2html.py <src.md> [dst.html]           # 指定输出

红线(沿用 客服工单/md2html.py,生成后由脚本自身断言):
  1. 内联 mermaid 的 <script> 区不得出现字面量 </body> — 统一转义为 <\\x2Fbody>
     (托管平台按 </body> 注入脚本,脚本内出现字面量会注入错位,页面底部出现源码乱码)。
     校验:整个文件只剩 1 处 </body>,且位于文件末尾的真实闭合标签处。
  2. 右下角保留「返回原型」按钮 <a href="../index.html">,fixed 定位(沿用现有阅读版约定,
     部署到 prd/ 下时指向站点根,不要改成 ../../index.html)。
"""
import io
import os
import re
import sys
import tempfile
from datetime import date
from pathlib import Path

import markdown

sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

BASE = Path(__file__).resolve().parent
TODAY = date.today().isoformat()


def find_mermaid_js():
    candidates = [
        Path(os.environ['MERMAID_JS']) if os.environ.get('MERMAID_JS') else None,
        BASE / 'mermaid.min.js',                      # 推荐:与脚本同目录
        BASE / '客服工单' / 'mermaid.min.js',          # 已有阅读版的存量位置
        Path(tempfile.gettempdir()) / 'mermaid.min.js',
    ]
    for p in candidates:
        if p and p.is_file():
            return p
    raise SystemExit(
        '找不到 mermaid.min.js,请放到脚本同目录: ' + str(BASE / 'mermaid.min.js'))


MERMAID_JS = io.open(find_mermaid_js(), encoding='utf-8').read()
# 内联安全转义 1:字符串字面量中的 <!-- 会扰乱 HTML script 解析状态机,\x21 等价 ! 且字符串值不变
MERMAID_JS = MERMAID_JS.replace('"<!-->"', '"<\\x21-->"').replace('"<!---->"', '"<\\x21---->"')
assert '<!--' not in MERMAID_JS, '仍有未转义的 <!--'
# 内联安全转义 2(红线):字面量 </body> 会被托管平台误当页面结尾注入,\x2F 等价 / 且字符串值不变
MERMAID_JS = MERMAID_JS.replace('</body>', '<\\x2Fbody>')
assert '</body>' not in MERMAID_JS, '仍有未转义的 </body>'

CSS = '''
:root{--ink:#111827;--muted:#6b7280;--accent:#2563eb;--line:#e5e7eb;--soft:#f8fafc}
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:-apple-system,'Segoe UI','Microsoft YaHei',sans-serif;color:var(--ink);background:#fff;line-height:1.75;font-size:15px}
.page{max-width:960px;margin:0 auto;padding:48px 56px 72px}
h1{font-size:26px;margin:8px 0 20px;letter-spacing:.01em}
h2{font-size:20px;margin:40px 0 14px;padding-bottom:8px;border-bottom:2px solid var(--ink)}
h3{font-size:16px;margin:26px 0 10px;padding-left:10px;border-left:4px solid var(--accent)}
h4{font-size:14.5px;margin:20px 0 8px;color:#374151}
p{margin:8px 0}
blockquote{margin:10px 0;padding:8px 16px;background:var(--soft);border-left:3px solid #94a3b8;color:#374151;border-radius:0 6px 6px 0}
blockquote p{margin:4px 0}
table{border-collapse:collapse;width:100%;margin:14px 0;font-size:13.5px}
th{background:#1f3864;color:#fff;font-weight:600;text-align:left;padding:8px 10px;border:1px solid #1f3864}
td{padding:7px 10px;border:1px solid var(--line);vertical-align:top}
tr:nth-child(even) td{background:#f9fafb}
img{max-width:100%;height:auto;border:1px solid var(--line);border-radius:8px;margin:12px 0;display:block}
details{border:1px solid var(--line);border-radius:8px;background:var(--soft);margin:12px 0;padding:0}
summary{cursor:pointer;padding:9px 14px;font-size:13px;color:var(--muted);user-select:none;list-style:none}
summary::before{content:'\\25B8  ';color:var(--accent)}
details[open] summary::before{content:'\\25BE  '}
details pre{margin:0 14px 14px}
pre{background:#f6f8fa;border:1px solid var(--line);border-radius:6px;padding:12px 14px;overflow-x:auto;font-size:12.5px;line-height:1.6}
code{font-family:Consolas,'Courier New',monospace}
p code,td code{background:#eef2f7;padding:1px 5px;border-radius:4px;font-size:12.5px}
ul,ol{margin:8px 0 8px 24px}
li{margin:4px 0}
hr{border:none;border-top:1px solid var(--line);margin:32px 0}
strong{color:#000}
.footer{margin-top:56px;padding-top:14px;border-top:1px solid var(--line);font-size:12px;color:var(--muted)}
details.toc ol{margin:6px 14px 14px 30px}
details.toc a{color:var(--accent);text-decoration:none}
details.toc a:hover{text-decoration:underline}
.mermaid{margin:14px 0;padding:12px;background:var(--soft);border:1px solid var(--line);border-radius:8px;text-align:center;overflow-x:auto}
@media print{.page{padding:0}h2{page-break-after:avoid}table,tr,img{page-break-inside:avoid}}
'''


# Python-Markdown 3.10 的已知缺陷:文本中出现非合法闭合标签的 "</"(如行内代码里的
# `val.replace(/</g, ...)`)时,会把后文一直当作 raw HTML 吞掉,导致正文被截断。
# 预处理:仅保留真正的闭合标签 </tag>,其余 "<" 先换成占位符,转换完成后再还原为 &lt;。
SAFE_CLOSE_TAG_RE = re.compile(r'</[A-Za-z][A-Za-z0-9-]*\s*>')
LT_PLACEHOLDER = '@@MD2HTML_LT@@'


def protect_stray_lt(text: str) -> str:
    assert LT_PLACEHOLDER not in text, '源文件包含占位符串: ' + LT_PLACEHOLDER
    out = []
    last = 0
    for m in re.finditer(r'</', text):
        if SAFE_CLOSE_TAG_RE.match(text, m.start()):
            continue
        out.append(text[last:m.start()])
        out.append(LT_PLACEHOLDER + '/')
        last = m.end()
    out.append(text[last:])
    return ''.join(out)


def convert(src: Path, dst: Path) -> None:
    md_text = io.open(src, encoding='utf-8').read()
    body = markdown.markdown(protect_stray_lt(md_text),
                             extensions=['tables', 'fenced_code', 'toc'])

    # mermaid 代码块 → <div class="mermaid">(mermaid startOnLoad 自动渲染;离线失败时显示源码)
    body = re.sub(
        r'<pre><code class="language-mermaid">([\s\S]*?)</code></pre>',
        lambda m: '<div class="mermaid">' + m.group(1) + '</div>',
        body,
    )
    # 其余代码块包 details 折叠
    body = re.sub(
        r'<pre><code(?: class="language-([\w-]+)")?>([\s\S]*?)</code></pre>',
        lambda m: ('<details><summary>代码 / 结构(' + (m.group(1) or 'text') + ')</summary><pre><code>'
                   + m.group(2) + '</code></pre></details>'),
        body,
    )
    body = body.replace(LT_PLACEHOLDER, '&lt;')

    # 标题取第一个一级标题,页脚带文件名与生成日期
    h1 = re.search(r'^# (.+)$', md_text, re.M)
    title = h1.group(1).strip() if h1 else src.stem
    footer = '%s · 生成于 %s · 由 Markdown 原稿生成,修订请改 md 后重新转换' % (src.stem, TODAY)

    # 页首折叠目录(从 h2 采集)
    toc_items = re.findall(r'<h2 id="([^"]+)">([\s\S]*?)</h2>', body)
    toc_html = ''.join(
        '<li><a href="#{0}">{1}</a></li>'.format(i, re.sub(r'<[^>]+>', '', t)) for i, t in toc_items
    )
    toc_block = ('<details class="toc"><summary>目录(点击展开,{0} 章)</summary><ol>{1}</ol></details>'
                 .format(len(toc_items), toc_html)) if toc_items else ''

    html = '''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>''' + title + '''</title>
<style>''' + CSS + '''</style>
</head>
<body><div class="page">
''' + toc_block + '''
''' + body + '''
<div class="footer">''' + footer + '''</div>
</div>
<script>''' + MERMAID_JS + '''</script>
<script>mermaid.initialize({startOnLoad:true,theme:'neutral',flowchart:{useMaxWidth:true}});</script>

<a href="../index.html" aria-label="返回原型" style="position:fixed;right:20px;bottom:56px;z-index:999;display:inline-flex;align-items:center;padding:7px 16px;border-radius:999px;background:#fff;border:1px solid #d0d3d9;color:#1f2329;font-size:12px;font-weight:600;text-decoration:none;cursor:pointer;box-shadow:0 2px 8px rgba(0,0,0,.10);transition:border-color .15s" onmouseover="this.style.borderColor='#1f2329'" onmouseout="this.style.borderColor='#d0d3d9'">返回原型</a>
</body>
</html>
'''

    # 生成后红线自检:全文件只剩末尾 1 处 </body>,且脚本内没有字面量漏网
    assert html.count('</body>') == 1, '红线失败: </body> 出现 %d 处' % html.count('</body>')
    assert html.rstrip().endswith('</body>\n</html>'), '红线失败: </body> 不在文件末尾'
    assert '<a href="../index.html"' in html, '红线失败: 缺少「返回原型」按钮'

    io.open(dst, 'w', encoding='utf-8', newline='\n').write(html)
    print('SRC:', src)
    print('SAVED:', dst)
    print('size:', round(len(html.encode('utf-8')) / 1024 / 1024, 2), 'MB |',
          '章节数:', len(toc_items), '| mermaid 块:', body.count('<div class="mermaid">'))


def main(argv):
    args = [a for a in argv[1:] if not a.startswith('-')]
    if not args:
        raise SystemExit(__doc__)
    if len(args) == 1:
        jobs = [(Path(args[0]).resolve(), None)]
    elif len(args) == 2 and args[1].lower().endswith('.html'):
        jobs = [(Path(args[0]).resolve(), Path(args[1]).resolve())]
    else:
        jobs = [(Path(a).resolve(), None) for a in args]

    for src, dst in jobs:
        if not src.is_file():
            raise SystemExit('找不到 Markdown 源文件: ' + str(src))
        convert(src, dst or src.with_suffix('.html'))


if __name__ == '__main__':
    main(sys.argv)
