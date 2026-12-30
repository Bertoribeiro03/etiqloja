"""Recompila só o binding ZXing. Não instala ferramentas nem altera o Python."""
from pathlib import Path
import base64, hashlib, json, os, subprocess, sys, tarfile, zipfile
from urllib.request import urlopen

project=Path(__file__).resolve().parents[1]
work=project/'preparacao-vc'
if sys.platform!='win32' or sys.maxsize!=2**63-1 or sys.version_info[:3]!=(3,15,3):
    raise SystemExit("Use CPython 3.15.3 x64 no Windows.")
if not __debug__ or work.resolve()!=work:
    raise SystemExit("Pasta de trabalho redirecionada ou verificações desativadas.")
work.mkdir(exist_ok=True)
info=json.loads((project/'src/dependencias.json').read_text('utf8'))['distribuicao']['zxing-cpp']
archives=[
    {
        "url": "https://github.com/mstorsjo/llvm-mingw/releases/download/20261215/llvm-mingw-20261215-ucrt-x86_64.zip",
        "sha256": "3a8a99a53ba23f48e8f9c41214e3170a97aeb1b0b7d9dd2eb4e2c514669a2797"
    },
    {
        "url": "https://files.pythonhosted.org/packages/36/c1/6fd56f7a02a478d54a1a3e6000eccd34b446b1c45cbf0d002fe5d2937126/nanobind-3.1.0-py3-none-any.whl",
        "sha256": "96984dbe8154ffb86e653b1b60aaeed6985c710c5e75ad0279eb87943c66292d"
    },
    {
        "url": "https://files.pythonhosted.org/packages/2c/ce/475f5b71b30c31072d2ad0740fac7a34c9971e94aea4ee9bf64813dba7ad/cmake-4.5.2-py3-none-win_amd64.whl",
        "sha256": "e09c9d6a270c6c2dbf3cc281003c2e9b99d6675a17256b6ea8bbf27be88c88e4"
    },
    {
        "url": "https://files.pythonhosted.org/packages/3f/dd/3766b5f4d32e8a9b97d195496b0b01fbbe2e1a41669dab0cd6492a6ce199/ninja-1.13.2-py3-none-win_amd64.whl",
        "sha256": "1293f4078278b70d0ee4b6cc8f3a9e030656c9b2f59909970343c4fe76070118"
    }
]

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def acquire(url,expected):
    path=work/url.rsplit('/',1)[1]
    if path.resolve()!=path:
        raise SystemExit("Arquivo de preparação redirecionado.")
    if not path.exists():
        with urlopen(url,timeout=90) as response:
            if not response.geturl().startswith('https://'):
                raise SystemExit("Transporte inválido.")
            data=response.read(220_000_000)
        if hashlib.sha256(data).hexdigest()!=expected:
            raise SystemExit("Download divergente: "+path.name)
        with path.open('xb') as f:
            f.write(data)
    if digest(path)!=expected:
        raise SystemExit("SHA-256 divergente: "+path.name)
    return path

source=work/'zxing_cpp-3.2.2'
if any((work/name).exists() for name in ('tools','obj',source.name,info['arquivo'])):
    raise SystemExit('Use preparação nova. Preserve os resultados anteriores antes de reconstruir.')
url='https://files.pythonhosted.org/packages/80/fc/313ba987568ca1570b710ed9b1c55939586b60af6bca66582b6fd0177ef3/zxing_cpp-3.2.2.tar.gz'
with tarfile.open(acquire(url,info['sha256_fonte'])) as package:
    if any(not (f.isfile() or f.isdir()) or Path(f.name).parts[0]!=source.name for f in package):
        raise SystemExit("Estrutura do sdist inválida.")
    package.extractall(work,filter='data')
for tool in archives:
    with zipfile.ZipFile(acquire(tool['url'],tool['sha256'])) as z:
        for entry in z.namelist():
            if '..' in Path(entry).parts or Path(entry).anchor or ':' in entry:
                raise SystemExit("Caminho inesperado.")
        z.extractall(work/'tools')

