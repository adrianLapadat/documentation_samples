import sys
src=open('/home/claude/gen.py').read().split('B = Builder(); B.run()')[0]
src=src.replace('OUT = "/mnt/user-data/outputs/oxygen-addons-site"','OUT = "/tmp/dbgout"')
exec(src)
import os; os.makedirs("/tmp/dbgout/img/doc",exist_ok=True)
