"""Build a source-only GitHub navigation map from a tracked revision."""
import argparse
import json
import re
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path
from zipfile import ZipFile

Repo = 'https://github.com/JacksonJ01/aihumo'
Excluded = {'node_modules','public','generated','modeTraining','data','reports','assets','full_model','vendor','dist','build','configs','docs','__pycache__'}
Allowed = {'AiHuMoPipeline','MainWebApp','AIHM_Workspace','Cognitive_Games','Historical_Map','Justice_Dance','Space_Workspace','Vide_Code','shared'}
RootFiles = {'__init__.py','conftest.py','main.py','workspaceBootstrap.py'}

def trackedSource(revision):
    names = subprocess.check_output(['git','ls-tree','-r','--name-only',revision],text=True).splitlines()
    return [name for name in names if re.fullmatch(r'[\w./-]+\.(py|tsx?|m?js|sql)',name)
            and (name in RootFiles or name.split('/')[0] in Allowed)
            and not set(name.split('/')) & Excluded and not name.endswith('.d.ts')
            and not any(part.startswith('.') for part in name.split('/'))]

def buildGraph(revision, files, root):
    archive = root.parent/'source.zip'
    subprocess.run(['git','archive','--format=zip','--output='+str(archive),revision,'--',*files],check=True)
    with ZipFile(archive) as bundle:
        bundle.extractall(root)
    graphify = Path(sys.executable).with_name('graphify.exe' if sys.platform=='win32' else 'graphify')
    subprocess.run([str(graphify),'extract','.','--code-only','--no-cluster','--max-workers','3'],cwd=root,check=True)

def generate(root, revision, files, output):
    graph = json.loads((root/'graphify-out/graph.json').read_bytes())
    manifest = json.loads((root/'graphify-out/manifest.json').read_bytes())
    if set(manifest) != set(files):
        raise ValueError('Graph inputs differ from the approved source list')
    nodes = {n['id']:n for n in graph['nodes']}
    link = lambda path, line: f'{Repo}/blob/{revision}/{path}#L{line}'
    def location(record):
        match = re.fullmatch(r'L(\d+)',record.get('source_location',''))
        return int(match[1]) if match else 0
    def group(path):
        return path.split('/')[0] if '/' in path else 'Workspace'
    def symbol(node):
        value = node['label']
        return value if re.fullmatch(r'[\w.$]+(?:\(\))?',value) else ''
    pages = defaultdict(list)
    calls = defaultdict(list)
    definitions = defaultdict(set)
    lines = {path:len((root/path).read_bytes().splitlines()) for path in files}
    for path in sorted(files):
        pages[group(path)].append(path)
    for node in nodes.values():
        path = node.get('source_file')
        if path in lines and node.get('_callable') and symbol(node) and 0<location(node)<=lines[path]:
            definitions[path].add((location(node),symbol(node)))
    for edge in graph['edges']:
        if edge['relation']!='calls' or edge.get('confidence')!='EXTRACTED':
            continue
        a,b = nodes[edge['source']],nodes[edge['target']]
        source,target = a.get('source_file'),b.get('source_file')
        if source==target or source not in lines or target not in lines:
            continue
        at,decl = location(edge),location(b)
        if edge.get('source_file')!=source or not 0<at<=lines[source] or not 0<decl<=lines[target] or not symbol(b):
            continue
        calls[source].append((at,symbol(a) or 'call',target,decl,symbol(b)))
    total=sum(len(set(v)) for v in calls.values())
    if not total:
        raise ValueError('No cross-file calls extracted')
    output.mkdir(parents=True,exist_ok=True)
    readme = ['# AIHM Workspace source map','',f'Graphify 0.9.133 · {len(files)} source files · {total} calls between files',
              '',f'Source revision [{revision}]({Repo}/commit/{revision})',
              '',f'Compare this revision with [the latest source commit]({Repo}/commits/aihmmapps-baseline) before relying on the map. If they differ, inspect the newer code directly.',
              '', 'Each page lists definitions by file and links a caller to the target definition. Search the page for a function or file name. Check the linked source before editing. Dynamic calls and some syntax may be missed.', '',
              'Only tracked source from the published revision is included. Local edits, recordings, private settings, generated data and dependencies stay outside this map.', '']
    for name,paths in sorted(pages.items()):
        readme.append(f'- [{name}]({name}.md) · {len(paths)} files')
        content=[f'# {name}', '',f'[Source {revision}]({Repo}/commit/{revision}) · [Index](README.md)','']
        for path in paths:
            content.extend([f"## [{path}]({link(path,1)})",''])
            if definitions[path]:
                content.append(' · '.join(f'[{n}]({link(path,i)})' for i,n in sorted(definitions[path])))
                content.append('')
            for at,caller,target,decl,callee in sorted(set(calls[path])):
                content.append(f'- [{caller} L{at}]({link(path,at)}) → [{target} · {callee} L{decl}]({link(target,decl)})')
            if calls[path]:
                content.append('')
        (output/f'{name}.md').write_text('\n'.join(content)+'\n',encoding='utf8')
    (output/'README.md').write_text('\n'.join(readme)+'\n',encoding='utf8')
    print(f'{len(files)} files, {total} calls, {len(pages)} sections')

if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('revision')
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    if not re.fullmatch('[0-9a-f]{40}',args.revision):
        parser.error('Expected a full Git commit SHA')
    files=trackedSource(args.revision)
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)/'source'
        root.mkdir()
        buildGraph(args.revision,files,root)
        generate(root,args.revision,files,args.output)
