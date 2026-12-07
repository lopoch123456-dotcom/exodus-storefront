# File-preservation checks; no real git add/commit/push or repository mutation.
from pathlib import Path
import ast,hashlib,json,tempfile
source=Path(__file__).with_name('sync-github.py')
tree=ast.parse(source.read_text(encoding='utf-8'))
fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='validate_prepared_checkout')
scope={'Path':Path,'hashlib':hashlib,'json':json}
exec(compile(ast.Module(body=[fn],type_ignores=[]),str(source),'exec'),scope)
validate=scope['validate_prepared_checkout']
results=[]
def seed(folder):
    files={'README.md':b'Readme','.gitignore':b'*.log\n','.gitattributes':b'* -text\n','theme/assets/viewer.js':b'source','docs/page with space.html':b'page','tools/sync-github.py':b'tool'}
    for name,data in files.items():
        p=folder/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data)
    manifest={'source':'Current native Shopify theme','static_preview_only':True,'files':[{'path':name,'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()} for name,data in files.items()]}
    save(folder,manifest)
    return manifest
def save(folder,manifest):
    (folder/'export-manifest.json').write_text(json.dumps(manifest),encoding='utf-8')
def check(name,mutate=lambda p,m:None,status=b' M docs/page with space.html\0 M export-manifest.json\0',allowed=False):
    with tempfile.TemporaryDirectory(prefix='exodus-export-test-') as tmp:
        folder=Path(tmp);m=seed(folder);mutate(folder,m)
        before={p.relative_to(folder).as_posix():p.read_bytes() for p in folder.rglob('*') if p.is_file()}
        try:
            count=validate(folder,status)
        except RuntimeError:
            assert not allowed,name+' unexpectedly blocked'
        else:
            assert allowed,name+' unexpectedly accepted'
            assert count==len(m['files'])
            assert validate(folder,status)==count
        after={p.relative_to(folder).as_posix():p.read_bytes() for p in folder.rglob('*') if p.is_file()}
        assert before==after,name+' modified user files during validation'
        results.append({'name':name,'passed':True})
check('Uncommitted exporter output can be refreshed repeatedly',allowed=True)
check('Clean manifest-matching checkout remains accepted',status=b'',allowed=True)
check('Known untracked prepared files are accepted',status=b'?? docs/page with space.html\0',allowed=True)
check('Owner same-length edit is preserved',lambda p,m:(p/'docs/page with space.html').write_bytes(b'PAGE'))
check('Owner staged change is preserved',status=b'M  theme/assets/viewer.js\0')
check('Owner mixed staged and working change is preserved',status=b'MM theme/assets/viewer.js\0')
check('Rename is refused without interpreting the second path',status=b'R  README.md\0notes.md\0')
check('Deleted prepared file is refused',lambda p,m:(p/'theme/assets/viewer.js').unlink(),status=b' D theme/assets/viewer.js\0')
check('Unexpected ignored file in managed directory is preserved',lambda p,m:(p/'docs/personal.log').write_bytes(b'keep'),status=b'')
check('Unexpected untracked file is preserved',lambda p,m:(p/'notes.md').write_bytes(b'keep'),status=b'?? notes.md\0')
check('Missing previous manifest with files is refused',lambda p,m:(p/'export-manifest.json').unlink())
check('Malformed previous manifest is refused',lambda p,m:(p/'export-manifest.json').write_text('{bad'))
def unsafe(p,m):
    m['files'].append({'path':'../outside.txt','bytes':0,'sha256':'0'*64});save(p,m)
check('Manifest traversal cannot read or replace outside files',unsafe)
def duplicate(p,m):
    m['files'].append(m['files'][0]);save(p,m)
check('Duplicate manifest paths are refused',duplicate)
def incomplete(p,m):
    m['files']=[x for x in m['files'] if x['path']!='README.md'];save(p,m)
check('Incomplete top-level ownership manifest is refused',incomplete)
def altered_hash(p,m):
    m['files'][0]['sha256']='0'*64;save(p,m)
check('Hash mismatch is refused',altered_hash)
def bad_source(p,m):
    m['source']='unknown';save(p,m)
check('Unknown manifest source is refused',bad_source)
with tempfile.TemporaryDirectory(prefix='exodus-empty-export-test-') as tmp:
    assert validate(Path(tmp),b'')==0
results.append({'name':'Empty initial checkout can be prepared','passed':True})
print(json.dumps({'cases':len(results),'results':results,'errors':[],'scope':'Temporary file-preservation fixtures only; validator read-only, no git mutations or network.'},indent=2))
