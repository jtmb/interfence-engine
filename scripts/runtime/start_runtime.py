"""Start the owned HTTP supervisor with no console or inherited caller pipe handles."""
import argparse,hashlib,json,pathlib,subprocess,sys
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--initial-model',help='Initial unloaded selection; catalog default is preserved')
args=parser.parse_args()
root=pathlib.Path(r'D:\Codex\strata');control=root/'candidate-0.1.75.2/control';runtime=root/'runtime'
config=root/'models.json';cfg=json.loads(config.read_text('utf-8-sig'))
source=pathlib.Path(__file__).with_name('model_controller.py')
deployment=runtime/'controller-source.json'
if deployment.exists():
    manifest=json.loads(deployment.read_text('utf-8'))
    directory=pathlib.Path(manifest['directory']).resolve()
    if not directory.is_relative_to(runtime.resolve()) or manifest.get('owner')!='CyberTiel managed OpenCode integration':
        raise RuntimeError('Controller source deployment ownership differs')
    for name,digest in manifest['files'].items():
        file=directory/name
        if file.parent!=directory or file.suffix!='.py' or hashlib.sha256(file.read_bytes()).hexdigest()!=digest:
            raise RuntimeError('Deployed controller source differs: '+name)
    if 'model_controller.py' not in manifest['files']:raise RuntimeError('Controller entrypoint missing')
    source=directory/'model_controller.py'
command=[str(control/'python/python.exe'),'-B','-u',str(source),'--catalog',str(config)]
if args.initial_model:
    if args.initial_model not in cfg['models']:raise RuntimeError('Initial model is not allowlisted')
    command+=['--initial-model',args.initial_model]
with (runtime/'server.stdout.log').open('ab') as out,(runtime/'server.stderr.log').open('ab') as err:
    process=subprocess.Popen(command,
                             cwd=root,stdin=subprocess.DEVNULL,stdout=out,stderr=err,close_fds=True,creationflags=subprocess.CREATE_NO_WINDOW)
print(json.dumps({'pid':process.pid}),flush=True)
