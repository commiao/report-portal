#!/usr/bin/env python3
"""Generate the portal guide from the canonical Skill on a verified fleet-ops main commit."""
import argparse
import hashlib
import html
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import urlsplit

SKILL_ID = 'fleet-ops-domain-cert-maintenance-public'
SOURCE_ROOT = 'skills/' + SKILL_ID + '/references/'
DOCUMENTS = [('rules', 'rules.md', '统一规则'), ('manual', 'handbook.md', '使用手册')]
TOKEN = re.compile(r'`([^`\n]+)`|\*\*([^*\n]+)\*\*|\[([^]\n]+)\]\(([^)\s]+)\)')


def inline(text):
    result, pos = [], 0
    for match in TOKEN.finditer(text):
        result.append(html.escape(text[pos:match.start()]))
        code, bold, label, url = match.groups()
        if code is not None:
            result.append('<code>' + html.escape(code) + '</code>')
        elif bold is not None:
            result.append('<strong>' + html.escape(bold) + '</strong>')
        else:
            url = {'rules.md': '#rules', 'handbook.md': '#manual'}.get(url, url)
            parsed = urlsplit(url)
            safe = (url.startswith('#') and not parsed.scheme) or (
                parsed.scheme in ('https', 'http') and bool(parsed.netloc))
            result.append(('<a href="' + html.escape(url, quote=True) + '">' + html.escape(label) + '</a>')
                          if safe else html.escape(label))
        pos = match.end()
    result.append(html.escape(text[pos:]))
    return ''.join(result)


def cells(line):
    return [x.strip() for x in line.strip().strip('|').split('|')]


def markdown(text):
    """Render the documented subset; all source text is escaped, with no raw HTML."""
    lines, parts, i = text.splitlines(), [], 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        if line.startswith('```'):
            block, i = [], i + 1
            while i < len(lines) and not lines[i].startswith('```'):
                block.append(lines[i]); i += 1
            if i == len(lines):
                raise ValueError('Unclosed code block')
            parts.append('<pre><code>' + html.escape('\n'.join(block)) + '</code></pre>'); i += 1
            continue
        heading = re.match(r'^(#{1,3})\s+(.+)$', line)
        if heading:
            level = min(len(heading[1]) + 1, 4)
            parts.append('<h%d>%s</h%d>' % (level, inline(heading[2]), level)); i += 1
            continue
        if (i + 1 < len(lines) and '|' in line and '|' in lines[i + 1] and
                all(re.fullmatch(r':?-{3,}:?', c) for c in cells(lines[i + 1]))):
            head = cells(line); i += 2; rows = []
            while i < len(lines) and lines[i].strip().startswith('|'):
                row = cells(lines[i])
                if len(row) != len(head):
                    raise ValueError('Table column mismatch')
                rows.append('<tr>' + ''.join('<td>' + inline(c) + '</td>' for c in row) + '</tr>'); i += 1
            parts.append('<div class="table"><table><thead><tr>' + ''.join('<th>' + inline(c) + '</th>' for c in head)
                         + '</tr></thead><tbody>' + ''.join(rows) + '</tbody></table></div>')
            continue
        bullet = re.match(r'^(?:- |\d+\. )(.+)$', line)
        if bullet:
            ordered = bool(re.match(r'^\d+\. ', line)); pattern = r'^\d+\. (.+)$' if ordered else r'^- (.+)$'
            rows = []
            while i < len(lines):
                item = re.match(pattern, lines[i])
                if not item:
                    break
                rows.append('<li>' + inline(item[1]) + '</li>'); i += 1
            tag = 'ol' if ordered else 'ul'; parts.append('<' + tag + '>' + ''.join(rows) + '</' + tag + '>')
            continue
        parts.append('<p>' + inline(line) + '</p>'); i += 1
    return '\n'.join(parts)


def render(documents, sha):
    if not re.fullmatch(r'[0-9a-f]{40}', sha):
        raise ValueError('Full source commit required')
    sections = '\n'.join('<section id="%s" aria-label="%s">%s</section>' %
                         (key, title, markdown(documents[name])) for key, name, title in DOCUMENTS)
    return ('''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>域名与证书维护 · 规则 / 使用手册</title><style>
:root{color-scheme:light dark}*{box-sizing:border-box}body{font:15px/1.75 system-ui,"PingFang SC",sans-serif;background:Canvas;color:CanvasText;margin:0}main{max-width:1080px;margin:auto;padding:26px 22px}h1{font-size:26px}h2{font-size:23px;margin-top:34px}h3{font-size:18px;margin-top:24px}a{color:LinkText}nav{display:flex;gap:16px;flex-wrap:wrap;padding:12px 0;border-bottom:1px solid GrayText}section{scroll-margin-top:20px}p,li{overflow-wrap:anywhere}.table{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:14px}th,td{border:1px solid color-mix(in srgb,CanvasText 24%,transparent);padding:9px 12px;text-align:left;vertical-align:top}th{background:color-mix(in srgb,CanvasText 7%,transparent)}pre{overflow:auto;padding:14px;border-radius:9px;background:color-mix(in srgb,CanvasText 7%,transparent)}code{font-size:.9em}footer{margin:36px 0 12px;color:GrayText;font-size:13px;overflow-wrap:anywhere}@media(max-width:600px){main{padding:18px 14px}h1{font-size:22px}th,td{min-width:120px}}@media print{nav{display:none}main{max-width:none;padding:0}}
</style></head><body><main><a href="/portal">← 报表门户</a><h1>域名与证书维护</h1><p>统一规则与使用手册 · 人工和各AI工具共用一份规范</p><nav aria-label="手册导航"><a href="#rules">统一规则</a><a href="#manual">使用手册</a><a href="http://100.123.208.32:17173/maintenance">查看维护状态</a></nav>'''
            + sections + '<footer>Skill：<code>' + SKILL_ID + '</code><br>规范来源：fleet-ops 主干版本 <code>' + sha
            + '</code>。这是固定版本的说明页；实时资产与风险请查看维护状态。</footer></main></body></html>\n')


def generate(repo, ref, destination):
    def git(*args):
        return subprocess.check_output(['git', '-C', str(repo), *args])
    sha = git('rev-parse', '--verify', ref + '^{commit}').decode().strip()
    subprocess.run(['git', '-C', str(repo), 'merge-base', '--is-ancestor', sha, 'origin/main'], check=True)
    documents, hashes = {}, {}
    for _, name, _ in DOCUMENTS:
        raw = git('show', sha + ':' + SOURCE_ROOT + name)
        documents[name] = raw.decode('utf-8'); hashes[SOURCE_ROOT + name] = hashlib.sha256(raw).hexdigest()
    body = render(documents, sha).encode('utf-8')
    meta = {'format_version': 1, 'skill_id': SKILL_ID,
            'source': {'repository': 'commiao/fleet-ops', 'commit': sha, 'files': hashes},
            'html_sha256': hashlib.sha256(body).hexdigest()}
    destination.mkdir(parents=True, exist_ok=True)
    (destination / 'domain-cert-maintenance.html').write_bytes(body)
    (destination / 'domain-cert-maintenance.json').write_text(json.dumps(meta, ensure_ascii=False, indent=2) + '\n')
    return meta


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--fleet-repo', required=True, type=Path)
    p.add_argument('--ref', required=True)
    args = p.parse_args()
    print(json.dumps(generate(args.fleet_repo, args.ref, Path(__file__).resolve().parents[1] / 'guides'), indent=2))


if __name__ == '__main__':
    main()