tools=work/'tools'
ll=tools/'llvm-mingw-20261215-ucrt-x86_64'
cmake=tools/'cmake/data/bin/cmake.exe'
ninja=tools/'ninja-1.13.2.data/scripts/ninja.exe'
bin=ll/'bin'
py=Path(sys.base_prefix)
obj=work/'obj'
env=dict(os.environ,PATH=os.pathsep.join(map(str,[bin,ninja.parent,cmake.parent,py,Path(os.environ['SystemRoot'])/'System32',os.environ['SystemRoot']])),SOURCE_DATE_EPOCH='1767225600',PYTHONNOUSERSITE='1',PYTHONDONTWRITEBYTECODE='1',PIP_NO_INDEX='1')
for var in ('CMAKE_PREFIX_PATH','PYTHONPATH','CC','CXX','CFLAGS','CXXFLAGS','LDFLAGS','LIB','INCLUDE','CL','LINK','CPATH','CPLUS_INCLUDE_PATH','PYTHONHOME'):env.pop(var,None)
flags='-O2 -DNDEBUG "-ffile-prefix-map='+work.as_posix()+'=src" "-ffile-prefix-map='+py.as_posix()+'=python"'
args=[
    '-G','Ninja','-S',source,'-B',obj,
    '-DCMAKE_BUILD_TYPE=Release',
    '-DFETCHCONTENT_FULLY_DISCONNECTED=ON',
    '-DCMAKE_MAKE_PROGRAM='+ninja.as_posix(),
    '-DCMAKE_C_COMPILER='+(bin/'clang.exe').as_posix(),
    '-DCMAKE_CXX_COMPILER='+(bin/'clang++.exe').as_posix(),
    '-DCMAKE_RC_COMPILER='+(bin/'windres.exe').as_posix(),
    '-DCMAKE_MODULE_LINKER_FLAGS=-static -s -Wl,--no-insert-timestamp,-Map,zxing.map',
    '-DCMAKE_CXX_FLAGS_RELEASE='+flags,
    '-DCMAKE_C_FLAGS_RELEASE='+flags,
    '-DCMAKE_INTERPROCEDURAL_OPTIMIZATION=OFF',
    '-DPython_EXECUTABLE='+(py/'python.exe').as_posix(),
    '-DPython_LIBRARY='+(py/'libs/python315.lib').as_posix(),
    '-DPython_SABI_LIBRARY='+(py/'libs/python3.lib').as_posix(),
    '-DPython_INCLUDE_DIR='+(py/'include').as_posix(),
    '-Dnanobind_DIR='+(tools/'nanobind/cmake').as_posix(),
    '-DZXING_READERS=ON',
    '-DZXING_WRITERS=NEW',
    '-DZXING_DEPENDENCIES=LOCAL',
    '-DZXING_USE_BUNDLED_ZINT=ON',
    '-DSKBUILD_SABI_VERSION=3.12',
    '-DCMAKE_DISABLE_PRECOMPILE_HEADERS=ON'
]
def run(command,log):
 with (work/log).open('wb') as out:
  rc=subprocess.run(command,cwd=work,env=env,stdout=out,stderr=subprocess.STDOUT,timeout=1200).returncode
 if rc:
  m=(work/log).read_text('utf8','replace')
  print(m[-2100:])
  sys.exit(rc)
run([cmake,*args],"config.log")
run([cmake,'--build',obj,'--target','zxingcpp','-j','3'],'compile.log')
print([f.name for f in obj.glob('*.pyd')])

tag='cp312-abi3-win_amd64'
dist='zxing_cpp-3.2.2.dist-info/'
notice=project/'src/assets/juridico/Licencas_Terceiros/Bibliotecas/zxing-cpp-3.2.2/licenses/AVISOS.txt'
entries={
    'zxingcpp/__init__.py':(source/'init.py').read_bytes(),
    'zxingcpp/zxingcpp.pyd':(obj/'zxingcpp.pyd').read_bytes(),
    dist+'METADATA':(source/'PKG-INFO').read_bytes(),
    dist+'licenses/LICENSE':(source/'LICENSE').read_bytes(),
    dist+'licenses/AVISOS.txt':notice.read_bytes(),
    dist+'WHEEL':f'Wheel-Version: 1.0\nGenerator: EtiqLoja\nRoot-Is-Purelib: false\nTag: {tag}\n'.encode()
}
def record(name,data):
    encoded=base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b'=').decode()
    return f'{name},sha256={encoded},{len(data)}\n'
entries[dist+'RECORD']=(''.join(record(k,v) for k,v in entries.items())+dist+'RECORD,,\n').encode()
wheel=work/f'zxing_cpp-3.2.2-1etiqloja-{tag}.whl'
with zipfile.ZipFile(wheel,'x') as z:
    for k,v in entries.items():
        member=zipfile.ZipInfo(k,(2026,1,1,0,0,0))
        member.create_system=0
        z.writestr(member,v)
print(wheel.name,hashlib.sha256(wheel.read_bytes()).hexdigest())
if wheel.name!=info['arquivo'] or digest(wheel)!=info['sha256']:
    raise SystemExit('Roda divergente. Revise os insumos, não incorpore este binário.')
