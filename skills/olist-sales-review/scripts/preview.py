import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[3]))
import task7
d=task7.start(sys.argv[1],sys.argv[2] if len(sys.argv)>2 else 'full')
print(d['id'])
task7.resume(d)
print(d['preview'])
