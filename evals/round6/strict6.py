"""Production build of the separate remedies on the new panel."""
from base6 import Path,sys
from production6 import build

if __name__=="__main__":build(Path(sys.argv[1]),True)
